"""Full-run geometry and pacing measurements, independent of requested music."""

import numpy as np


def measure(c, frames, events, phase, spin, camera):
    releases = np.array([e.time for e in events if e.kind == "pass"])
    contacts = [e for e in events if e.kind != "pass"]
    impacts = np.array([e.time for e in contacts])
    if not len(releases) or not contacts:
        raise ValueError("No physical clearance or contact.")
    a = np.array([(f, c.rings - n, *balls[0]) for f, n, _, balls in frames if n])
    feed, removed, x, y = a.T
    t = np.arange(len(a)) / 60
    r = np.hypot(x, y)
    angle = np.unwrap(np.arctan2(y, x))
    dr = np.diff(r)
    da = np.diff(angle)
    arc = abs(da) * r[:-1]
    rim = c.inner + c.pitch * removed - feed
    pct = lambda v: np.percentile(v, [10, 50, 90, 99]).tolist()

    def flips(v):
        return int(np.sum(v[1:] * v[:-1] < 0))

    windows = []
    for seconds in (1, 2, 4):
        k = 60 * seconds
        if len(t) <= k:
            continue

        def rolling(v):
            s = np.r_[0, np.cumsum(v)]
            return s[k:] - s[:-k]

        count = removed[k:] - removed[:-k]
        hits = np.diff(np.searchsorted(impacts, t))
        tangent = rolling(arc)
        radial = rolling(abs(dr))
        sweep = abs(angle[k:] - angle[:-k])
        turns = rolling(np.r_[0, dr[:-1] * dr[1:] < 0])
        progress = (r + feed)[k:] - (r + feed)[:-k]
        orbit = (
            (sweep > np.pi)
            & (tangent > 4 * np.maximum(1, radial))
            & (turns < 3)
            & (rolling(hits) < 2)
        )
        windows.append(
            dict(
                seconds=seconds,
                orbit_windows=int(orbit.sum()),
                min_radial=float(radial.min()),
                max_angle=float(sweep.max()),
                max_tangent_ratio=float((tangent / np.maximum(radial, 1)).max()),
                max_moving_progress=float(progress.max()),
                rate_cv=float(count.std() / max(0.01, count.mean())),
                peak=int(count.max()),
                stationary=float(np.mean(count == 0)),
            )
        )
    gap = []
    for j, second in zip(removed[::30].astype(int), t[::30]):
        if j + 128 <= c.rings:
            p = np.array(phase[j : j + 128]) + second * np.array(spin[j : j + 128])
            gap.append(
                [abs(np.mean(np.exp(1j * p))), np.mean(abs(np.diff(np.unwrap(p))))]
            )
    intervals = np.diff(releases)
    bursts = np.diff(np.r_[0, np.flatnonzero(intervals > 0.1) + 1, len(releases)])

    def sample(i):
        return [float(t[i]), int(c.rings - removed[i]), float(rim[i]), float(r[i])]

    return dict(
        windows=windows,
        ball_radius=pct(r),
        radial_speed=pct(abs(dr) * 60),
        tangential_speed=pct(arc * 60),
        angular_travel=float(abs(da).sum()),
        angular_reversals=flips(da),
        radial_reversals=flips(dr),
        impacts=len(contacts),
        impact_rate=len(contacts) / releases[-1],
        impact_strength=pct([e.strength for e in contacts]),
        removals=len(releases),
        release_speed=pct([e.radial_speed for e in events if e.kind == "pass"]),
        first=releases[0],
        last=releases[-1],
        max_pause=max(np.diff(np.r_[0, releases])),
        intervals=pct(intervals),
        burst_count=len(bursts),
        bursts=pct(bursts),
        last_second=int(sum(releases > releases[-1] - 1)),
        rim=pct(rim),
        feed_speed=pct(np.diff(feed) * 60),
        gap_coherence=pct(np.array(gap)[:, 0]) if gap else [],
        phase_step=pct(np.array(gap)[:, 1]) if gap else [],
        cropped=int(
            np.sum(
                ((abs(x) + c.pellet) * camera > 540)
                | ((y + c.pellet) * camera > 1920 * 0.482)
                | ((y - c.pellet) * camera < -1920 * 0.518)
            )
        ),
        elapsed=[sample(min(len(t) - 1, i * 60)) for i in (3, 14, 28, 42, 56)],
        stages=[
            sample(min(len(t) - 1, np.searchsorted(removed, q * c.rings)))
            for q in (0.1, 0.25, 0.5, 0.75, 0.9)
        ],
    )


def failures(m, duration):
    checks = {
        "orbit": any(w["orbit_windows"] for w in m["windows"] if w["seconds"] >= 2),
        "insufficient radial motion": m["radial_speed"][1] < 180
        or m["windows"][1]["min_radial"] < 140,
        "overgrown chamber": m["rim"][2] > 315 or m["rim"][3] > 555,
        "stalled stack": m["max_pause"] > 12,
        "uniform or sparse releases": m["burst_count"] < 9
        or m["windows"][1]["rate_cv"] < 1.08,
        "low contact rate": m["impact_rate"] < 1,
        "gap clustering": not m["phase_step"]
        or not 0.09 < m["phase_step"][1] < 0.24
        or not 0.90 < m["gap_coherence"][1] < 0.99,
        "late or prolonged ending": not 0.25 <= duration - m["last"] <= 4.5,
        "weak final burst": m["last_second"] < 40,
    }
    return [k for k, v in checks.items() if v]
