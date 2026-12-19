from pathlib import Path
import sys
import json
from dataclasses import asdict
from math import pi

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
from physics import Settings, World
from factory.physics_studio.acoustic_state import observe

TARGETS = np.array([0.45, 0.95, 3.20])
FPS = 60
HZ = 960
R = 100.
H = .28

# Calculate initial position, velocity and gravity
# from the requested crossing times.
A = np.array([
    [1, t, .5*t*(t+1/HZ)]
    for t in TARGETS
])

y, vy, gravity = np.linalg.solve(
    A, [-R-H, -R+H, R+H]
)

spin = pi / (TARGETS[2] - TARGETS[0])
phase = -pi/2 - spin*TARGETS[0]

config = Settings(
    rings=1,
    inner=R,
    chamber=0,
    pellet=7.4,
    stroke=1.65,
    spring=0,
    field_stiffness=0,
    gravity=float(gravity),
    drag=0,
    air_drag=0,
    feed_limit=0,
    feed_response=0,
    orientation=float(phase),
    spin=float(spin),
    gap=1.0,
    gap_distribution="aligned",
    edge_jitter=0,
    width_jitter=0,
    ripple=0,
    band_jitter=0,
    band_spin_delta=0,
    step_hz=HZ,
    balls=((0., float(y), 0., float(vy)),)
)

class AuditedWorld(World):
    def __init__(self, config):
        super().__init__(config)
        self.audit_geometry = True

print("=== TARGET-DRIVEN PHYSICS ===")
print("Initial position:", y)
print("Initial velocity:", vy)
print("Gravity:", gravity)
print("Ring rotation:", spin)

rows, events, world = observe(
    config, 3.6, AuditedWorld
)

actual = np.array([e.time for e in events])
states = [e.outside for e in events]

print("\n=== TIMING VALIDATION ===")

for i, event in enumerate(events):
    print(
        f"{event.time:.6f}s | "
        f"{'SPACIOUS' if event.outside else 'MUFFLED'}"
    )

valid = False

if len(actual) == len(TARGETS):
    errors = abs(actual - TARGETS)
    for target, observed, error in zip(
        TARGETS, actual, errors
    ):
        print(
            f"Target {target:.3f}s | "
            f"Actual {observed:.6f}s | "
            f"Error {error*1000:.2f}ms"
        )

    valid = (
        states == [True, False, True]
        and max(errors) <= 1/FPS
        and world.remaining == 0
        and world.maximum_step_overlap <= .01
    )

print("Maximum overlap:", world.maximum_step_overlap)
print("Rings remaining:", world.remaining)
print("RESULT:", "PASS" if valid else "FAIL")

if valid:
    output = Path(__file__).with_name(
        "directed_solution.json"
    )
    output.write_text(json.dumps({
        "physics": asdict(config),
        "targets": TARGETS.tolist(),
        "actual": actual.tolist()
    }, indent=2))
    print("Saved:", output)

