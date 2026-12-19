"""Guarded, bounded probe of valid V14 motion and longest spacious runs."""
import argparse
from pathlib import Path
from time import monotonic

from .engines import REGISTRY
from .music_sync import search
from .sections import transitions
from .storage import defaults, write


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--budget", type=int, choices=range(4,33), default=24)
    args = parser.parse_args()
    begin = monotonic()
    project = defaults()
    project.update(start=35, end=121, allow_offset_search=False, sections=[
        dict(end=end, effect=effect, reverb=None)
        for end, effect in [(8,"muffled"),(15,"spacious"),(25,"muffled"),
                            (35,"spacious"),(48,"muffled"),(86,"spacious")]
    ])
    engine = REGISTRY[project["engine"]]
    candidates = search(project, engine, transitions(project), 154, args.budget,
                        args.output.parent/"world-cache", lambda *_: None, lambda: None)
    write(args.output, dict(seconds=monotonic()-begin, budget=args.budget, candidates=candidates))


if __name__ == "__main__":
    main()
