"""Reuse a tick-audited simulation for excerpts, preview and final."""
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from physics import Event, World
from search import simulate

METRICS = ("max_speed", "max_step_displacement", "collision_iterations", "maximum_step_overlap",
           "maximum_trapped_radius", "maximum_trapped_x", "maximum_trapped_y", "maximum_trapped_speed")


def simulation(settings, fps, limit, tail, directory=None):
    if directory is None:
        return simulate(settings, fps, limit, tail, audit=True)
    directory.mkdir(parents=True, exist_ok=True)
    recipe = json.dumps([asdict(settings), fps, limit, tail], sort_keys=True).encode()
    implementation = b"".join(Path(__file__).with_name(name).read_bytes()
                              for name in ("cache.py", "physics.py", "search.py"))
    key = hashlib.sha256(recipe+implementation).hexdigest()
    entry = directory/f"{key}.json"
    try:
        data = json.loads(entry.read_bytes())
    except (FileNotFoundError, json.JSONDecodeError):
        world, frames = simulate(settings, fps, limit, tail, audit=True)
        data = dict(events=[asdict(event) for event in world.events], frames=frames,
                    metrics={key: getattr(world, key) for key in METRICS})
        with NamedTemporaryFile(dir=directory, delete=False) as file:
            file.write(json.dumps(data, separators=(",", ":")).encode())
            temporary = Path(file.name)
        temporary.replace(entry)
        return world, frames
    world = World(settings)
    world.audit_geometry = True
    world.events = [Event(**event) for event in data["events"]]
    for name in METRICS:
        setattr(world, name, data["metrics"][name])
    return world, data["frames"]
