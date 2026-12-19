"""Preflight or replay an approved factory job with one optional Gemini request."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
FACTORY = ROOT / "factory"
REMOTION = ROOT.parent / "remotion-project"
WATCH = ROOT.parent / "blackhole-short/watch.py"
LEDGER = ROOT / ".scratch/cloud-intelligence-v1"
DEFAULT_SOURCE = "job-000000000000"
sys.dont_write_bytecode = True
sys.path.insert(0, str(FACTORY))
import cloud_intelligence as cloud
import intelligence
import scene_director as director
import server


def load(path):
    return json.loads(path.read_text())


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def source_inputs(source_id):
    if not server.ID.fullmatch(source_id):
        raise ValueError("Expected an existing factory job ID")
    source = FACTORY / "jobs" / source_id
    state = load(source / "state.json")
    if state["status"] != "complete" or not (source / state["output"]).is_file():
        raise ValueError("Cached replay requires a completed source export")
    request = load(source / "request.json")
    plan = load(source / "plan.json")
    settings = dict(request)
    sources = [] if plan.get("story_version") == intelligence.ENTERTAINMENT_VERSION else load(source / "research.json")
    with patch.object(sys, "argv", ["worker.py", str(source)]):
        worker = runpy.run_path(str(FACTORY / "worker.py"))
    episode, _, _ = worker["build_episode"](settings, sources, plan, {}, source_id)
    intelligence.validate_technical_plan(plan, settings, seven_scenes=True)
    timeline = load(source / "timeline.json")
    export = load((source / state["output"]).with_suffix(".timeline.json"))
    if ([shot["line"] for shot in episode["shots"]] != [shot["line"] for shot in timeline["shots"]]
            or worker["narration_cache_key"](episode, settings) != (source / "audio-key.txt").read_text().strip()
            or not worker["checktiming"](timeline) or not worker["checktiming"](export)):
        raise ValueError("Approved script and cached voice or word timings do not match")
    mix = REMOTION / "public" / source_id / "mix.wav"
    with subprocess.Popen(["ffprobe", "-v", "error", "-select_streams", "a:0",
                           "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(mix)],
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as probe:
        audio, _ = probe.communicate(timeout=10)
    if probe.returncode or audio.strip() != "audio":
        raise ValueError("Cached source mix is missing or invalid")
    replay_id = "job-" + hashlib.sha256(f"graph-acceptance-v1:{source_id}".encode()).hexdigest()[:12]
    replay = FACTORY / "jobs" / replay_id
    return source, replay, mix, settings, plan, timeline, export


def provider_status(settings, plan, replay):
    fingerprint, data, schema, maximum = director.request_inputs(settings["topic"], plan["scenes"])
    prompt, body, _ = cloud.generation_body(director.visual_model(), director.STAGE, director.GUIDE, data, schema,
                                          maximum, native_schema=True)
    context = replay / "scenegraph"
    response_hash = hashlib.sha256(cloud.encode([director.visual_model(), body]).encode()).hexdigest()
    cache = (context / f"scene-book-{fingerprint}.json").is_file() or (LEDGER / f"{response_hash}.json").is_file()
    ledger_path = LEDGER / "usage.json"
    day = load(ledger_path).get(time.strftime("%Y-%m-%d", time.gmtime()), {}) if ledger_path.is_file() else {}
    for provider in ("groq", "gemini"):
        meter = day.get(provider, {})
        rows = meter.get("attempts", [])
        requests, tokens, reserve = cloud.request_budget(provider, prompt, maximum)
        used = sum(row["charged_for_limit"] for row in rows)
        account = (f"{len(rows)} UTC-day attempts; disabled for this replay" if provider == "groq"
                   else f"{len(rows)}/{requests} UTC-day attempts")
        print(f"{provider}: {account}, {used}/{tokens} accounted tokens")
        if provider == "gemini":
            fits = len(rows) < requests and used + reserve <= tokens and meter.get("pause_until", 0) <= time.time()
            print(f"Gemini scene book: {'cached' if cache else f'needs one attempt and a {reserve:,}-token reservation'}")
    print(f"Tavily: {load(ROOT / '.scratch/tavily-v5/usage.json')['basic_attempts']} historical attempts; zero requested")
    if not cache and ((context / "acceptance-live-attempt").is_file() or not fits):
        raise ValueError("No matching cache and the one-request allowance or existing Gemini budget is unavailable")
    return cache


def preflight(inputs):
    source, replay, _, settings, plan, _, _ = inputs
    errors = []
    print(f"Approved script and mix match: {source.name}, {len(plan['scenes'])} scenes; replay {replay.name}")
    try:
        cached = provider_status(settings, plan, replay)
    except (OSError, ValueError, KeyError) as error:
        cached = False
        errors.append(str(error))
    try:
        cloud.keychain("gemini")
        print("Gemini Keychain item: accessible")
    except cloud.CloudError:
        print("Gemini Keychain item: unavailable")
        if not cached:
            errors.append("Gemini Keychain item unavailable and there is no matching scene book")
    watchdog = runpy.run_path(str(WATCH))
    try:
        pressure, swap = watchdog["sample_memory"]()
        rss = watchdog["process_group_rss"](os.getpgrp())
        print(f"Watchdog telemetry: pressure={pressure}, swap={swap:.2f} MiB, group RSS={rss/1024**2:.1f} MiB")
        if pressure != 1:
            errors.append("Watchdog pressure is above green")
    except (OSError, subprocess.SubprocessError, ValueError, TypeError):
        errors.append("Watchdog macOS telemetry is unavailable in this shell")
    for location in (ROOT, REMOTION, WATCH.parent):
        free = shutil.disk_usage(location).free / 1024**3
        print(f"{location.name}: {free:.2f} GiB free")
        if free < 10:
            errors.append(f"{location} is below the watchdog's 10 GiB minimum")
    candidates = sorted((REMOTION / "node_modules/.remotion/chrome-headless-shell").glob(
        "*/mac-arm64/*/chrome-headless-shell"))
    executable = next((path for path in reversed(candidates) if path.is_file() and os.access(path, os.X_OK)), None)
    try:
        if executable is None:
            raise FileNotFoundError("Bundled Chromium")
        version = subprocess.check_output([str(executable), "--version"], text=True, timeout=10)
        print(f"Bundled Chromium: {version.strip()}")
    except (OSError, subprocess.SubprocessError):
        errors.append("Bundled Chromium was not executable")
    if errors:
        raise ValueError("; ".join(errors))
    return executable


def stage_replay(inputs):
    source, replay, mix, _, _, timeline, _ = inputs
    media = REMOTION / "public" / replay.name
    handoff = {"source": source.name, "mix_sha256": digest(mix),
               **{name: digest(source / name) for name in ("request.json", "plan.json", "audio-key.txt", "timeline.json")}}
    marker = replay / "scenegraph-acceptance.json"
    if replay.exists():
        if not marker.is_file() or load(marker) != handoff:
            raise ValueError(f"Replay directory collision or changed source files: {replay}")
        if any(digest(replay / name) != handoff[name] for name in ("request.json", "plan.json", "audio-key.txt")):
            raise ValueError("Staged approved script does not match the source")
        if digest(media / "mix.wav") != handoff["mix_sha256"]:
            raise ValueError("Staged audio no longer matches the original mix")
        return
    replay.mkdir()
    for name in ("request.json", "plan.json", "audio-key.txt", "research.json"):
        if (source / name).is_file():
            shutil.copyfile(source / name, replay / name)
    media.mkdir()
    shutil.copyfile(mix, media / "mix.wav")
    intelligence.write(replay / "timeline.json", {**timeline, "slug": replay.name})
    intelligence.write(replay / "state.json", {"status": "new", "created": time.time(), "step": 0})
    intelligence.write(marker, handoff)


def browser_smoke(source):
    import json
    from pathlib import Path

    props = Path(source) / "render-timeline.json"
    if not props.is_file():
        raise ValueError(f"Missing render timeline: {props}")

    runner = """
