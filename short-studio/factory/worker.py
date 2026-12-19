"""One sequential, resumable video job. Independent of the web server and Codex."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile
import time

from editorial import (direct_sequence, inspect_scenes, motion_coverage, repeated_briefs,
                       require_subject_motion, visual_similarity)
from intelligence import ENTERTAINMENT_VERSION, STYLES, audit, intelligence_mode, validate, write

APP=Path(__file__).resolve().parent
ROOT=APP.parent
REMOTION=ROOT.parent/"remotion-project"
WATCH=ROOT.parent/"blackhole-short/watch.py"
PY=sys.executable
D=Path(sys.argv[1]).resolve()
STATE=D/"state.json"
PUBLIC=REMOTION/"public"/D.name
AVERROR_INVALIDDATA=-1094995529

def read(name):
    return json.loads((D/name).read_text())

def state(**kw):
    write(STATE,{**read("state.json"),**kw})

def checktiming(t):
    if not 30 <= t["duration"] <= 80:
        raise ValueError("Unexpected timed duration")
    ends=0
    count=0
    wordend=0
    for shot in t["shots"]:
        if shot["startMs"]!=ends or shot["endMs"]<=ends:
            raise ValueError("Non-contiguous shot timing")
        ends=shot["endMs"]
        for w in shot["words"]:
            if w["startMs"]<wordend or w["endMs"]<=w["startMs"]:
                raise ValueError("Word timings invalid")
            wordend=w["endMs"]
            count+=1
    return count

def check_export(probe, timeline):
    video=next((s for s in probe["streams"] if s["codec_type"]=="video"),{})
    audio=next((s for s in probe["streams"] if s["codec_type"]=="audio"),{})
    if (video.get("width"),video.get("height"),video.get("avg_frame_rate"))!=(1080,1920,"30/1") or not audio:
        raise ValueError("Output format check failed")
    fps=timeline["fps"]
    frames=round(timeline["duration"]*fps)
    if str(video.get("nb_frames"))!=str(frames):
        raise ValueError(f"Output frame count does not match the timeline (expected {frames})")
    start=float(audio.get("start_time","nan"))
    end=start+float(audio.get("duration","nan"))
    # The AAC encoder and muxer can round the audio boundaries.
    tolerance=2/fps
    if not (abs(start)<=tolerance and abs(end-frames/fps)<=tolerance):
        raise ValueError("Output audio does not cover the expected timeline")

def run(stage, step, args, guard=True, *, stderr=None):
    state(stage=stage,step=step)
    print(f"\n{stage}",flush=True)
    command=[PY,str(WATCH),*args] if guard else args
    subprocess.run(command,cwd=ROOT,check=True,stderr=stderr)


def build_episode(settings, sources, plan, nonces, slug):
    count=validate(plan,settings,sources)
    shots=[]
    decisions=inspect_scenes(plan["scenes"])
    for i,s in enumerate(plan["scenes"]):
        line=s["narration"].replace("’","'").replace("“",'"').replace("”",'"')
        line=re.sub(r"[–—]",", ",line)
        terms=re.findall(r"[A-Za-z][\w'-]+",s["label"])
        emphasis=[w for w in terms if len(w)>4][:2]
        seed=int(hashlib.sha256((s["image"]+nonces.get(str(i),"")).encode()).hexdigest()[:7],16)
        edit=decisions[i]
        shots.append(dict(id=f"scene-{i+1:02d}",line=line,prompt=edit["prompt"],move="push",emphasis=emphasis,seed=seed,editorial=edit))
        if "source" in s:
            shots[-1]["source"] = s["source"]
    title=plan["title"].strip()
    tokens=title.split()
    if len(tokens)>4:
        split=(len(tokens)+1)//2
        title_lines=[" ".join(tokens[:split])," ".join(tokens[split:])]
    else:
        title_lines=[title]
    base_duration=round(settings["duration"]*settings["speed"],2)
    episode=dict(slug=slug,title=title_lines,duration=base_duration,language=settings["language"],
        width=1080,height=1920,fps=30,palette="#f5c18e",adaptiveDuration=True,voicePriorityMix=True,
        topic=settings["topic"],narrationPlaybackSpeed=settings["speed"],
        voice="bm_george" if settings["language"]=="en-gb" else "am_michael",
        visualStyle=STYLES[settings["style"]],shots=shots,chapters=list(range(0,len(shots),2)),
        soundCues=[{"shot":0,"type":"impact"},{"shot":len(shots)//2,"type":"sweep"}],
        sources=[s["url"] for s in sources])
    return episode, decisions, count


def narration_cache_key(episode, settings):
    from emotion import NARRATION_VERSION, kokoro_spoken_text
    lines = [shot["line"] for shot in episode["shots"]]
    inputs = [NARRATION_VERSION, episode["topic"], episode["title"], episode["voice"],
              settings["language"], settings["duration"], settings["speed"], lines]
    spoken = [kokoro_spoken_text(line) for line in lines]
    if spoken != lines:
        inputs.append({"kokoroPronunciation": spoken})
    return hashlib.sha256(json.dumps(inputs).encode()).hexdigest()


def materialize(settings, sources, plan, nonces, storyboard=None):
    episode, decisions, count = build_episode(settings, sources, plan, nonces, D.name)
    shots = episode["shots"]
    write(D/"episode.json",episode)
    directions = (direct_sequence(plan["scenes"], settings["topic"], decisions) if storyboard is None else [
        {"background": "procedural", "blendMs": 0 if scene["carry"] else edit["blendMs"], "sceneGraph": scene}
        for scene, edit in zip(storyboard, decisions, strict=True)
    ])
    write(D/"motion.json",{"shots":{shot["id"]:direction
        for shot,direction in zip(shots,directions,strict=True)}})
    print(f"Validated script: {count} words; {len(shots)} scenes; {len(sources)} sources",flush=True)
    return episode

def valid_image(p):
    from PIL import Image, ImageStat
    try:
        with Image.open(p) as im:
            return min(im.size)>=300 and max(ImageStat.Stat(im.convert("RGB")).stddev)>9
    except (OSError, ValueError):
        return False


def build_browser_media(output):
    thumbnail_name=f"{output.stem}-thumbnail.jpg"
    preview_name=f"{output.stem}-preview.webm"
    with TemporaryDirectory(prefix=".browser-media-", dir=D) as temp:
        thumbnail=Path(temp)/thumbnail_name
        preview=Path(temp)/preview_name
        run("Creating video thumbnail",6,["ffmpeg","-v","error","-ss","0.7","-i",str(output),
            "-frames:v","1","-vf","scale=270:-1",str(thumbnail)])
        run("Encoding browser preview",6,["ffmpeg","-v","error","-i",str(output),"-vf","scale=540:960",
            "-c:v","libvpx-vp9","-deadline","realtime","-cpu-used","6","-threads","3",
            "-b:v","0","-crf","32","-c:a","libopus","-b:a","72k",str(preview)])
        if any(not path.is_file() or path.stat().st_size==0 for path in (thumbnail,preview)):
            raise RuntimeError("Browser preview or thumbnail is missing")
        thumbnail.replace(D/thumbnail.name)
        preview.replace(D/preview.name)
    return thumbnail_name,preview_name


def main():
    settings=read("request.json")
    from scene_director import active as scenegraph_active
    use_scenegraph = scenegraph_active()
    combined = use_scenegraph and os.getenv("FACTORY_COMBINED_SCENEGRAPH") == "1"
    if not (D/"plan.json").exists():
        if os.getenv("FACTORY_REQUIRE_CACHED_NARRATION") == "1":
            raise ValueError("Cached replay requires an approved plan. No script was generated.")
        if combined:
            run("Writing and directing in one request", 1,
                [PY, "-u", str(APP/"scenegraph_job.py"), str(D), "--combined"])
        else:
            stage = ("Writing and editorial review" if intelligence_mode(settings) == "production"
                     else "Writing, research and verification")
            run(stage,1,[PY,"-u",str(APP/"intelligence.py"),str(D)])
    plan = read("plan.json")
    entertainment = plan.get("story_version") == ENTERTAINMENT_VERSION
    sources = [] if entertainment else read("research.json")
    if not entertainment:
        write(D/"evidence-audit.json",audit(plan,sources))
    nonces=read("seed-nonces.json") if (D/"seed-nonces.json").exists() else {}
    storyboard = None
    if use_scenegraph:
        if not (combined and (D/"scenegraph-approved.json").is_file()):
            run("Directing scene graph animation", 1, [PY, "-u", str(APP/"scenegraph_job.py"), str(D)])
        storyboard = read("scenegraph-approved.json")
    ep=(materialize(settings,sources,plan,nonces,storyboard) if use_scenegraph
        else materialize(settings,sources,plan,nonces))
    motion=read("motion.json")["shots"]
    if not use_scenegraph:
        coverage=motion_coverage(motion)
        write(D/"motion-review.json",coverage)
        if entertainment or not settings.get("instructions"):
            require_subject_motion(coverage)
    # Each asset is keyed by exact prompt, seed and style; completed valid images survive retries.
    stills=PUBLIC/"stills"
    stills.mkdir(parents=True, exist_ok=True)
    cache=APP/"cache"
    cache.mkdir(exist_ok=True)
    pending=[]
    keys={}
    # Procedural shots can render without stills. A manual regeneration nonce
    # still requests an image for the editor and any later still-based fallback.
    image_shots = [
        shot for index, shot in enumerate(ep["shots"])
        if motion[shot["id"]].get("background") != "procedural" or str(index) in nonces
    ]
    for s in image_shots:
        key=hashlib.sha256(json.dumps([ep["visualStyle"],s["prompt"],s["seed"],"sd-turbo-448x640-v1"]).encode()).hexdigest()
        keys[s["id"]]=key
        if valid_image(cache/f"{key}.webp"):
            shutil.copyfile(cache/f"{key}.webp",stills/(s["id"]+".webp"))
        else:
            pending.append(s["id"])
    state(stage="Generating visuals",step=2,assetsDone=len(image_shots)-len(pending),assetsTotal=len(image_shots))
    for idx in range(0,len(pending),2):
        batch=pending[idx:idx+2]
        run("Generating visuals",2,[PY,"-u","images.py",str(D/"episode.json"),*batch])
        for id in batch:
            output=stills/(id+".webp")
            if not valid_image(output):
                raise ValueError(f"Visual {id} failed image quality check. Edit and retry.")
            shutil.copyfile(output,cache/f"{keys[id]}.webp")
        state(assetsDone=len(image_shots)-len(pending)+idx+len(batch))
    visual_review=[]
    attempts=0
    for previous, shot in zip(ep["shots"],ep["shots"][1:]):
        if any(motion[item["id"]].get("background") == "procedural" for item in (previous, shot)):
            continue
        first, second=(stills/(x["id"]+".webp") for x in (previous,shot))
        score=visual_similarity(first,second)
        row={"pair":[previous["id"],shot["id"]],"initialDistance":round(score,4),
             "promptRevised":shot["editorial"]["revisedAdjacent"]}
        if score<.13 and attempts<2:
            attempts+=1
            alternative=second.with_suffix(".candidate.webp")
            repair_key=hashlib.sha256((keys[shot["id"]]+keys[previous["id"]]+"body-v1").encode()).hexdigest()
            repaired=cache/f"{repair_key}.webp"
            row["retry"]=True
            if not valid_image(repaired):
                original_prompt=shot["prompt"]
                original_asset=cache/f'{keys[shot["id"]]}.webp'
                different=("Extreme close detail at an off-center position; isolate texture and one narrated object"
                           if previous["editorial"]["role"]!="detail" else
                           "Wide side view; use negative space, show the full narrated object")
                shot["prompt"]=f'{different}. {shot["line"]}. No text, no unsupported objects.'
                shot["seed"]+=802
                write(D/"visual-repair-input.json",ep)
                try:
                    run("Revising a similar adjacent visual",2,[PY,"-u","images.py",str(D/"visual-repair-input.json"),shot["id"]])
                    if valid_image(second):
                        shutil.copyfile(second,repaired)
                finally:
                    shot["seed"]-=802
                    shot["prompt"]=original_prompt
                    shutil.copyfile(original_asset,second)
            if valid_image(repaired):
                shutil.copyfile(repaired,alternative)
                new_score=visual_similarity(first,alternative)
                row["retryDistance"]=round(new_score,4)
                row["used"]=new_score>score+.035
                if row["used"]:
                    shutil.copyfile(alternative,second)
                alternative.unlink()
        row["needsVisualReview"]=(row.get("retryDistance",score) if row.get("used") else score)<.13
        visual_review.append(row)
    effects={shot_id:animation["effect"] for shot_id,animation in motion.items() if "effect" in animation}
    processes={shot_id:animation["process"] for shot_id,animation in motion.items() if "process" in animation}
    write(D/"editorial-review.json",{
        "shots":{s["id"]:{**s["editorial"],"blendMs":motion[s["id"]]["blendMs"]} for s in ep["shots"]},
        "pairs":visual_review,
        "repeatedBriefs":repeated_briefs(plan["scenes"],motion),
        "proceduralEffects":effects,
        "processScenes":processes,
    })
    audio_key=narration_cache_key(ep,settings)
    # Active captions can now cross visual cuts, changing the exported frames.
    render_inputs=["editorial-v1","captions-across-cuts-v1",plan,settings]
    if effects:
        render_inputs.append({"cloud-diagrams-v1":effects})
    if processes:
        render_inputs.append({"process-scenes-v1":processes})
    if any(process["setting"] == "gear-pair" and process.get("illustration") == "meshing"
           for process in processes.values()):
        render_inputs.append("gear-meshing-labels-v1")
    if any(process["setting"]=="optics" and process["target"]["material"]=="water-surface"
           for process in processes.values()):
        render_inputs.append("water-interface-angles-v1")
    if any(process["setting"]=="optics" and process["target"]["material"]=="droplets"
           for process in processes.values()):
        render_inputs.append("droplet-scattering-field-v2")
    if any(process["setting"]=="optics" and process["target"]["material"]=="droplets"
           and process.get("wideView") for process in processes.values()):
        render_inputs.append("scattering-before-wide-cut-v1")
    if any(process["setting"]=="water-route" for process in processes.values()):
        render_inputs.append("water-route-terrain-v1")
    if any(process.get("routeFill") for process in processes.values()):
        render_inputs.append("water-route-basin-waves-v1")
    if any(stream.get("construction")=="valley-pipe"
           for process in processes.values() for stream in process.get("streams", [])):
        render_inputs.append("valley-conduit-cutaway-v1")
    if any(stream.get("construction")=="buried"
           for process in processes.values() for stream in process.get("streams", [])):
        render_inputs.append("buried-conduit-cutaway-v2")
    if any(process["setting"]=="channel" and process.get("terrainLight")
           and any(stream.get("construction")=="arches" for stream in process["streams"])
           and all(stream.get("construction")!="valley-pipe" for stream in process["streams"])
           for process in processes.values()):
        render_inputs.append("lit-channel-masonry-barrel-v3")
    if any(process["setting"]=="channel" and
           any(stream.get("construction")=="open-masonry" for stream in process["streams"])
           for process in processes.values()):
        render_inputs.append("open-masonry-surface-v1")
    if any("cloudBank" in process or process.get("wideView")
           for process in processes.values()):
        render_inputs.append("cloud-bank-motion-v2")
    if any(process["setting"]=="droplet-comparison" for process in processes.values()):
        render_inputs.append("droplet-comparison-transfer-v3")
    if any(process["setting"]=="liquid-level" for process in processes.values()):
        render_inputs.append("liquid-level-transfer-v1")
    if any(process["setting"]=="macro" for process in processes.values()):
        render_inputs.append("droplet-macro-light-v1")
    if any(process["setting"]=="cooling" for process in processes.values()):
        render_inputs.append("dew-point-air-sample-v3")
    if any("flowRelease" in process for process in processes.values()):
        render_inputs.append("flow-comparison-drop-v2")
    if any("grade" in process for process in processes.values()):
        render_inputs.append("channel-grade-water-levels-v1")
    if any(process.get("nuclei") and any(stream.get("form")=="droplet"
           for stream in process["streams"]) for process in processes.values()):
        render_inputs.append("condensation-transfer-v1")
    if any(stream.get("form")=="parcel" and "cooling" in stream
           for process in processes.values() for stream in process.get("streams", [])):
        render_inputs.append("cooling-parcel-tracers-v1")
    if any(stream.get("pressureArrows")
           for process in processes.values() for stream in process.get("streams", [])):
        render_inputs.append("pressure-parcel-climb-path-v1")
    if any(process.get("setting") == "sea-voyage" and "stormCue" in process
           for process in processes.values()):
        render_inputs.append("sailing-storm-swells-v3")
    if any(process.get("setting") == "sea-voyage" and process.get("landfall")
           for process in processes.values()):
        render_inputs.append("sailing-landfall-surf-v2")
    if any(process.get("setting") == "human-to-swine" for process in processes.values()):
        render_inputs.append("chamber-transformation-contacts-v2")
    changed_blends = {
        shot["id"]: motion[shot["id"]]["blendMs"] for shot in ep["shots"]
        if motion[shot["id"]]["blendMs"] != shot["editorial"]["blendMs"]
    }
    if changed_blends:
        render_inputs.append({"story-stage-cuts-v1":changed_blends})
    if nonces:
        render_inputs.append({"scene-seed-nonces":sorted(nonces.items())})
    audio_marker=D/"audio-key.txt"
    if not audio_marker.is_file() or audio_marker.read_text()!=audio_key or not (PUBLIC/"mix.wav").is_file() or not (D/"timeline.json").is_file():
        if os.getenv("FACTORY_REQUIRE_CACHED_NARRATION") == "1":
            raise ValueError("Cached narration no longer matches the approved script. No narration was generated.")
        # The audio stage writes the mix and timings separately. Neither is reusable
        # after an interrupted rebuild, even if the editor restores the old script.
        audio_marker.unlink(missing_ok=True)
        run("Narration and word captions",3,[PY,"-u","audio.py",str(D/"episode.json")],guard=False)
        audio_marker.write_text(audio_key)
    else:
        # Timing is cached separately from image prompts and visual motion.
        t=read("timeline.json")
        for old,new in zip(t["shots"],ep["shots"],strict=True):
            old.update({k:v for k,v in new.items() if k not in ("line","emphasis")})
        write(D/"timeline.json",t)
        state(stage="Reusing narration and word captions",step=3)
    audio_report=read("timeline.json")["narration"]
    state(narrationEngine=audio_report["engine"])
    with (PUBLIC/"mix.wav").open("rb") as mix:
        render_inputs.append(hashlib.file_digest(mix,"sha256").hexdigest())
    working_timeline=D/"render-timeline.json"
    run("Synchronizing edit",4,[PY,"animation/retime.py",str(D/"timeline.json"),str(D/"motion.json"),str(working_timeline),"--speed",str(audio_report.get("playbackSpeed",settings["speed"]))],guard=False)
    if use_scenegraph:
        animated_timeline=D/"graph-render-timeline.json"
        run("Rendering and verifying focal subject motion",4,[PY,"-u","animation/scene_raster.py",
            str(working_timeline),str(animated_timeline),"--plates",str(PUBLIC/"motion"),
            "--report",str(D/"graph-motion-review.json")])
        working_timeline=animated_timeline
        render_inputs.append({"scenegraph-plates-v1": [s["animation"]["plate"]
                              for s in read(working_timeline.name)["shots"]]})
    t=read(working_timeline.name)
    checktiming(t)
    extended_pulley_timings = {}
    for shot in t["shots"]:
        planned = processes.get(shot["id"])
        if planned and planned["setting"] == "pulley":
            timing = shot["animation"]["process"]["timing"]
            if timing[1] > planned["timing"][1]:
                extended_pulley_timings[shot["id"]] = timing
    if extended_pulley_timings:
        render_inputs.append({"pulley-late-cue-timing-v1": extended_pulley_timings})
    matched_lifts = [
        shot["id"] for shot in t["shots"]
        if (shot.get("animation") or {}).get("process", {}).get("holdPreviousLift")
    ]
    if matched_lifts:
        render_inputs.append({"pulley-match-cut-v1": matched_lifts})
    full_key=hashlib.sha256(json.dumps(render_inputs).encode()).hexdigest()
    marker=D/"render-key.txt"
    st=read("state.json")
    render_key=st.get("renderKey")
    if "renderKey" not in st and marker.is_file():
        render_key=marker.read_text()
    output=D/st.get("output","missing.mp4")
    candidate=st.get("renderCandidate")
    using_candidate=bool(candidate and candidate["key"]==full_key and (D/candidate["output"]).is_file())
    if using_candidate:
        output=D/candidate["output"]
    elif render_key!=full_key or not output.is_file():
        prior=set(D.glob(f"{D.name}-motion*.mp4"))
        run("Rendering 1080×1920",5,["/bin/zsh","animation/render-motion.sh",str(working_timeline),"full"])
        outputs=list(set(D.glob(f"{D.name}-motion*.mp4"))-prior)
        if len(outputs)!=1:
            raise RuntimeError("Expected one freshly exported MP4")
        output=outputs[0]
        write(output.with_suffix(".timeline.json"),t)
        state(renderCandidate={"key":full_key,"output":output.name})
        using_candidate=True
    export_timeline=output.with_suffix(".timeline.json")
    if export_timeline.is_file():
        t=read(export_timeline.name)
    elif not using_candidate and (D/"motion-timeline.json").is_file():
        t=read("motion-timeline.json")
    words=checktiming(t)
    state(stage="Checking video and audio",step=6)
    probe_result=subprocess.run(
        ["ffprobe","-v","error","-show_error","-show_streams","-show_format","-of","json",str(output)],
        stdout=subprocess.PIPE,
    )
    if probe_result.returncode and using_candidate:
        try:
            probe_error=json.loads(probe_result.stdout)
        except (UnicodeDecodeError,json.JSONDecodeError):
            probe_error={}
        if probe_error.get("error",{}).get("code")==AVERROR_INVALIDDATA:
            state(renderCandidate=None)
    probe_result.check_returncode()
    probe=json.loads(probe_result.stdout)
    try:
        check_export(probe,t)
    except ValueError:
        if using_candidate:
            state(renderCandidate=None)
        raise
    run("Checking full video decode",6,["ffmpeg","-v","error","-xerror","-i",str(output),"-f","null","-"])
    with TemporaryFile(mode="w+t", dir=D) as analysis:
        try:
            run("Checking audio loudness",6,["ffmpeg","-hide_banner","-i",str(output),
                "-vn","-af","ebur128=peak=true","-f","null","-"],stderr=analysis)
        except subprocess.CalledProcessError:
            analysis.seek(0)
            shutil.copyfileobj(analysis,sys.stderr)
            raise
        analysis.seek(0)
        summary=analysis.read().rsplit("Summary:",1)[-1]
    (D/"audio-qc.log").write_text(summary)
    loudness=re.search(r"I:\s+(-?\d+(?:\.\d+)?) LUFS",summary)
    true_peak=re.search(r"Peak:\s+(-?\d+(?:\.\d+)?) dBFS",summary)
    if not (loudness and true_peak):
        if using_candidate:
            state(renderCandidate=None)
        raise ValueError("Audio QC failed: missing loudness or true peak in FFmpeg summary")
    lufs=float(loudness[1])
    peak=float(true_peak[1])
    if not -21<lufs<-9 or peak>-.4:
        if using_candidate:
            state(renderCandidate=None)
        raise ValueError(f"Audio QC failed ({lufs} LUFS, {peak} dBTP)")
    thumbnail,preview=build_browser_media(output)
    if using_candidate and not export_timeline.is_file():
        # Candidates created by older workers lack an export-specific timeline.
        write(export_timeline,t)
    qa={"words":words,"duration":float(probe["format"]["duration"]),"size":output.stat().st_size,"lufs":lufs,"truePeak":peak}
    write(D/"qa.json",qa)
    state(status="complete",stage="Ready to watch",step=7,output=output.name,
          thumbnailFile=thumbnail,previewFile=preview,renderKey=full_key,renderCandidate=None,
          finished=time.time(),error=None,qa=qa)
    print(f"Verified {words} word cues, {qa['duration']:.2f}s, {lufs} LUFS, {peak} dBTP",flush=True)


if __name__=="__main__":
    try:
        with (APP/"generation.lock").open("a") as lock:
            try:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise RuntimeError("A local worker already owns the generation slot") from exc
            main()
    except KeyboardInterrupt:
        if read("state.json")["status"]!="complete":
            state(status="cancelled",stage="Cancelled",finished=time.time())
        raise SystemExit(130)
    except Exception as exc:
        print(f"Job failed: {exc}",flush=True)
        state(status="error",error=str(exc),finished=time.time())
        raise
