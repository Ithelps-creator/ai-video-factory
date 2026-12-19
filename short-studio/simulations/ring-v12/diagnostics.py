"""Replay a preset and separate continuous forces, ring motor work and impacts."""
from collections import Counter, defaultdict
from dataclasses import replace
import csv
import json
from math import hypot
from pathlib import Path
import argparse

from physics import Settings, World


def audit(config, seconds, path):
    world = World(config)
    world.record_motion = True
    radius = 0
    initial_speed = max(hypot(b.vx, b.vy) for b in world.balls)
    for _ in range(round(seconds*config.step_hz)):
        world.step()
        radius = max(radius, *(hypot(b.x, b.y) for b in world.balls))
        if not world.remaining:
            break
    stats = defaultdict(lambda: {"events": 0, "positive_kinetic_work": 0., "negative_kinetic_work": 0.,
                                 "motor_work": 0., "max_speed_change": 0., "max_impulse": 0.})
    with path.open("w") as out:
        writer = csv.writer(out)
        writer.writerow(("seconds", "kind", "x", "y", "vx_before", "vy_before", "vx_after",
                         "vy_after", "nx_or_stiffness", "ny_or_damping", "surface_vx", "surface_vy"))
        writer.writerows(world.motion)
    inward = 0
    for _, kind, x, y, vx, vy, ax, ay, nx, ny, ux, uy in world.motion:
        row = stats[kind]
        delta = (ax*ax+ay*ay-vx*vx-vy*vy)/2
        row["events"] += 1
        row["positive_kinetic_work" if delta >= 0 else "negative_kinetic_work"] += delta
        row["motor_work"] += (ax-vx)*ux+(ay-vy)*uy
        row["max_speed_change"] = max(row["max_speed_change"], abs(hypot(ax, ay)-hypot(vx, vy)))
        row["max_impulse"] = max(row["max_impulse"], hypot(ax-vx, ay-vy))
        inward += kind == "pass" and x*vx+y*vy <= 0
    passes = [event for event in world.events if event.kind == "pass"]
    return dict(initial_speed=initial_speed, seed=config.seed, max_speed=world.max_speed, max_radius=radius,
                max_step=world.max_step_displacement, remaining=world.remaining, elapsed=world.tick/config.step_hz,
                first_pass=passes[0].time if passes else None, inward_passes=inward, clutch_ticks=world.clutch_ticks,
                events=dict(Counter(e.kind for e in world.events)), ledger=dict(stats))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--seconds", type=float, default=70)
    parser.add_argument("--v6", action="store_true")
    args = parser.parse_args()
    config = Settings(**json.loads(args.config.read_text()))
    if args.v6:
        config = replace(config, field_stiffness=0, clutch=False, outward_only=False, edge_jitter=.075)
        # Match the legacy width jitter separately from endpoint position jitter.
        config = replace(config, width_jitter=.08)
    print(json.dumps(audit(config, args.seconds, args.csv), indent=2))
