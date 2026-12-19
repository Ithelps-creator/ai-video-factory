"""Run each narration stage under the shared watchdog with a joint swap budget."""
import os
import shutil
import signal
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "blackhole-short"))
import watch

GUARD_EXIT = 75


class GuardFailure(RuntimeError):
    pass


def check_resources(swap, baseline):
    if swap - baseline >= 512:
        raise GuardFailure(f"Narration swap increased {swap - baseline:.2f} MiB")
    if shutil.disk_usage(watch.ROOT).free < 10 * watch.GIB:
        raise GuardFailure("Less than 10 GiB free storage")


class StageRunner:
    def __init__(self, folder):
        self.folder = folder
        self.baseline = None

    def recover(self):
        deadline = time.monotonic() + 30
        green = 0
        while time.monotonic() < deadline:
            pressure, swap = watch.sample_memory()
            if self.baseline is None:
                self.baseline = swap
            check_resources(swap, self.baseline)
            green = green + 1 if pressure == 1 else 0
            if green == 3:
                return pressure, swap
            time.sleep(.75)
        raise GuardFailure(f"Memory did not recover to stable green (pressure={pressure}, swap={swap:.2f} MiB)")

    def run(self, stage, args, timeout):
        log_path = self.folder / f"{stage}.log"
        stdout = self.folder / f".{stage}.{os.getpid()}.stdout"
        print(f"Narration stage: {stage}", flush=True)
        with log_path.open("a") as log:
            print(f"\n{time.strftime('%Y-%m-%d %H:%M:%S %z')} {stage}", file=log, flush=True)
            try:
                pressure, swap = self.recover()
            except (OSError, subprocess.SubprocessError, ValueError, GuardFailure) as error:
                print(f"Failed before launch: {error}", file=log, flush=True)
                raise GuardFailure(f"{stage} preflight failed: {error}; see {log_path}") from error
            print(f"Recovered: pressure={pressure}, swap={swap:.2f} MiB, job baseline={self.baseline:.2f} MiB",
                  file=log, flush=True)
            command = [sys.executable, "-u", __file__, str(self.baseline), str(timeout),
                       "/bin/sh", "-c", 'output=$1; shift; exec "$@" > "$output"',
                       stage, str(stdout), *map(str, args)]
            try:
                result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
                if result.returncode == 130:
                    raise KeyboardInterrupt
                if result.returncode == GUARD_EXIT or result.returncode < 0:
                    raise GuardFailure(f"{stage} watchdog stopped execution; see {log_path}")
                if result.returncode:
                    raise ValueError(f"{stage} exited {result.returncode}; see {log_path}")
                return stdout.read_text()
            finally:
                stdout.unlink(missing_ok=True)


def main():
    baseline, timeout = map(float, sys.argv[1:3])
    deadline = time.monotonic() + timeout
    original_sample = watch.sample_memory

    def sample():
        if time.monotonic() > deadline:
            raise GuardFailure("Narration stage timed out")
        pressure, swap = original_sample()
        check_resources(swap, baseline)
        return pressure, swap

    def terminate(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, terminate)
    watch.sample_memory = sample
    sys.argv = [str(watch.__file__), *sys.argv[3:]]
    try:
        status = watch.main()
        if status < 0:
            raise GuardFailure(f"Child terminated by signal {-status}")
        return status
    except KeyboardInterrupt:
        return 130
    except (Exception, SystemExit) as error:
        print(f"Watchdog failure: {error}", file=sys.stderr, flush=True)
        return GUARD_EXIT


if __name__ == "__main__":
    sys.exit(main())
