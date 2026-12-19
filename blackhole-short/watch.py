"""Run one local production stage with macOS memory and storage limits."""
import os
import ctypes
import errno
import re
import resource
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

GIB = 1024**3
ROOT = Path(__file__).resolve().parent


class ProcessUsage(ctypes.Structure):
    # Darwin's rusage_info_v0. The kernel writes the complete structure.
    _fields_ = [("uuid", ctypes.c_uint8 * 16)] + [
        (name, ctypes.c_uint64) for name in (
            "user_time", "system_time", "idle_wakeups", "interrupt_wakeups",
            "pageins", "wired_size", "resident_size", "phys_footprint",
            "start_time", "exit_time",
        )
    ]


LIBPROC = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True)
LIBPROC.proc_listpids.argtypes = (ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_int)
LIBPROC.proc_pid_rusage.argtypes = (ctypes.c_int, ctypes.c_int, ctypes.c_void_p)


def process_group_rss(pgid):
    # PROC_PGRP_ONLY scopes native inspection to the watchdog's own child group.
    size = LIBPROC.proc_listpids(2, pgid, None, 0)
    if size < 0:
        raise OSError(ctypes.get_errno(), "proc_listpids failed")
    pids = (ctypes.c_int * (size // ctypes.sizeof(ctypes.c_int) + 64))()
    count = LIBPROC.proc_listpids(2, pgid, pids, ctypes.sizeof(pids))
    while count == ctypes.sizeof(pids):
        pids = (ctypes.c_int * (len(pids) * 2))()
        count = LIBPROC.proc_listpids(2, pgid, pids, ctypes.sizeof(pids))
    if count < 0:
        raise OSError(ctypes.get_errno(), "proc_listpids failed")
    total = 0
    for pid in pids[:count // ctypes.sizeof(ctypes.c_int)]:
        if not pid:
            continue
        usage = ProcessUsage()
        if LIBPROC.proc_pid_rusage(pid, 0, ctypes.byref(usage)) == 0:
            total += usage.resident_size
        elif ctypes.get_errno() != errno.ESRCH:
            raise OSError(ctypes.get_errno(), "proc_pid_rusage failed")
    return total


def sample_memory():
    output = subprocess.check_output(
        ["/usr/sbin/sysctl", "-n", "kern.memorystatus_vm_pressure_level", "vm.swapusage"],
        text=True,
    ).splitlines()
    return int(output[0]), float(re.search(r"used\s*=\s*([\d.]+)M", output[1])[1])


def main():
    starting_pressure, baseline = sample_memory()
    if starting_pressure != 1:
        raise SystemExit("Memory pressure is already above green")
    started = time.monotonic()
    peak_swap = baseline
    min_free = shutil.disk_usage(ROOT).free / GIB
    if min_free < 10:
        raise SystemExit("Less than 10 GiB free storage")
    peak_tree = 0
    print(f"Starting green • swap {baseline:.2f} MiB • free {min_free:.2f} GiB", flush=True)
    child = subprocess.Popen(sys.argv[1:], start_new_session=True)
    try:
        while child.poll() is None:
            pressure, used = sample_memory()
            peak_swap = max(peak_swap, used)
            min_free = min(min_free, shutil.disk_usage(ROOT).free / GIB)
            if pressure != 1 or used - baseline >= 512 or min_free < 10:
                raise RuntimeError(f"pressure={pressure}, swap={used:.2f} MiB, free={min_free:.2f} GiB")
            peak_tree = max(peak_tree, process_group_rss(child.pid))
            time.sleep(.25)
    except BaseException:
        if child.poll() is None:
            os.killpg(child.pid, signal.SIGKILL)
            child.wait()
        raise
    finally:
        usage = resource.getrusage(resource.RUSAGE_CHILDREN)
        print(f"Elapsed {time.monotonic()-started:.2f}s • peak sampled group RSS {peak_tree/GIB:.2f} GiB"
              f" • peak child RSS {usage.ru_maxrss/GIB:.2f} GiB"
              f" • peak swap +{peak_swap-baseline:.2f} MiB • min free {min_free:.2f} GiB", flush=True)
    return child.returncode


if __name__ == "__main__":
    raise SystemExit(main())
