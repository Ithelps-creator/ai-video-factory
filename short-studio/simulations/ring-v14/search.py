"""Screen deterministic trajectories before any video encoding."""
from dataclasses import replace
from math import cos, hypot, sin

import numpy as np

from physics import World

REFERENCE_COUNTS = ((3, 1997), (3.5, 1967), (14, 1643), (28, 1251),
                    (42, 837), (56, 130))


def count_error(frames, fps, rings):
    return float(np.mean([abs(frames[min(len(frames)-1, round(t*fps))][1]/rings-count/2000)
                          for t, count in REFERENCE_COUNTS]))


def simulate(settings, fps, limit, tail=2.6, audit=False):
    if settings.step_hz % fps or limit <= 0 or tail <= 0:
        raise ValueError("Use positive durations and a step_hz divisible by fps.")
    world = World(settings)
    world.audit_geometry = audit
    frames = []
    if audit and any(world.penetration(ball, 0.) > .01 for ball in world.balls):
        raise ValueError("Starting ball overlaps a ring.")
    ticks = settings.step_hz//fps
    finished = None
    for frame in range(round(limit*fps)):
        frames.append((world.feed, world.remaining, len(world.events),
                       tuple((b.x, b.y) for b in world.balls)))
        if finished is not None and frame >= finished+round(fps*tail)-1:
            break
        for _ in range(ticks):
            world.step()
        if world.remaining == 0 and finished is None:
            finished = frame+1
    return world, frames


def maximum_overlap(world, frames, fps):
    """Independently sample the ball against live arcs on the output frame clock."""
    alive = [True]*world.c.rings
    clearance = world.c.pellet+world.c.stroke/2
    maximum = 0.
    previous = 0
    for index, (feed, remaining, end, balls) in enumerate(frames):
        for event in world.events[previous:end]:
            if event.kind == "pass":
                alive[event.ring] = False
        previous = end
        if not remaining:
            break
        base = world.c.inner-feed
        time = index/fps
        for x, y in balls:
            radius = hypot(x, y)
            first = max(0, int((radius-clearance-base)//world.c.pitch))
            last = min(len(alive)-1, int((radius+clearance-base)//world.c.pitch))
            for ring in range(first, last+1):
                if not alive[ring]:
                    continue
                lane = base+ring*world.c.pitch
                separation = abs(radius-lane)
                if world.in_gap(ring, x, y, time):
                    phase = world.phase[ring]+world.spin[ring]*time
                    separation = min(hypot(x-lane*cos(phase+side*world.half[ring]),
                                           y-lane*sin(phase+side*world.half[ring])) for side in (-1, 1))
                maximum = max(maximum, clearance-separation)
    return maximum


def assess(world, frames, fps=60):
    events = world.events[:frames[-1][2]]
    passes = [event for event in events if event.kind == "pass"]
    if frames[-1][1] or len({e.ring for e in passes}) != world.c.rings:
        raise ValueError("Incomplete or duplicate ring escapes.")
    clearance = world.c.pellet+world.c.stroke/2
    if any(e.radial_speed <= 0 or abs(hypot(e.x, e.y)-e.radius-clearance) > 1e-5 for e in passes):
        raise ValueError("Escape lacks outward full-ball clearance.")
    if world.max_step_displacement > world.max_speed/world.c.step_hz+1e-8:
        raise ValueError("Discontinuity in ball position.")
    radius = max(world.maximum_trapped_radius,
                 max(hypot(x, y) for _, count, _, balls in frames if count for x, y in balls))
    overlap = maximum_overlap(world, frames, fps)
    if overlap > .01:
        raise ValueError(f"Ball penetrates live ring by {overlap:.3f} px in sampled frames.")
    first, final = passes[0].time, passes[-1].time
    longest_wait = float(np.diff([0., *(e.time for e in passes)]).max())
    positions = [p for _, count, _, balls in frames if count for p in balls]
    max_x = max(world.maximum_trapped_x, max(abs(x) for x, y in positions))
    max_y = max(world.maximum_trapped_y, max(abs(y) for x, y in positions))
    if max_x > 520 or max_y > 800 or longest_wait > 12 or final < .5 or world.maximum_trapped_speed > 3000:
        raise ValueError(f"Off-center, stalled or excessive motion: r={radius:.1f}, "
                         f"wait={longest_wait:.2f}, speed={world.maximum_trapped_speed:.0f}.")
    return {"first_escape": first, "final_escape": final, "longest_wait": longest_wait,
            "final_ring_radius": passes[-1].radius,
            "maximum_trapped_radius": radius, "max_speed": world.max_speed,
            "maximum_trapped_x": max_x, "maximum_trapped_y": max_y,
            "maximum_trapped_speed": world.maximum_trapped_speed,
            "max_tick_displacement": world.max_step_displacement,
            "maximum_sampled_overlap": overlap, "maximum_step_overlap": world.maximum_step_overlap if world.audit_geometry else None, "impacts": sum(event.kind != "pass" for event in events),
            "reference_count_mae": count_error(frames, fps, world.c.rings),
            "count_at_quarters": [sum(e.time > final*q for e in passes) for q in (.25, .5, .75)]}


def select(settings, fps, limit, tail, attempts, take=1, target=58.167):
    results = []
    for seed in range(settings.seed, settings.seed+attempts):
        candidate = replace(settings, seed=seed)
        try:
            world, frames = simulate(candidate, fps, limit, tail)
            metrics = assess(world, frames, fps)
            if (len(frames)/fps-metrics["final_escape"]) < tail-2/fps:
                raise ValueError("Duration leaves too little music after escape.")
        except (RuntimeError, ValueError) as error:
            print(f"Seed {seed}: {error}", flush=True)
            continue
        print(f"Seed {seed}: first {metrics['first_escape']:.3f}, final {metrics['final_escape']:.3f}, "
              f"max radius {metrics['maximum_trapped_radius']:.1f}", flush=True)
        score = (abs(metrics["final_escape"]-target)
                 + 1.4*abs(metrics["first_escape"]-2.967)
                 + 60*metrics["reference_count_mae"]
                 + .022*abs(metrics["final_ring_radius"]-settings.inner)
                 + .65*metrics["longest_wait"] + .025*metrics["maximum_trapped_radius"])
        results.append((score, candidate, metrics))
    results.sort(key=lambda item: (item[0], item[1].seed))
    selected = []
    for _, candidate, metrics in results:
        if any(abs(metrics["final_escape"]-other["final_escape"]) < 1.25
               and np.linalg.norm(np.array(metrics["count_at_quarters"])-other["count_at_quarters"])
               < max(2, settings.rings*.045)
               for _, other in selected):
            continue
        try:
            world, frames = simulate(candidate, fps, limit, tail, audit=True)
            metrics = assess(world, frames, fps)
        except (RuntimeError, ValueError) as error:
            print(f"Seed {candidate.seed} failed tick audit: {error}", flush=True)
            continue
        selected.append((candidate, metrics))
        if len(selected) == take:
            return selected
    raise ValueError(f"Found {len(selected)} distinct accepted seeds, need {take}. Increase --search.")
