"""Guarded cache-only research checks. This entry point never runs a provider."""
import fcntl
import json
from pathlib import Path
import subprocess
import sys

from mvp_acceptance import JOBS, MANIFEST, ROOT, TITLES, settings, write

UNFAMILIAR = ("How do tree rings record drought?", "What if a city lost its streetlights for a year?")
WATCH = ROOT.parent / "blackhole-short/watch.py"
INTELLIGENCE = ROOT / "factory/intelligence.py"


def guarded(label, args, log):
    with log.open("a") as output:
        result = subprocess.run([sys.executable, str(WATCH), sys.executable, "-u", *map(str, args)],
                                cwd=ROOT, stdout=output, stderr=subprocess.STDOUT)
    print(f"{label}: exit {result.returncode} | {log}", flush=True)
    return result.returncode == 0


def main():
    base = ROOT / ".scratch/research-reliability"
    base.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST.read_text())
    checks = [guarded("20-case verification holdout", [ROOT / "tools/research_holdout.py"], base / "holdout.log")]
    for title in TITLES:
        directory = JOBS / manifest[title]
        request = json.loads((directory / "request.json").read_text())
        if request != settings({"topic": title}):
            raise ValueError(f"Archived request differs from default title-only input: {directory.name}")
        checks.append(guarded(title, [INTELLIGENCE, directory, "--research-offline"],
                              base / f"{directory.name}.log"))
    for index, title in enumerate(UNFAMILIAR, 1):
        directory = base / f"unfamiliar-{index}"
        directory.mkdir(exist_ok=True)
        write(directory / "request.json", settings({"topic": title}))
        checks.append(guarded(title, [INTELLIGENCE, directory, "--research-plan-only"], directory / "run.log"))
    return not all(checks)


if __name__ == "__main__":
    with (ROOT / "factory/generation.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit("A factory job is already active")
        sys.exit(main())
