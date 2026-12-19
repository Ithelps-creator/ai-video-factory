"""Loopback handlers for the isolated Physics Animation workspace."""
from io import BytesIO
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import time
from urllib.parse import unquote

import numpy as np

from .audio import LIMITS, PROFILES, audio_info, ffmpeg, probe
from .reverb import PRESETS as REVERB_PRESETS, LIMITS as REVERB_LIMITS, custom_ir, validate as validate_reverb
from .reverb_jobs import REFERENCE_VIDEO, settings_for_preview
from .reverb_gallery import GALLERY, directory as gallery_directory
from .engines import BASE, CAMERAS, FIELDS, REGISTRY, ROOT, number
from .storage import DATA, defaults, digest, folder, prepare, read, save_project, uid, write

WATCH = Path(__file__).resolve().parents[3]/"blackhole-short/watch.py"
PYTHON = Path(__import__("os").environ.get("AVF_PYTHON", __import__("sys").executable))
MAX_UPLOAD = 64*1024**2
UPLOAD_LOCK = threading.Lock()
ACTIVE = {}
LOCK = threading.RLock()
TERMINAL = {"completed", "failed", "interrupted", "canceled"}
KINDS = {"render", "preview", "motion", "ending", "original", "muffled", "revealed", "acoustic", "search", "reverb-preview", "marker-search", "arrangement-audition", "directed", "directed-preview"}


def ensure_tools():
    for name, path in (("Python environment", PYTHON), ("memory watchdog", WATCH)):
        if not path.is_file():
            raise ValueError(f"Missing {name}: {path}")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise ValueError("Install FFmpeg and FFprobe or make them available on the local PATH.")


def records(kind, filename):
    return [read(p) for p in (DATA/kind).glob(f"*/{filename}")]


def jobs():
    with LOCK:
        items = records("jobs", "state.json")
        for item in items:
            if item["status"] not in TERMINAL and item["id"] not in ACTIVE:
                try:
                    os.kill(read(folder("jobs", item["id"])/"owner.json")["pid"], 0)
                except (ProcessLookupError, FileNotFoundError):
                    directory = folder("jobs", item["id"])
                    if (directory/"cancel").exists():
                        item.update(status="canceled", stage="Canceled", error=None)
                    else:
                        item.update(status="interrupted", stage="Interrupted",
                                    error="Worker stopped. Submit again to reuse verified caches.")
                    write(directory/"state.json", item)
                    shutil.rmtree(directory/"work", ignore_errors=True)
        return sorted(items, key=lambda x: x["created"], reverse=True)


def wait(directory, proc):
    result = proc.wait()
    with LOCK:
        ACTIVE.pop(directory.name, None)
        shutil.rmtree(directory/"work", ignore_errors=True)
        item = read(directory/"state.json")
        if item["status"] not in TERMINAL:
            canceled = (directory/"cancel").exists()
            tail = (directory/"render.log").read_text(errors="replace")[-3000:]
            error = ("Mac memory watchdog could not read host telemetry. Start the factory from macOS Terminal."
                     if "Operation not permitted" in tail else f"Guarded worker exited ({result}). See local render log.")
            write(directory/"state.json", {**item, "status": "canceled" if canceled else "failed",
                                          "stage": "Canceled" if canceled else "Failed",
                                          "error": None if canceled else error})


