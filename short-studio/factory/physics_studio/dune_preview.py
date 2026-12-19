"""Submit a fresh guarded preview using the exact watched Dune project snapshot."""

from time import sleep
from .storage import folder, read
from .api import submit, TERMINAL

SNAPSHOT = __import__("os").environ.get("AVF_SNAPSHOT", "")


def request():
    body = read(folder("jobs", SNAPSHOT) / "request.json")
    return {
        "kind": "directed-preview",
        "project": body["project"],
        "final_clearance": body.get("final_clearance", False),
    }


if __name__ == "__main__":
    state = submit(request())
    directory = folder("jobs", state["id"])
    previous = None
    while state["status"] not in TERMINAL:
        stage = (state["stage"], state.get("frames_done"))
        if previous != stage:
            print(stage[0], stage[1] or "", flush=True)
            previous = stage
        sleep(1)
        state = read(directory / "state.json")
    if state["status"] != "completed":
        raise SystemExit(state.get("error") or state["status"])
    m = state["simulation"]
    if not m["exact"]:
        print(
            f'Motion review only. {m["within_frame"]}/{len(m["requested"])} within frame, {m["agreement"]:.2%} agreement.'
        )
    print(directory / state["output"])
