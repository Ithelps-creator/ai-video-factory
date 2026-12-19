from dataclasses import replace
import json
from math import cos, hypot, sin
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cache import simulation
from physics import Ball, Settings, World
from search import REFERENCE_COUNTS, assess, simulate

ROOT = Path(__file__).parent


def selected():
    options = json.loads((ROOT/"default.json").read_text())
    return Settings(**{key: value for key, value in options.items() if key not in {"generation", "audio"}})


class PhysicsTests(unittest.TestCase):
    def test_concentric_lanes_and_bounded_gap_phase(self):
        world = World(selected())
        for feed in (0., 25.5, 200.25):
            world.feed = feed
            for ring in range(1, world.c.rings):
                self.assertAlmostEqual(world.radius(ring)-world.radius(ring-1), world.c.pitch)
        for ring in (0, 1, 30, 1300, 1999):
            for time in (0, 2, 55):
                p = world.phase[ring]+time*world.spin[ring]
                self.assertTrue(world.in_gap(ring, cos(p), sin(p), time))
                self.assertFalse(world.in_gap(ring, -cos(p), -sin(p), time))
                self.assertGreater(world.half[ring], 0)
        self.assertLess(max(world.phase)-min(world.phase), 3.6)

    def test_moving_face_and_rotating_round_cap(self):
        config = replace(selected(), rings=1, inner=100, spin=1., pellet=2, stroke=1,
                         orientation=0., ripple=0., edge_jitter=0., band_jitter=0.,
                         width_jitter=0., gap=.6)
        world = World(config)
        face = list(world.ring_hits(Ball(-97.45, 0, -100, 0), 0, 0., .001, -60.))
        hit = next(item for item in face if item[1] == "face")
        self.assertAlmostEqual(hit[0], .05/160, places=7)
        self.assertAlmostEqual(hit[4], 60.)
        a = world.half[0]
        ex, ey = 100*cos(a), 100*sin(a)
        # A stationary ball is approached by the rotating endpoint from inside the gap.
        crossing = World(replace(config, spin=-1.))
        tx, ty = sin(a), -cos(a)
        hits = list(crossing.ring_hits(Ball(ex+2.55*tx, ey+2.55*ty, 0., 0.), 0, 0., .001, 0.))
        cap = next(item for item in hits if item[1] == "cap")
        self.assertAlmostEqual(cap[0], .0005, places=6)
        self.assertGreater(cap[4]*tx+cap[5]*ty, 99.9)

    def test_unproven_outer_clearance_cannot_remove_ring(self):
        config = replace(selected(), rings=1, inner=100, spin=0, gap=.5, orientation=0,
                         pellet=2, stroke=1, gravity=0, air_drag=0, drag=0,
                         band_jitter=0., edge_jitter=0., width_jitter=0., clutch=False)
        for x, vx, clears in ((102.48, 120., False), (102.52, -120., False),
                              (92., 300., True), (-92., -300., False)):
            world = World(replace(config, balls=((x, 0, vx, 0),)))
            for _ in range(42):
                world.step()
            self.assertEqual(world.remaining == 0, clears)
            if clears:
                self.assertAlmostEqual(world.events[0].x, 102.5)
                self.assertEqual(world.balls[0].vx, vx)

    def test_selected_run_validates_every_tick_and_countdown(self):
        config = selected()
        w, frames = simulate(config, 60, 90, 3.6, audit=True)
        stats = assess(w, frames)
        self.assertLessEqual(stats["maximum_step_overlap"], .01)
        self.assertLess(stats["reference_count_mae"], .16)
        self.assertEqual(stats["reference_count_mae"], sum(
            abs(frames[min(round(t*60), len(frames)-1)][1]/config.rings-original/2000)
            for t, original in REFERENCE_COUNTS)/len(REFERENCE_COUNTS))
        for frame in frames:
            self.assertEqual(frame[1], config.rings-sum(event.kind == "pass" for event in w.events[:frame[2]]))
        widths = [hypot(e.x, e.y)-e.radius for e in w.events if e.kind == "pass"]
        self.assertEqual(len(widths), config.rings)
        self.assertAlmostEqual(min(widths), config.pellet+config.stroke/2)
        self.assertAlmostEqual(max(widths), config.pellet+config.stroke/2)

    def test_reproduces_events_and_respects_requested_tail(self):
        base = replace(selected(), rings=1, inner=100, spin=0, orientation=0,
                       gap=.6, pellet=3, stroke=1, gravity=0, air_drag=0,
                       balls=((60, 0, 300, 0),))
        first, a = simulate(base, 60, 4, .65, audit=True)
        second, b = simulate(base, 60, 4, 1.85, audit=True)
        self.assertEqual(first.events, second.events)
        self.assertEqual(a, b[:len(a)])
        self.assertEqual(len(b)-len(a), 72)
        with TemporaryDirectory() as directory:
            first, a = simulation(base, 60, 4, .65, Path(directory))
            cached, b = simulation(base, 60, 4, .65, Path(directory))
            self.assertEqual(first.events, cached.events)
            self.assertEqual(json.dumps(a), json.dumps(b))
