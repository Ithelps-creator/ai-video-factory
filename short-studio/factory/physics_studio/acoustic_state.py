"""A listening-state observer for the unchanged V14 physics solver."""
from dataclasses import dataclass
from math import hypot

import numpy as np

from .audio import SR


@dataclass(frozen=True)
class Crossing:
    tick: int
    time: float
    outside: bool
    ring: int | None
    reason: str


def observe(config, duration, world_class, hysteresis=.28):
    """Replay every tick. The innermost surviving arc is the active enclosure."""
    world = world_class(config)
    hz = config.step_hz
    count = round(duration*hz)
    rows = np.empty((count+1, 8), dtype=np.float64)
    changes = []
    outside = False
    previous_ring = world.front
    for tick in range(count+1):
        if tick:
            world.step()
        ball = world.balls[0]
        radial = hypot(ball.x, ball.y)
        ring = world.front if world.remaining else None
        radius = world.radius(ring) if ring is not None else np.nan
        gap = ring is not None and world.in_gap(ring, ball.x, ball.y, tick/hz)
        crossed = ring is not None and (0, ring) in world.crossings
        before = outside
        if ring is None:
            outside, reason = True, "no enclosing ring"
        elif radial < radius-hysteresis:
            outside = False
            reason = "inward crossing" if ring == previous_ring else "next ring encloses ball"
        elif radial > radius+hysteresis and crossed:
            outside, reason = True, "outward gap crossing"
        elif ring != previous_ring and not crossed:
            # The new shell has its own crossing proof. Never announce a reveal
            # merely because the previous ring was removed.
            outside, reason = False, "next ring encloses ball"
        if outside != before:
            changes.append(Crossing(tick, tick/hz, outside, ring, reason))
        rows[tick] = ball.x, ball.y, radial, -1 if ring is None else ring, radius, outside, gap, crossed
        previous_ring = ring
    return rows, changes, world


def blend_for(changes, duration, attack=.055, release=.105, curve="cosine", persistence=0., settings_for=None):
    """Continuous sample gains. Short outward excursions get a shorter attack."""
    size = round(duration*SR)
    result = np.zeros(size, dtype=np.float32)
    level = 0.
    for i, event in enumerate(changes):
        start = min(size, round(event.time*SR))
        stop = min(size, round(changes[i+1].time*SR)) if i+1 < len(changes) else size
        count = stop-start
        if count <= 0:
            continue
        opening,closing,shape,tail = (settings_for(event) if settings_for else (attack,release,curve,persistence))
        if event.outside:
            ramp = min(opening, max(.014, .65*count/SR))
        else:
            ramp = closing+tail
        time = np.arange(count, dtype=np.float32)/max(1, round(ramp*SR))
        unit = np.minimum(time, 1.)
        if shape == "linear":
            progress = unit
        elif shape == "smoothstep":
            progress = unit*unit*(3.-2.*unit)
        else:
            progress = .5-.5*np.cos(np.pi*unit)
        result[start:stop] = level+(float(event.outside)-level)*progress
        level = float(result[stop-1])
    return result
