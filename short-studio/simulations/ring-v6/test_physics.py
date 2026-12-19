"""Analytic contacts, repeatability and a full default-run geometry audit."""
from dataclasses import replace
import json
from math import cos, hypot, pi, sin
from pathlib import Path
import unittest

from physics import Settings, World, radial_roots

ROOT = Path(__file__).resolve().parent


class PhysicsTests(unittest.TestCase):
    def fixture(self, ball, **overrides):
        config = Settings(rings=1, inner=100, chamber=0, pitch=6, stroke=1,
                          pellet=1.5, spin=0, gravity=0, spring=0, drag=0, air_drag=0,
                          restitution=1, orientation=0, balls=(ball,))
        return World(replace(config, **overrides))

    def test_circle_sweep(self):
        self.assertEqual(radial_roots(0, 0, 20, 0, 10, 0), (-.5, .5))
        self.assertAlmostEqual(radial_roots(0, 0, 20, 0, 10, -5)[1], .4)

    def test_solid_face_reflects_with_elastic_energy(self):
        world = self.fixture((-96, 0, -960, 0))
        for _ in range(5):
            world.step()
        self.assertEqual([e.kind for e in world.events], ["face"])
        self.assertAlmostEqual(world.events[0].time, 2/960)
        self.assertAlmostEqual(world.balls[0].vx, 960)
        self.assertEqual(world.remaining, 1)

    def test_gap_requires_outward_clearance(self):
        world = self.fixture((96, 0, 960, 0))
        for _ in range(8):
            world.step()
        self.assertEqual([e.kind for e in world.events], ["pass"])
        self.assertAlmostEqual(world.events[0].time, 4/960)
        self.assertAlmostEqual(world.balls[0].vx, 960)
        self.assertEqual(world.remaining, 0)
        inward = self.fixture((104, 0, -960, 0))
        for _ in range(8):
            inward.step()
        self.assertEqual(inward.remaining, 1)
        self.assertEqual(inward.events, [])

    def test_rotating_cap_uses_wall_velocity(self):
        world = self.fixture((0, 0, 0, 0), spin=.7)
        theta = world.phase[0]+world.half[0]-.010
        ball = world.balls[0]
        ball.x, ball.y = 96*cos(theta), 96*sin(theta)
        ball.vx, ball.vy = 960*cos(theta), 960*sin(theta)
        for _ in range(8):
            world.step()
        self.assertEqual(world.events[0].kind, "cap")
        self.assertEqual(world.remaining, 1)
        self.assertNotAlmostEqual(hypot(ball.vx, ball.vy), 960)

    def test_pair_conserves_momentum_and_energy(self):
        world = self.fixture((-4, 0, 960, 0), balls=((-4, 0, 960, 0), (4, 0, -480, 0)))
        for _ in range(8):
            world.step()
        self.assertEqual([e.kind for e in world.events], ["pair"])
        self.assertAlmostEqual(world.balls[0].vx, -480)
        self.assertAlmostEqual(world.balls[1].vx, 960)

    def test_chamber_reflection(self):
        world = self.fixture((110, 0, 960, 0), chamber=115, chamber_restitution=.5)
        for _ in range(8):
            world.step()
        self.assertEqual([e.kind for e in world.events], ["wall"])
        self.assertAlmostEqual(world.balls[0].vx, -480)
        self.assertEqual(world.remaining, 1)

    def test_default_run_determinism_and_geometry(self):
        cfg = Settings(**json.loads((ROOT/"default.json").read_text()))
        a, b = World(cfg), World(cfg)
        max_depth = 0.
        wall_overrun = 0.
        for _ in range(cfg.step_hz*95):
            a.step()
            b.step()
            ball = a.balls[0]
            t = a.tick/cfg.step_hz
            radial = hypot(ball.x, ball.y)
            wall_overrun = max(wall_overrun, radial+cfg.pellet-cfg.chamber)
            for j in a.candidates(ball, 0, 0):
                r = a.radius(j)
                if a.in_gap(j, ball.x, ball.y, t):
                    phase = a.phase[j]+cfg.spin*t
                    distance = min(hypot(ball.x-r*cos(phase+s*a.half[j]),
                                         ball.y-r*sin(phase+s*a.half[j])) for s in (-1,1))
                else:
                    distance = abs(radial-r)
                max_depth = max(max_depth, cfg.pellet+cfg.stroke/2-distance)
            if a.tick % (cfg.step_hz//60) == 0:
                self.assertEqual(a.remaining, sum(a.alive))
                self.assertEqual(a.balls, b.balls)
            if a.remaining == 0:
                break
        self.assertEqual(a.remaining, 0)
        self.assertEqual(a.events, b.events)
        passes = [e for e in a.events if e.kind=="pass"]
        self.assertEqual(sorted(e.ring for e in passes), list(range(cfg.rings)))
        self.assertTrue(all(a.in_gap(e.ring, e.x, e.y, e.time) for e in passes))
        self.assertLessEqual(a.max_step_displacement, a.max_speed/cfg.step_hz+1e-8)
        self.assertLess(wall_overrun, .001)
        self.assertLess(max_depth, .01)
        print(f"Passes {len(passes)}; first {passes[0].time:.6f}s; last {passes[-1].time:.6f}s; "
              f"max step {a.max_step_displacement:.6f}px; max arc penetration {max_depth:.8f}px; "
              f"max chamber overrun {wall_overrun:.8f}px; solver iterations {a.collision_iterations}.")


if __name__ == "__main__":
    unittest.main(verbosity=2)
