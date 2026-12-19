"""Bounded offline phase shooting. Only native V14 advances or resolves contacts."""

from copy import copy
from dataclasses import asdict
from math import cos, sin, hypot, ceil
from pathlib import Path
import numpy as np
from .engines import World, BASE, VERSION as ENGINE
from .sections import transitions
from .acoustic_state import observe
from .motion_quality import measure, failures
from .storage import digest, read, write, physical
from search import assess

VERSION = "native-cap-1"


def compile_timeline(p):
    if p.get("end") is None:
        raise ValueError("Select the music segment end and create sections first.")
    duration = p["end"] - p["start"]
    parts = p["sections"]
    if not parts or not 0 < duration <= 100 or abs(parts[-1]["end"] - duration) > 1e-6:
        raise ValueError(
            "Cover the selected segment with sections (up to 100 seconds)."
        )
    times = [m["time"] - p["start"] for m in transitions(p)]
    if not times or times[0] < 0.05:
        raise ValueError(
            "Begin with at least 50 ms muffled and add a spacious section."
        )
    for a, b in zip(times, times[1:] + [duration]):
        if b - a < 0.05:
            raise ValueError(
                f"Interval {a:.4f}–{b:.4f}s is too short for this planner."
            )
    return duration, times


def check_config(c):
    changed = [
        k
        for k, v in physical(c).items()
        if k != "seed" and digest(v) != digest(BASE[k])
    ]
    if changed:
        raise ValueError(
            "Restore approved V14 physics for directed mode: " + ", ".join(changed)
        )


def frame(w):
    b = w.balls[0]
    return (w.feed, w.remaining, len(w.events), ((b.x, b.y),))


