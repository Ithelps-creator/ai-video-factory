"""Run the MVP titles in sequence with the ordinary standalone worker."""
import argparse
import fcntl
import json
from pathlib import Path
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "factory"))
from server import ID, JOBS, settings, write

TITLES = (
    "What if all men in the world died?",
    "What if Earth stopped rotating?",
    "What if water froze from the bottom up?",
)
MANIFEST = ROOT / ".scratch" / "mvp-acceptance.json"


def main(research_only=False, story_offline=False, title=None):
    MANIFEST.parent.mkdir(exist_ok=True)
    manifest = json.loads(MANIFEST.read_text()) if MANIFEST.is_file() else {}
    failures = 0
    for title in ((title,) if title else TITLES):
        request = settings({"topic": title})
        if title not in manifest:
            job = JOBS / f"job-{uuid.uuid4().hex[:12]}"
            job.mkdir()
            write(job / "request.json", request)
            write(job / "state.json", {"status": "new", "created": time.time(),
                                       "step": 0, "stage": "Starting"})
            manifest[title] = job.name
            write(MANIFEST, manifest)
        else:
            if not ID.fullmatch(manifest[title]):
                raise ValueError("Invalid acceptance job ID")
            job = JOBS / manifest[title]
            if json.loads((job / "request.json").read_text()) != request:
                raise ValueError(f"Acceptance job settings changed: {job.name}")

        print(f"{title} [{job.name}]", flush=True)
        status = json.loads((job / "state.json").read_text())
        if research_only or story_offline:
            log = job / ("mvp-creative-offline.log" if story_offline else "mvp-research-v5.log")
            with log.open("a") as output:
                result = subprocess.run([sys.executable, str(ROOT.parent / "blackhole-short/watch.py"),
                                         sys.executable, "-u", str(ROOT / "factory/intelligence.py"),
                                         str(job), "--story-offline" if story_offline else "--research-only"], cwd=ROOT, stdout=output,
                                        stderr=subprocess.STDOUT)
            failures += bool(result.returncode)
            print(f"{'Failed' if result.returncode else 'Package ready for evidence review'}: {log}", flush=True)
            if not result.returncode:
                print(job / ("creative-offline-cf2/validated-story.json" if story_offline else "research.json"),
                      flush=True)
            continue
        if status["status"] != "complete":
            if status["status"] in {"running", "cancelling"}:
                raise RuntimeError(f"Job still active: {job.name}")
            log = job / "mvp-run.log"
            with log.open("a") as output:
                result = subprocess.run([sys.executable, "-u", str(ROOT / "factory/worker.py"), str(job)],
                                        cwd=ROOT, stdout=output, stderr=subprocess.STDOUT)
            if result.returncode:
                print(f"Stopped at {job.name}. Inspect {log} before retrying.", flush=True)
                return 1
            status = json.loads((job / "state.json").read_text())
        if status["status"] != "complete" or not (job / status.get("output", "")).is_file():
            raise ValueError(f"Worker did not produce a verified export: {job.name}")
        print(f"{job / status['output']}\n{json.dumps(status['qa'])}", flush=True)
    return int(bool(failures))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--research-only", action="store_true")
    modes.add_argument("--story-offline", action="store_true")
    parser.add_argument("--title", choices=TITLES)
    args = parser.parse_args()
    scratch = ROOT / ".scratch"
    scratch.mkdir(exist_ok=True)
    with (scratch / "mvp-acceptance.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit("An MVP acceptance run is already active")
        if args.research_only or args.story_offline:
            with (ROOT / "factory/generation.lock").open("a") as generation:
                try:
                    fcntl.flock(generation, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    sys.exit("A factory job is already active")
                sys.exit(main(research_only=args.research_only, story_offline=args.story_offline, title=args.title))
        sys.exit(main(title=args.title))
