"""Run the normal target optimizer on a local project snapshot."""
import argparse
from pathlib import Path

from .sections import transitions
from .storage import prepare, read, write
from .target_sync import search


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--budget", type=int, choices=range(4,257), default=32)
    parser.add_argument("--unlock", action="store_true", help="Compare a seed-unlocked copy.")
    args = parser.parse_args()
    project,engine,*_ = prepare(read(args.fixture))
    if not project["sections"]:
        parser.error("The project must contain acoustic sections.")
    project["allow_offset_search"] = False
    if args.unlock:
        project["seed_locked"] = False
    targets = sorted(transitions(project)+project["markers"],key=lambda marker:marker["time"])
    candidates,diagnostics = search(project,engine,targets,project["end"],args.budget,
                                    args.output.parent/"world",lambda *_:None,lambda:None)
    write(args.output,dict(candidates=candidates,diagnostics=diagnostics))
    print(diagnostics)


if __name__ == "__main__":
    main()