class Audit(World):
    """Read-only instrumentation around the original forward step."""

    def __init__(self, c, plan, cancel):
        super().__init__(c)
        self.audit_geometry = True
        self.cancel = cancel
        self.passages = []
        self.frames = []
        self.history = []
        for j, offset in plan["offsets"]:
            if not 0 <= j < c.rings or abs(offset) > c.edge_jitter:
                raise ValueError("Invalid initial phase")
            self.phase[j] += offset
        self.sample()

    def sample(self):
        b = self.balls[0]
        self.frames.append(frame(self))
        self.history.append(
            [
                self.tick,
                self.front,
                self.remaining,
                self.feed,
                self.radius(self.front) if self.remaining else None,
                b.x,
                b.y,
                b.vx,
                b.vy,
            ]
        )

    def step(self):
        if self.tick % self.c.step_hz == 0:
            self.cancel()
        old = self.front
        super().step()
        if self.front < old or self.front + self.remaining != self.c.rings:
            raise ValueError("Skipped or restored ring")
        if self.tick % (self.c.step_hz // 60) == 0:
            self.sample()

    def record_passage(self, t, i, j, kind):
        b = self.balls[i]
        r = self.radius(j)
        angle = self.phase[j] + self.spin[j] * t
        nearest = min(
            hypot(
                b.x - r * cos(angle + sign * self.half[j]),
                b.y - r * sin(angle + sign * self.half[j]),
            )
            for sign in (-1, 1)
        )
        if (
            not self.in_gap(j, b.x, b.y, t)
            or abs(hypot(b.x, b.y) - r) > 0.01
            or nearest < self.c.pellet + self.c.stroke / 2 - 0.01
        ):
            raise ValueError(f"Unproven {kind} on ring {j} at {t:.5f}s")
        self.passages.append(
            dict(time=t, ring=j, outside=kind == "cross", endpoint_distance=nearest)
        )


def quality(w, frames, p, duration):
    physical_report = assess(w, frames)
    motion = measure(w.c, frames, w.events, w.phase, w.spin, p["camera"])
    rejected = failures(motion, duration)
    if rejected:
        raise ValueError("Rejected motion: " + ", ".join(rejected))
    return physical_report, motion


def synchronize(p, times, duration, events, last, plan):
    fps = p["fps"]
    actual = [e.time for e in events]
    clock = sorted({0.0, duration, *times, *actual})
    wrong = 0.0
    for a, b in zip(clock, clock[1:]):
        if (sum(t <= a for t in times) % 2) != sum(t <= a for t in actual) % 2:
            wrong += b - a
    agreement = 1 - wrong / duration
    matches = []
    used = set()
    for i, t in enumerate(times):
        candidates = [
            j
            for j, e in enumerate(events)
            if e.outside == (i % 2 == 0) and j not in used
        ]
        j = min(candidates, key=lambda k: abs(actual[k] - t), default=None)
        at = actual[j] if j is not None else None
        visible = ceil(at * fps - 1e-9) / fps if at is not None else None
        hit = at is not None and max(abs(at - t), abs(visible - t)) <= 1 / 60 + 1e-9
        if hit:
            used.add(j)
        matches.append(
            dict(
                requested=t,
                outside=i % 2 == 0,
                nearest=at,
                frame=visible,
                error_ms=None if at is None else abs(t - at) * 1000,
                matched=hit,
            )
        )
    target = plan.get("target")
    final_ok = (
        target is None
        or max(abs(last - target), abs(ceil(last * fps) / fps - target))
        <= 1 / 60 + 1e-9
    )
    exact = len(used) == len(times) == len(events) and agreement >= 0.99 and final_ok
    spans = [
        (a.time, b.time)
        for a, b in zip(events, events[1:])
        if a.outside and not b.outside
    ]
    temporary = [
        dict(
            start=a,
            end=b,
            longest_continuous=max(
                [max(0, min(y, b) - max(x, a)) for x, y in spans] or [0]
            ),
            total=sum(max(0, min(y, b) - max(x, a)) for x, y in spans),
        )
        for a, b in zip(times[::2], times[1::2])
    ]
    return dict(
        exact=exact,
        temporary=temporary,
        longest_returning=max([b - a for a, b in spans] or [0]),
        agreement=agreement,
        requested=times,
        actual=actual,
        matches=matches,
        errors_ms=[m["error_ms"] for m in matches],
        within_frame=len(used),
        missing=len(times) - len(used),
        unexpected=[t for j, t in enumerate(actual) if j not in used],
        requested_lengths=np.diff([0, *times, duration]).tolist(),
        actual_lengths=np.diff([0, *actual, duration]).tolist(),
        final_target=target,
        final_escape=last,
        frames=[ceil(t * fps - 1e-9) for t in actual],
    )


def replay(p, config, plan, cancel=lambda: None):
    check_config(config)
    if plan.get("version") != VERSION or len(plan["offsets"]) > 1:
        raise ValueError("Retired directed trajectory")
    duration, times = compile_timeline(p)
    _, events, w = observe(config, duration, lambda c: Audit(c, plan, cancel))
    frames = w.frames[: round(duration * p["fps"]) * (60 // p["fps"])]
    proof, motion = quality(w, frames, p, duration)
    live = {}
    timeline = iter(w.passages)
    passage = next(timeline, None)
    passes = [e for e in w.events if e.kind == "pass"]
    for index, e in enumerate(passes):
        while passage and passage["time"] <= e.time:
            live[passage["ring"]] = passage["outside"]
            passage = next(timeline, None)
        if e.ring != index or not live.pop(index, False):
            raise ValueError("Release without proof")
    report = synchronize(p, times, duration, events, proof["final_escape"], plan)
    report.update(
        physics=proof,
        visual=motion,
        penetration=w.maximum_step_overlap,
        removals=len(passes),
        collisions=proof["impacts"],
        remaining=w.remaining,
        trajectory_sha256=digest(
            [frames, w.history, [asdict(e) for e in w.events], w.passages]
        ),
    )
    if any(i >= len(frames) // (60 // p["fps"]) for i in report["frames"]):
        raise ValueError("Acoustic transition after last video sample")
    return w, frames, report, events


def scouts(c, duration, times, cancel):
    """Branch before a ring enters the reachable set. No trial state is rendered."""
    w = World(c)
    w.audit_geometry = True
    frames = []
    hz = c.step_hz
    stop = round(duration * hz)

    def advance(a, f):
        while a.remaining and a.tick < stop:
            if a.tick % hz == 0:
                cancel()
            if a.tick % (hz // 60) == 0:
                f.append(frame(a))
            a.step()
            if a.maximum_trapped_x > 520 or a.maximum_trapped_y > 800:
                return
        if not a.remaining:
            f.append(frame(a))

    advance(w, frames)
    yield w, frames, []
    caps = [e for e in w.events if e.kind == "cap" and e.ring >= 12]
    if not caps:
        return
    # Include the last cap for endpoint control and earlier contacts near
    # mandatory boundaries. Clearance fractions measure cap leverage.
    selected = {
        max([e for e in caps if e.time <= t] or [caps[0]], key=lambda e: e.time).ring
        for t in times
    }
    selected.update(min(caps, key=lambda e: abs(e.time - t)).ring for t in times)
    selected.add(caps[-1].ring)
    w = World(c)
    w.audit_geometry = True
    frames = []
    budget = round(340 * hz)
    for j in sorted(selected):
        while w.front < j - 12 and w.tick < stop:
            if w.tick % hz == 0:
                cancel()
            if w.tick % (hz // 60) == 0:
                frames.append(frame(w))
            w.step()
        if w.tick >= stop or w.front >= j - 4:
            continue
        # Twelve lanes exceed the full clearance band and tick travel.
        # Only phase of this as-yet untouched arc differs from time zero.
        unit = ceil(c.pellet + c.stroke / 2) / w.radius(j)
        # Sample both sides of the cap. Once a complete suffix lands
        # in the allowed ending window, refine locally instead of scanning on.
        final = j == caps[-1].ring
        fractions = (
            [-0.25, 0.25, -1.0, 1.0]
            if not final
            else [s * k / 32 for k in range(64, 0, -1) for s in (-1, 1)]
        )
        refined = False
        for frac in fractions:
            if budget < 0 and j != caps[-1].ring:
                break
            cancel()
            a = copy(w)
            for field in ("phase", "events", "alive", "crossings"):
                setattr(a, field, getattr(w, field).copy())
            a.balls = [copy(w.balls[0])]
            f = frames.copy()
            a.phase[j] += frac * unit
            try:
                advance(a, f)
            except (RuntimeError, ValueError):
                continue
            budget -= a.tick - w.tick
            if not a.remaining:
                yield a, f, [[j, frac * unit]]
                if final and not refined and 0.25 <= duration - a.tick / hz <= 4.5:
                    anchor = frac
                    idx = fractions.index(frac) + 1
                    fractions[idx:idx] = [
                        anchor + sign * k / 256
                        for k in (1, 2, 3, 4, 6, 8)
                        for sign in (-1, 1)
                    ] + fractions[idx : idx + 16]
                    refined = True


def solve(p, c, cancel=lambda: None, escape=False):
    duration, times = compile_timeline(p)
    check_config(c)
    best = None
    passed = 0
    evaluated = 0
    for w, f, offsets in scouts(c, duration, times, cancel):
        evaluated += 1
        try:
            quality(w, f, p, duration)
            plan = dict(
                version=VERSION,
                offsets=offsets,
                target=p.get("directed_time") if escape else None,
            )
            result = replay(p, c, plan, cancel)
        except (RuntimeError, ValueError):
            continue
        if result[0].events != w.events:
            continue
        passed += 1
        m = result[2]
        score = (
            m["exact"],
            m["within_frame"],
            m["agreement"],
            -sum(v or 0 for v in m["errors_ms"]),
        )
        if best is None or score > best[0]:
            best = (score, plan, result)
        if m["exact"] or passed >= 4:
            break
    if best is None:
        raise ValueError(
            "No V14 trajectory passed motion and duration checks. No audio or timestamps were changed."
        )
    best[1].update(complete_scouts=evaluated, admissible=passed)
    return c, best[1], best[2]


def cached_solve(cache, p, c, cancel, escape, source_id):
    key = digest(
        [
            ENGINE,
            VERSION,
            source_id,
            asdict(c),
            p,
            escape,
            *[
                Path(__file__).with_name(f).read_text()
                for f in ("directed.py", "motion_quality.py", "acoustic_state.py")
            ],
        ]
    )
    path = cache / ("native-" + key + ".json")
    if path.exists():
        saved = read(path)
        result = replay(p, c, saved["plan"], cancel)
        if saved["signature"] != result[2]["trajectory_sha256"]:
            raise ValueError("Changed simulation replay")
        return c, saved["plan"], result
    cfg, plan, result = solve(p, c, cancel, escape)
    write(path, dict(plan=plan, signature=result[2]["trajectory_sha256"]))
    return cfg, plan, result