import runpy, signal, sys
def expired(signum, frame):
    raise TimeoutError("Guarded render probe exceeded 120 seconds")
signal.signal(signal.SIGALRM, expired)
signal.alarm(120)
sys.argv = sys.argv[1:]
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
finally:
    signal.alarm(0)
"""

    def guarded(*args, cwd=None):
        subprocess.run(
            [sys.executable, "-B", "-c", runner,
             str(WATCH), *map(str, args)],
            cwd=cwd, check=True
        )

    with TemporaryDirectory(prefix="factory-render-probe-") as folder:
        output = Path(folder) / "test.mp4"

        guarded(
            "./node_modules/.bin/remotion", "render",
            "src/index.ts", "EditorialShort", output,
            f"--props={props}",
            "--frames=0-29", "--scale=0.25",
            "--concurrency=1", "--muted",
            "--codec=h264", "--is-production=false",
            cwd=REMOTION
        )

        guarded("ffmpeg", "-v", "error", "-xerror",
                "-i", output, "-f", "null", "-")

        info = subprocess.check_output(
            ["ffprobe", "-v", "error",
             "-select_streams", "v:0",
             "-count_frames", "-show_entries",
             "stream=nb_read_frames",
             "-of", "json", str(output)],
            text=True, timeout=15
        )

        frames = int(json.loads(info)["streams"][0]["nb_read_frames"])
        if frames != 30:
            raise ValueError(f"Expected 30 frames, got {frames}")

    print("PASS: guarded Remotion render and full decode (30 frames)")


def verify(inputs):
    _, replay, mix, _, _, _, original = inputs
    state = load(replay / "state.json")
    if state["status"] != "complete":
        raise ValueError("Normal worker did not mark the replay complete")
    output = replay / state["output"]
    actual = load(output.with_suffix(".timeline.json"))
    motion = load(replay / "graph-motion-review.json")
    if (not output.is_file() or len(motion) != len(actual["shots"])
            or any(not check["passed"] for check in motion.values())
            or [shot["line"] for shot in actual["shots"]] != [shot["line"] for shot in original["shots"]]
            or [shot["words"] for shot in actual["shots"]] != [shot["words"] for shot in original["shots"]]
            or digest(REMOTION / "public" / replay.name / "mix.wav") != digest(mix)):
        raise ValueError("Replay video, caption timing, motion, or cached audio did not match")
    subprocess.run([sys.executable, str(WATCH), "ffmpeg", "-v", "error", "-xerror",
                    "-i", str(output), "-f", "null", "-"], check=True)
    print(f"PASS {len(motion)} moving scenes, cached narration and exact caption timings; {state['qa']}")
    print(f"MP4: {output}")
    print(f"Raw provider response: {replay / 'scenegraph' / 'provider-*.json'} (present for a live response)")
    print(f"Rendered subject measurements: {replay / 'graph-motion-review.json'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("preflight", "run"))
    parser.add_argument("--source", default=DEFAULT_SOURCE, help="Completed factory job to replay")
    args = parser.parse_args()
    os.environ.update(FACTORY_ANIMATOR="scenegraph", FACTORY_REQUIRE_CACHED_NARRATION="1",
                      FACTORY_SCENEGRAPH_ONCE="1", FACTORY_GROQ_DAILY_REQUESTS="0", FACTORY_TAVILY_MAX_REQUESTS="0")
    inputs = source_inputs(args.source)
    chrome = preflight(inputs)
    if args.action == "preflight":
        print("Read-only preflight passed. Guarded Chromium render smoke will run before any request.")
        return
    _, replay, *_ = inputs
    with (ROOT / ".scratch/scenegraph-acceptance.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        stage_replay(inputs)
        if load(replay / "state.json")["status"] != "complete":
            browser_smoke(inputs[0])
            print(f"Running guarded factory replay {replay.name}; log {replay / 'run.log'}", flush=True)
            with (replay / "run.log").open("a") as log, subprocess.Popen(
                [sys.executable, "-u", str(FACTORY / "worker.py"), str(replay)], cwd=ROOT,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            ) as process:
                for line in process.stdout:
                    print(line, end="", flush=True)
                    log.write(line)
                    log.flush()
                if process.wait():
                    raise ValueError(f"Worker stopped; inspect {replay / 'run.log'}")
        verify(inputs)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.stdout.flush()
        print(f"BLOCKED: {error}", file=sys.stderr)
        sys.exit(1)