def submit(body):
    ensure_tools()
    project, _, _, _ = prepare(body["project"])
    kind = body["kind"]
    if kind not in KINDS:
        raise ValueError("Unknown render action.")
    if project["sync"] == "search" and kind in {"render", "preview", "ending"}:
        raise ValueError("Search for a matching simulation and choose Use seed before rendering.")
    from .sections import sync_revision, transitions
    ending_hold = None
    if (project["sections"] or project["sync_receipt"]) and kind in {"preview", "render", "ending"}:
        receipt = project["sync_receipt"]
        if not isinstance(receipt, dict) or set(receipt) != {"job", "candidate"}:
            raise ValueError("Find and accept a matching animation first.")
        try:
            directory = folder("jobs", receipt["job"])
            index = receipt["candidate"]
            if type(index) is not int or index < 0:
                raise ValueError("Invalid candidate.")
            candidate = read(directory/"state.json")["marker_candidates"][index]
            snapshot = read(directory/"request.json")["project"]
            if (sync_revision(snapshot) != sync_revision(project) or
                    candidate["physics"] != project["physics"] or candidate["offset"] != project["marker_offset"]
                    or project["sync"] != "markers"):
                raise ValueError("Outdated candidate.")
        except (OSError, KeyError, IndexError, TypeError, ValueError):
            raise ValueError("The accepted animation is outdated. Find a new match.") from None
        if kind == "render" and project["sections"] and not candidate.get("exact") and body.get("accept_approximate") is not True:
            raise ValueError("Confirm the approximate match before exporting.")
        if "export_ready" in candidate:
            if not candidate["export_ready"]:
                raise ValueError("The candidate does not fit the locked duration with an allowed ending hold.")
            ending_hold = candidate["ending_hold"]
    request = dict(project=project, kind=kind)
    if kind in {"directed","directed-preview"}:
        from .directed import compile_timeline
        compile_timeline(project)
        request["final_clearance"] = body.get("final_clearance") is True
    if ending_hold is not None:
        request["ending_hold"] = ending_hold
    if kind == "render" and project["sections"]:
        request["accept_approximate"] = body.get("accept_approximate") is True
    if kind == "marker-search":
        if project["sections"] and project.get("allow_offset_search"):
            raise ValueError("Arrangement synchronization requires the locked music segment.")
        if not project["asset"] or not (project["markers"] or transitions(project)):
            raise ValueError("Upload music and add at least one marker.")
        request["budget"]=int(number(body.get("budget",16),4,256))
    if kind == "reverb-preview":
        request.update(settings_for_preview(body))
    if kind == "search":
        request.update(attempts=int(number(body.get("attempts", 8), 1, 32)),
                       target=number(body.get("target", 58), .1, 85))
    with LOCK:
        key = digest(request)
        for job in jobs():
            if job["status"] not in TERMINAL:
                if job["key"] == key:
                    return job
                raise ValueError("A physics job is running. Wait or cancel it before submitting another.")
        directory = folder("jobs", uid())
        state = dict(id=directory.name, kind=kind, project_id=project.get("id"), key=key,
                     status="queued", stage="Queued", created=time.time())
        write(directory/"request.json", request)
        write(directory/"state.json", state)
        with (directory/"render.log").open("wb") as log:
            proc = subprocess.Popen([str(PYTHON), str(WATCH), str(PYTHON), "-u", "-m",
                                     "physics_studio.worker", directory.name], cwd=ROOT/"factory",
                                    stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        # Keep this PID separate from worker stage writes.
        write(directory/"owner.json", {"pid": proc.pid})
        ACTIVE[directory.name] = proc
        threading.Thread(target=wait, args=(directory, proc), daemon=True).start()
        return state


def upload(handler):
    ensure_tools()
    name = unquote(handler.headers.get("X-File-Name", ""))
    extension = Path(name).suffix.lower()
    size = int(handler.headers.get("Content-Length", "0"))
    if extension not in {".mp3", ".wav", ".m4a"} or not 0 < size <= MAX_UPLOAD:
        raise ValueError("Choose a supported MP3, WAV or M4A up to 64 MiB.")
    directory = folder("assets", uid())
    directory.mkdir(parents=True)
    path = directory/("music"+extension)
    import hashlib
    source_hash = hashlib.sha256()
    try:
        with path.open("xb") as out:
            while size:
                chunk = handler.rfile.read(min(size, 256*1024))
                if not chunk:
                    raise ValueError("Upload ended early.")
                size -= len(chunk)
                out.write(chunk)
                source_hash.update(chunk)
        info = audio_info(path)
        if not 0 < info["duration"] <= 7200:
            raise ValueError("Music must be at most two hours.")
        pcm = np.frombuffer(ffmpeg("-i", path, "-vn", "-ac", "1", "-ar", "400",
                                   "-f", "f32le", "-", capture=True), "<f4")
        if not len(pcm) or not np.isfinite(pcm).all() or np.max(np.abs(pcm)) < .00001:
            raise ValueError("The music is silent or unreadable.")
        waveform = [round(float(np.max(np.abs(x))), 4) for x in np.array_split(pcm, min(1600, len(pcm)))]
        metadata = dict(**info, id=directory.name, stored=path.name, name=Path(name).name[:150],
                        sha256=source_hash.hexdigest(), waveform=waveform)
        write(directory/"asset.json", metadata)
        return metadata
    except BaseException:
        shutil.rmtree(directory)
        raise


def upload_impulse(handler):
    import hashlib
    size=int(handler.headers.get("Content-Length","0"))
    name=unquote(handler.headers.get("X-File-Name",""))
    if Path(name).suffix.lower()!=".wav" or not 44<size<=4*1024**2:
        raise ValueError("Choose a WAV impulse response under 4 MiB.")
    raw=handler.rfile.read(size)
    if len(raw)!=size or raw[:4] not in {b"RIFF",b"RF64"} or raw[8:12]!=b"WAVE":
        raise ValueError("Invalid WAV impulse response.")
    directory=folder("impulses",uid())
    directory.mkdir(parents=True)
    try:
        path=directory/"impulse.wav"
        path.write_bytes(raw)
        info=probe(path)
        stream=next(s for s in info["streams"] if s["codec_type"]=="audio")
        if stream["channels"] not in (1,2) or not 8000<=int(stream["sample_rate"])<=96000:
            raise ValueError("Impulse must be mono or stereo at 8–96 kHz.")
        duration=float(info["format"]["duration"])
        if not .001<=duration<=4:
            raise ValueError("Impulse must be no longer than four seconds.")
        custom_ir(path)
        metadata=dict(id=directory.name,name=Path(name).name[:120],duration=duration,
                      sha256=hashlib.sha256(raw).hexdigest())
        write(directory/"impulse.json",metadata)
        return metadata
    except BaseException:
        shutil.rmtree(directory)
        raise


def reverb_library():
    return dict(presets=REVERB_PRESETS, limits=REVERB_LIMITS,
                custom=records("reverb-presets","preset.json"), impulses=records("impulses","impulse.json"))


def save_reverb(body):
    config=validate_reverb(body["settings"])
    if config is None:
        raise ValueError("Choose a preset to customize first.")
    name=str(body["name"]).strip()
    if not 1<=len(name)<=80:
        raise ValueError("Preset requires a name (1–80 characters).")
    ident=body.get("id") or uid()
    data=dict(id=ident,name=name,settings=config)
    write(folder("reverb-presets",ident)/"preset.json",data)
    return data


def get(handler, path):
    parts = path.strip("/").split("/")
    part = parts[2:]
    if part == ["reverb-gallery"]:
        return handler.json(gallery_directory())
    if len(part)==2 and part[0]=="reverb-gallery":
        for item in gallery_directory()["samples"]:
            if item["id"]==part[1]:
                path=(GALLERY/item["path"]).resolve()
                if path.is_relative_to(GALLERY.resolve()) and path.suffix==".mp4":
                    return handler.send_file(path)
        return handler.json({"error":"Gallery sample not found."},404)
    if part == ["reverb"]:
        return handler.json(reverb_library())
    if part == ["reverb-reference"]:
        return handler.send_file(REFERENCE_VIDEO)
    if len(part)==3 and part[0]=="jobs" and part[2] in {"reverb","reverb-A","reverb-B","reverb-Dry"}:
        directory=folder("jobs",part[1])
        if read(directory/"state.json").get("reverb_preview"):
            if part[2]=="reverb":
                return handler.json(read(directory/"reverb.json"))
            return handler.send_file(directory/(part[2]+".wav"))
    if not part:
        return handler.json(dict(defaults=defaults(), baseline=BASE, cameras=CAMERAS, fields=FIELDS,
                                 profiles=PROFILES, audio_limits=LIMITS,
                                 engines=[dict(id=e.id, title=e.title, description=e.description,
                                               version=e.version, triggers=e.triggers) for e in REGISTRY.values()],
                                 projects=records("projects", "project.json"), jobs=jobs(),
                                 assets=records("assets", "asset.json")))
    if len(part) == 2 and part[0] == "jobs":
        directory = folder("jobs", part[1])
        state = next(j for j in jobs() if j["id"] == part[1])
        return handler.json({**state, "request": read(directory/"request.json")})
    if len(part) == 3 and part[0] == "jobs" and part[2] == "metadata":
        directory = folder("jobs", part[1])
        return handler.send_file(directory/"metadata.json")
    if len(part) == 3 and part[2] == "media":
        if part[0] == "assets":
            directory = folder("assets", part[1])
            asset = read(directory/"asset.json")
            return handler.send_file(directory/asset["stored"])
        if part[0] == "jobs":
            directory = folder("jobs", part[1])
            state = read(directory/"state.json")
            if state.get("status") == "completed" and state.get("output"):
                return handler.send_file(directory/state["output"])
    return handler.json({"error": "Physics item not found."}, 404)


def post(handler, path, body):
    part = path.split("/")[-1]
    if part == "reverb-save":
        return handler.json(save_reverb(body))
    if part == "reverb-delete":
        (folder("reverb-presets",body["id"])/"preset.json").unlink()
        return handler.json({"deleted":True})
    if part == "impulse":
        if not UPLOAD_LOCK.acquire(blocking=False):
            raise ValueError("Another upload is in progress.")
        try:
            return handler.json(upload_impulse(handler),201)
        finally:
            UPLOAD_LOCK.release()
    if part == "upload":
        if not UPLOAD_LOCK.acquire(blocking=False):
            raise ValueError("Another music upload is in progress.")
        try:
            return handler.json(upload(handler), 201)
        finally:
            UPLOAD_LOCK.release()
    if part == "save":
        return handler.json(save_project(body["project"], body.get("id")))
    if part == "delete":
        file = folder("projects", body["id"])/"project.json"
        file.unlink()
        return handler.json({"deleted": True})
    if part == "submit":
        return handler.json(submit(body), 202)
    if part == "repeat":
        snapshot = read(folder("jobs", body["id"])/"request.json")
        project = snapshot["project"]
        if REGISTRY[project["engine"]].version != project["engine_version"]:
            raise ValueError("The saved render used a different engine version. Use Reuse settings to render with the current engine.")
        return handler.json(submit(snapshot), 202)
    if part == "clear-temporary":
        for state in jobs():
            if state["status"] in {"canceled", "failed", "interrupted"}:
                shutil.rmtree(folder("jobs", state["id"])/"work", ignore_errors=True)
        return handler.json({"cleared": True})
    if part == "cancel":
        ident = body["id"]
        directory = folder("jobs", ident)
        with LOCK:
            state = read(directory/"state.json")
            if state["status"] not in TERMINAL:
                (directory/"cancel").touch()
                proc = ACTIVE.get(ident)
                if proc and proc.poll() is None:
                    proc.send_signal(signal.SIGINT)
        return handler.json({"cancel": True})
    if part == "reveal":
        directory = folder("jobs", body["id"])
        state = read(directory/"state.json")
        output = directory/state["output"]
        if state["status"] != "completed" or not output.is_file():
            raise ValueError("Export is missing.")
        subprocess.run(["open", "-R", str(output)], check=True)
        return handler.json({"revealed": True})
    if part == "still":
        p, engine, config, _ = prepare(body["project"])
        with LOCK, TemporaryDirectory() as tmp:
            native = Path(tmp)/"shade.dylib"
            output = Path(tmp)/"frame.jpg"
            engine.shader(native)
            engine.still(config, p["camera"], native, output)
            return handler.send_file(output)
    return handler.json({"error": "Physics action not found."}, 404)
