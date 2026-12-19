from pathlib import Path
import sys
import json
from dataclasses import asdict, replace
from math import pi, sqrt

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
from physics import Settings, World
from factory.physics_studio.acoustic_state import observe

base = json.loads(
    Path("directed_solution.json").read_text()
)

original = Settings(**base["physics"])

N = 10
HZ = original.step_hz
FPS = 60
H = .28
PITCH = 1.8316498043835807
CLEARANCE = original.pellet + original.stroke/2

_, y, _, vy = original.balls[0]
g = original.gravity
b = vy + g/(2*HZ)

def arrival(radius):
    return (-b + sqrt(b*b + 2*g*(radius-y)))/g

overrides = [
    (0, original.orientation, original.spin, original.gap)
]

expected = [
    (.45, True),
    (.95, False),
    (3.20, True)
]

pass_targets = []

for i in range(N):
    radius = original.inner + i*PITCH
    removal = arrival(radius + CLEARANCE)
    pass_targets.append(removal)

    if i > 0:
        crossing = arrival(radius + H)
        spin = pi / (crossing - .45)
        phase = -pi/2 - spin*.45
        overrides.append((i, phase, spin, 1.0))

expected.sort()

config = replace(
    original,
    rings=N,
    pitch=PITCH,
    ring_overrides=tuple(overrides)
)

class AuditedWorld(World):
    def __init__(self, config):
        super().__init__(config)
        self.audit_geometry = True

duration = pass_targets[-1] + .5

print("=== DENSE-RING DIRECTED PHYSICS V2 ===")
print("Rings:", N)
print("Duration:", round(duration, 3))
print("Physics frequency:", HZ)

rows, changes, world = observe(
    config, duration, AuditedWorld
)

passes = [
    e for e in world.events if e.kind == "pass"
]

valid = (
    len(changes) == len(expected)
    and len(passes) == N
    and world.remaining == 0
    and world.maximum_step_overlap <= .01
)

print("\n=== ACOUSTIC TRANSITIONS ===")

errors = []

for i, (target, state) in enumerate(expected):
    if i >= len(changes):
        print("MISSING:", target)
        valid = False
        continue

    event = changes[i]
    error = abs(event.time-target)
    errors.append(error)

    ok = error <= 1/FPS and event.outside == state
    valid = valid and ok

    print(
        f"Target {target:.6f}s | "
        f"Actual {event.time:.6f}s | "
        f"{'SPACIOUS' if event.outside else 'MUFFLED'} | "
        f"{error*1000:.2f}ms | "
        f"{'PASS' if ok else 'FAIL'}"
    )

print("\n=== PHYSICAL RING REMOVALS ===")

for i, event in enumerate(passes):
    if i >= N:
        valid = False
        break

    error = abs(event.time-pass_targets[i])
    errors.append(error)

    ok = error <= 1/FPS and event.ring == i
    valid = valid and ok

    print(
        f"Ring {event.ring+1:02d} | "
        f"Target {pass_targets[i]:.6f}s | "
        f"Actual {event.time:.6f}s | "
        f"{error*1000:.2f}ms | "
        f"{'PASS' if ok else 'FAIL'}"
    )

print("\n=== COLLISION AUDIT ===")
for event in world.events:
    if event.kind != "pass":
        print(event)

print("\n=== FINAL AUDIT ===")
print("Expected transitions:", len(expected))
print("Actual transitions:", len(changes))
print("Rings removed:", len(passes))
print("Rings remaining:", world.remaining)
print("Maximum overlap:", world.maximum_step_overlap)
print("Maximum timing error (ms):", max(errors, default=0)*1000)
print("RESULT:", "PASS" if valid else "FAIL")

if valid:
    output = Path("directed_solution_dense_v2.json")
    output.write_text(json.dumps({
        "physics": asdict(config),
        "duration": duration,
        "targets": expected,
        "pass_targets": pass_targets,
        "actual": [asdict(e) for e in changes],
        "maximum_overlap": world.maximum_step_overlap
    }, indent=2))
    print("Saved:", output)
else:
    sys.exit(1)
