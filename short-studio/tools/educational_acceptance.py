"""Run sequential title-only acceptance using the dashboard's production worker."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "factory"))
import server
from intelligence import intelligence_mode
from scene_director import active as scenegraph_active

TITLES = (
    "Why do airplanes leave white trails?",
    "How does a microwave heat food?",
    "Why do stars twinkle?",
    "How does a refrigerator stay cold?",
    "How do rockets move in space?",
)
SCRATCH = ROOT / ".scratch"


def run(titles, manifest_path, open_first):
    manifest = server.file_json(manifest_path) if manifest_path.is_file() else {}
    for index, title in enumerate(titles):
        body = {"topic": title}
        request = server.settings(body)
        job_id = manifest.get(title)
        if job_id is not None:
            if not server.ID.fullmatch(job_id):
                raise ValueError("Invalid educational acceptance job ID")
            job = server.JOBS / job_id
            if server.file_json(job / "request.json") != request:
                raise ValueError(f"Acceptance settings changed for {job_id}")
        else:
            job = None
        status = server.file_json(job / "state.json") if job else {}
        if status.get("status") != "complete":
            if status.get("status") in {"running", "cancelling"}:
                raise RuntimeError(f"{job.name} is still active")
            disk = shutil.disk_usage(ROOT).free / 1024**3
            if disk < 10:
                raise RuntimeError(f"Only {disk:.2f} GiB free. Production requires at least 10 GiB.")
            if job is None:
                job = server.create_job(body)
                manifest[title] = job.name
                server.write(manifest_path, manifest)
            print(f"Starting {title} [{job.name}] with {disk:.2f} GiB free. Log {job / 'run.log'}", flush=True)
            process = server.start(job, env={**os.environ, "FACTORY_TAVILY_MAX_REQUESTS": "0"}, background=False)
            try:
                last_stage = None
                while True:
                    try:
                        process.wait(timeout=2)
                        break
                    except subprocess.TimeoutExpired:
                        stage = server.file_json(job / "state.json").get("stage")
                        if stage and stage != last_stage:
                            print(f"{job.name} {stage}", flush=True)
                            last_stage = stage
            except KeyboardInterrupt:
                if process.poll() is None:
                    try:
                        os.killpg(process.pid, signal.SIGINT)
                    except ProcessLookupError:
                        pass
                raise
            finally:
                server.reap(job.name, process)
            status = server.file_json(job / "state.json")
        if status.get("status") != "complete":
            print(f"FAILED {title} [{job.name}] {status.get('error') or status['status']}. Log {job / 'run.log'}",
                  flush=True)
            return 1
        output = job / status["output"]
        qa = status["qa"]
        if (output.parent != job or output.suffix != ".mp4" or not output.is_file()
                or output.stat().st_size != qa["size"] or not output.with_suffix(".timeline.json").is_file()):
            raise ValueError(f"Verified export or timeline is missing or changed for {job.name}")
        print(f"PASS {title}\n{output.resolve()}\n{json.dumps(qa)}", flush=True)
        if index == 0 and open_first:
            subprocess.run(["/usr/bin/open", str(output)], check=False)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("titles", nargs="*", help="Run these titles instead of the default acceptance sequence")
    parser.add_argument("--open-first", action="store_true", help="Open the first verified MP4 on macOS")
    args = parser.parse_args()
    SCRATCH.mkdir(exist_ok=True)
    with (SCRATCH / "educational-acceptance.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.exit(1, "An educational acceptance run is already active\n")
        try:
            mode = intelligence_mode()
        except ValueError as error:
            parser.error(str(error))
        manifest = "educational-acceptance-v1.json" if mode == "local" else f"{mode}-acceptance-v1.json"
        if scenegraph_active():
            manifest = manifest.replace(".json", "-scenegraph.json")
        return run(args.titles or TITLES, SCRATCH / manifest, args.open_first)


if __name__ == "__main__":
    sys.exit(main())
