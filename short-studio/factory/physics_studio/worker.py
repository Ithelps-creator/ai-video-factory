"""Guarded sequential jobs, with physics, visual and sound caches."""
from dataclasses import asdict, replace
import fcntl
import hashlib
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import time

from .acoustic_state import observe
from .audio import SR, aligned_offset, audio_info, ffmpeg, mux, process, verify, visible_escape
from .engines import ROOT
from .music_sync import best_offset, event_clock, fit, search as marker_search
from .reverb_jobs import envelope, impulse_key, path_for, run_preview
from .section_audio import arrangement_audio, physical_blend
from .sections import transitions
from .target_sync import search as target_search
from .storage import DATA, digest, folder, physical, prepare, read, write

AUDIO_VERSION = hashlib.sha256(b"".join(Path(__file__).with_name(name).read_bytes()
                                        for name in ("audio.py", "acoustic_state.py", "reverb.py", "reverb_jobs.py", "soft_hall_review.py", "section_audio.py"))).hexdigest()[:16]


def fingerprint(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def cached(cache, key, ext, generate):
    output = cache/f"{key}.{ext}"
    manifest = output.with_suffix(output.suffix+".json")
    try:
        if read(manifest)["sha256"] == fingerprint(output):
            os.utime(output, None)
            os.utime(manifest, None)
            return output
    except (FileNotFoundError, ValueError, KeyError):
        pass
    with TemporaryDirectory(dir=cache) as d:
        temporary = Path(d)/output.name
        generate(temporary)
        checksum = fingerprint(temporary)
        temporary.replace(output)
        write(manifest, {"sha256": checksum})
    return output


def trim_cache(cache, budget=768*1024**2):
    files = sorted((p for p in cache.iterdir() if p.is_file()), key=lambda p: p.stat().st_mtime)
    size = sum(p.stat().st_size for p in files)
    for p in files:
        if size <= budget:
            break
        size -= p.stat().st_size
        p.unlink()


def run(directory):
    request = read(directory/"request.json")
    p, engine, config, acoustic = prepare(request["project"])
    kind = request["kind"]
    state = read(directory/"state.json")

    stage_started = time.monotonic()
    stage_times = {}

    def status(stage, **kwargs):
        nonlocal stage_started
        if stage != state["stage"]:
            now = time.monotonic()
            previous = state["stage"]
            stage_times[previous] = round(stage_times.get(previous, 0)+now-stage_started, 3)
            stage_started = now
        state["stage_seconds"] = stage_times
        state.update(stage=stage, updated=time.time(), **kwargs)
        write(directory/"state.json", state)

    def check_cancel():
        if (directory/"cancel").exists():
            raise InterruptedError("Render canceled.")

    status("Validating", status="running", pid=os.getpid())
    check_cancel()
    cache = DATA/"cache"
    cache.mkdir(parents=True, exist_ok=True)
    phys_cache = cache/"simulation"
    physical_config = engine.settings(p["physics"], {})
    if kind == "search":
        status("Searching seeds")
        candidates = []
        for i in range(request["attempts"]):
            check_cancel()
            seed = (config.seed+i)%(2**32)
            try:
                _, candidate_frames, metrics = engine.simulate(replace(physical_config, seed=seed), p["tail"], phys_cache)
                escape = metrics["final_escape"]
                cue = visible_escape(candidate_frames, p["fps"])
                candidates.append(dict(seed=seed, escape=escape, difference=cue-request["target"], reveal=cue,
                                       duration=len(candidate_frames)/60, cleared=True, metrics=metrics))
            except (ValueError, RuntimeError) as exc:
                candidates.append(dict(seed=seed, cleared=False, error=str(exc)))
            status("Searching seeds", frames_done=i+1, frames_total=request["attempts"])
        candidates.sort(key=lambda x: abs(x["difference"]) if x["cleared"] else float("inf"))
        status("Completed", status="completed", candidates=candidates)
        trim_cache(phys_cache, 128*1024**2)
        return
    directed = kind in {"directed","directed-preview"}
    asset = None
    if p["asset"]:
        asset_dir = folder("assets", p["asset"])
        asset = read(asset_dir/"asset.json")
        source = asset_dir/asset["stored"]
        if not source.is_file():
            raise ValueError("Music file is missing. Select a new upload.")
    elif directed or kind in {"original", "muffled", "revealed", "acoustic", "ending", "render", "reverb-preview", "marker-search", "arrangement-audition"}:
        raise ValueError("Upload and select music first.")
    if kind == "marker-search":
        status("Searching music markers")
        targets=sorted(p["markers"]+transitions(p),key=lambda item:item["time"])
        progress = lambda done,total: status("Searching music markers",frames_done=done,frames_total=total)
        details = {}
        if p["sections"]:
            results, details = target_search(p,engine,targets,asset["duration"],request["budget"],
                                             phys_cache,progress,check_cancel)
        else:
            results=marker_search(p,engine,targets,asset["duration"],request["budget"],phys_cache,progress,check_cancel)
        status("Completed",status="completed",marker_candidates=results, search_diagnostics=details,
               error=None if results else "No valid trajectory fits the selected music segment.")
        return
    work = directory/"work"
    work.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=work) as tmp:
        temp = Path(tmp)
        if kind == "arrangement-audition":
            if not p["sections"] or p["end"]-p["start"] > 100:
                raise ValueError("Create acoustic sections within a music segment of up to 100 seconds.")
            status("Processing acoustic design")
            duration = p["end"]-p["start"]
            arrangement_audio(source, temp/"design.wav", p["start"], duration, acoustic, p["sections"], temp)
            (temp/"design.wav").replace(directory/"design.wav")
            status("Completed", status="completed", output="design.wav")
            return
        if kind == "reverb-preview":
            preview = run_preview(request, p, config, acoustic, source, asset, directory,
                                  temp, cached, AUDIO_VERSION, status)
            write(directory/"reverb.json", preview)
            status("Completed", status="completed", reverb_preview=True)
            trim_cache(cache)
            return
        if kind in {"original", "muffled", "revealed", "acoustic"}:
            status("Processing audio")
            end = p["end"] or asset["duration"]
            center = p["climax"] if p["climax"] is not None else p["start"]+5
            if kind == "acoustic" and not p["start"] <= center < end:
                raise ValueError("Choose a climax inside the selected segment.")
            start = max(p["start"], center-4) if kind == "acoustic" else p["start"]
            duration = min(12, end-start, asset["duration"]-start)
            if duration < .65:
                raise ValueError("Select a longer preview segment.")
            output = temp/"preview.wav"
            ir, _ = path_for(p["reverb"], temp) if kind in {"revealed","acoustic"} else (None, [])
            if ir:
                acoustic = {**acoustic,"hall_model":"diffuse","hall":1}
            timing = process(source, output, offset=start, duration=duration, hall_ir=ir,
                             escape=center-start if kind == "acoustic" else None,
                             settings=acoustic, mode="transition" if kind == "acoustic" else kind)
            output.replace(directory/"preview.wav")
            status("Completed", status="completed", output="preview.wav", timing=timing)
            return
        plan = None
        if directed:
            from .directed import cached_solve
            status("Planning physical crossings")
            if p["end"] > asset["duration"]:
                raise ValueError("The selected music ends beyond the uploaded track.")
            config,plan,(world,frames,metrics,crossings) = cached_solve(
                phys_cache,p,config,check_cancel,request.get("final_clearance",False),asset["sha256"])
            physical_config = config
            status("Verified V14 physics and motion")
            if not metrics["exact"] and kind!="directed-preview":
                raise ValueError(f'Export blocked: {metrics["within_frame"]}/{len(metrics["requested"])} transitions matched, {metrics["agreement"]:.2%} agreement. Preview only.')
            if not metrics["exact"]:
                status("Timing mismatch · rendering motion review")
            escape = visible_escape(frames,p["fps"])
            if request.get("final_clearance") and escape is None:
                raise ValueError("No fully cleared frame in selected interval.")
            write(directory/"trajectory.json",dict(plan=plan,settings=asdict(config),
                  history_columns=["tick","front","remaining","feed","radius","x","y","vx","vy"],
                  history=world.history,passages=world.passages,events=[asdict(e) for e in world.events],crossings=[asdict(e) for e in crossings],
                  validation=metrics,project=p))
        else:
            status("Simulating")
            world, frames, metrics = engine.simulate(physical_config, request.get("ending_hold",p["tail"]), phys_cache)
            escape = visible_escape(frames, p["fps"])
            if escape is None:
                raise ValueError("No final escape is visible at the selected frame rate.")
        # Cached world contains the same physics; the painter receives selected colors.
        fps = p["fps"]
        stride = 60//fps
        stop = len(frames)-(len(frames)%stride)
        start = 0
        height = p["height"]
        if kind == "motion":
            height, stop = 480, min(stop, 7*60)
        elif kind in {"preview","directed-preview"}:
            height = 960
        elif kind == "ending":
            height = 480
            start = max(0, int((escape-4)*60)//stride*stride)
        duration = stop/60
        offset = p["start"]
        timing = None
        track = None
        if asset and kind != "motion":
            endpoint = min(asset["duration"], p["end"] or asset["duration"])
            if not directed and p["sync"] == "markers":
                if p["marker_offset"] is None:
                    raise ValueError("Run marker search and choose a candidate first.")
                offset=p["marker_offset"]
            if not directed and p["sync"] == "align":
                offset = aligned_offset(p["climax"], escape, p["start"], endpoint, duration)
            available = endpoint-offset
            if directed:
                duration = p["end"]-offset
            if available+.00001 < duration:
                raise ValueError(f"Needs {duration:.3f}s of music but {available:.3f}s is available. Extend the segment, choose another seed or shorten the ending.")
            if p["sections"] and abs(available-duration) > 1/fps+1e-7:
                raise ValueError("The chosen animation does not cover the selected music segment. Adjust the ending hold or select a duration-matched candidate.")
            status("Processing audio")
            if not directed:
                _, crossings, _ = observe(physical_config, duration, type(world))
            continuous = {**acoustic, "hall_model": "diffuse"}
            reverb = p["reverb"]
            key = digest([AUDIO_VERSION, asset["sha256"], offset, duration, continuous, reverb, impulse_key(reverb),
                          engine.version, physical(physical_config), p["effects"], p["sections"],plan,metrics if directed else None])
            timing = dict(mode="continuous enclosure", rate=SR, source_start_sample=round(offset*SR),
                          visible_escape=escape, physical_escape=metrics["final_escape"],
                          crossings=[asdict(event) for event in crossings])
            def make_track(path):
                effects = temp/"effects.wav"
                if p["effects"]:
                    engine.effects(world.events, duration, effects, config.seed, True)
                blend = envelope(crossings, duration, continuous, reverb)
                if p["sections"]:
                    arrangement_audio(source, path, offset, duration, continuous, p["sections"], temp,
                                      physical_blend(crossings,duration,p["sections"]))
                    return
                ir, _ = path_for(reverb, temp)
                audio_settings = {**continuous, "hall":1} if ir else continuous
                process(source, path, offset=offset, duration=duration, settings=audio_settings, hall_ir=ir,
                        effects=effects, effect_volume=p["effects"], blend=blend)
            track = cached(cache, "audio-"+key, "wav", make_track)
        check_cancel()
        if kind == "ending":
            ending = temp/"ending.wav"
            ffmpeg("-n", "-i", track, "-af", f"atrim=start_sample={round(start*SR/60)},asetpts=PTS-STARTPTS",
                   "-c:a", "pcm_s24le", ending)
            track = ending
            timing.update(clip_start_sample=round(start/60*SR))
        duration = (stop-start)/60
        visual_key = digest([engine.version, physical(physical_config), p["tail"], p["style"],
                             p["camera"], height, fps, start, stop,plan,p["sections"] if directed else None])
        visual_hit = True
        def make_video(path):
            nonlocal visual_hit
            visual_hit = False
            native = temp/"shade.dylib"
            engine.shader(native)
            status("Rendering frames")
            def progress(done, total):
                check_cancel()
                status("Rendering frames", frames_done=done, frames_total=total)
            engine.video(config, world, frames, p["camera"], height, fps, start, stop, path, native, progress)
        visual = cached(cache, "video-"+visual_key, "mp4", make_video)
        check_cancel()
        output = temp/"verified.mp4"
        if track:
            status("Muxing")
            mux(visual, track, output)
            status("Verifying")
            info = verify(output, duration)
            if directed:
                import subprocess
                pts = subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0",
                         "-show_entries","packet=pts_time","-of","csv=p=0",str(output)],text=True)
                clock = sorted(float(t) for t in pts.splitlines() if t.strip())
                if len(clock)!=stop//stride or any(abs(t-i/fps)>1e-6 for i,t in enumerate(clock)):
                    raise ValueError("Encoded frame timestamps diverge from the simulation.")
                metrics["encoded_transition_times"] = [clock[i] if i<len(clock) else None for i in metrics["frames"]]
                video = next(v for v in info["streams"] if v["codec_type"]=="video")
                if int(video["nb_frames"]) != stop//stride or abs(float(video["start_time"]))>1e-6:
                    raise ValueError("Encoded frame clock mismatch.")
                metrics["encoded_durations"] = {v["codec_type"]:float(v["duration"]) for v in info["streams"]}
        else:
            shutil.copyfile(visual, output)
            status("Verifying")
            ffmpeg("-xerror", "-i", output, "-f", "null", "-")
        check_cancel()
        name = (p["filename"] or p["name"].replace("/", "-")) if kind in {"render","directed"} else kind
        name = "".join(c for c in name if c.isalnum() or c in " -_").strip() or kind
        if directed and not metrics["exact"]:
            name="V14-motion-review-timing-mismatch"
        filename = name+".mp4"
        output.replace(directory/filename)
        radius = config.pellet
        scale = p["camera"]
        clipped = sum(any(abs(x)*scale+radius*scale > 540
                          or not -1920*.518+radius*scale <= y*scale <= 1920*.482-radius*scale
                          for x, y in frames[i][3])
                      for i in range(start, stop, stride) if frames[i][1])
        sync_report=None
        report_targets = sorted(p["markers"]+transitions(p), key=lambda marker: marker["time"])
        if not directed and p["sync"]=="markers" and timing and report_targets:
            clock=event_clock(type(world),physical_config,stop/60,frames,fps)
            sync_report=best_offset(report_targets,clock,offset,offset,fps)
        result = dict(output=filename, timing=timing, simulation=metrics, trapped_frames_cropped=clipped,
                      marker_sync=sync_report,
                      first_visible_frame=next((i for i in range(start, stop, stride) if not frames[i][1]), None),
                      authoritative_fps=60, clip_first_frame=start, full_duration=stop/60,
                      resolution=[height*9//16, height], fps=fps, duration=duration, offset=offset,
                      visual_cache_hit=visual_hit, verification="passed", finished=time.time())
        if directed and not metrics["exact"]:
            result.update(verification="media passed, synchronization failed")
        metadata = {"project": p, "settings": asdict(config), "acoustic": continuous if timing else acoustic,
                    "source_sha256": asset["sha256"] if asset else None, **result}
        if directed:
            metadata.update(plan=plan,trajectory="trajectory.json",runtime=time.time()-state["created"],stage_seconds=stage_times)
        write(directory/"metadata.json", metadata)
        if kind in {"render","directed"} and p["collection"] == "project":
            collection = folder("exports", p.get("id") or directory.name)
            collection.mkdir(parents=True, exist_ok=True)
            archive = collection/(directory.name[:12]+"-"+filename)
            os.link(directory/filename, archive)
            if directed:
                proof = archive.with_suffix(".trajectory.json")
                os.link(directory/"trajectory.json",proof)
                metadata["trajectory"] = proof.name
            write(archive.with_suffix(".json"), metadata)
            result["collection_path"] = str(archive.relative_to(DATA))
        status("Completed", status="completed", **result)
        trim_cache(cache)
        trim_cache(phys_cache, 128*1024**2)


def main():
    directory = folder("jobs", sys.argv[1])
    # The educational worker already owns this same host-wide generation slot.
    lock = ROOT/"factory/generation.lock"
    try:
        with lock.open("a") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            run(directory)
    except (Exception, KeyboardInterrupt) as exc:
        state = read(directory/"state.json")
        canceled = (directory/"cancel").exists() or isinstance(exc, (InterruptedError, KeyboardInterrupt))
        message = "Another factory job owns the generation slot. Retry when it finishes." if isinstance(exc, BlockingIOError) else str(exc)
        write(directory/"state.json", {**state, "status": "canceled" if canceled else "failed",
                                       "stage": "Canceled" if canceled else "Failed",
                                       "error": message or "Job interrupted."})
        raise


if __name__ == "__main__":
    main()
