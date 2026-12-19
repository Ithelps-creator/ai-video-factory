import json
from pathlib import Path
from math import hypot
import unittest

from physics import Settings, World
from search import assess, simulate

ROOT = Path(__file__).parent


def settings(name):
    config = json.loads((ROOT/name).read_text())
    config.pop("generation", None)
    return Settings(**config)


class PhysicsTests(unittest.TestCase):
    def test_selected_seeds_are_different_complete_and_clear(self):
        signatures = []
        for config in sorted(ROOT.glob("seed-*.json")):
            with self.subTest(seed=config.stem):
                world, frames = simulate(settings(config.name), 60, 77)
                result = assess(world, frames)
                self.assertEqual(world.remaining, 0)
                self.assertGreater(result["impacts"], 40)
                self.assertLessEqual(result["maximum_sampled_overlap"], .01)
                self.assertLess(result["final_escape"], 65)
                signatures.append(result["count_at_quarters"])
        self.assertEqual(len({tuple(signature) for signature in signatures}), 3)

    def test_reproducible_and_impulse_has_no_artificial_energy(self):
        config = settings("seed-110.json")
        first = World(config)
        second = World(config)
        first.record_motion = True
        for _ in range(10*config.step_hz):
            first.step()
            second.step()
        self.assertEqual(first.events, second.events)
        self.assertEqual(first.balls, second.balls)
        for _, kind, x, y, vx, vy, ax, ay, nx, ny, ux, uy in first.motion:
            if kind == "field":
                self.assertAlmostEqual((ax-vx)*config.step_hz, -ny*vx, places=7)
                self.assertAlmostEqual((ay-vy)*config.step_hz, config.gravity-ny*vy, places=7)
            elif kind == "pass":
                self.assertGreater(x*vx+y*vy, 0)
                self.assertEqual((vx, vy), (ax, ay))
            else:
                self.assertAlmostEqual(hypot(nx, ny), 1, places=5)
                self.assertAlmostEqual((ax-vx)*ny-(ay-vy)*nx, 0, places=6)
                kinetic_change = (ax*ax+ay*ay-vx*vx-vy*vy)/2
                self.assertLessEqual(kinetic_change, (ax-vx)*ux+(ay-vy)*uy+1e-5)

    def test_geometry_rejects_inward_and_unproven_clearance(self):
        for vx in (-1., 100.):
            world = World(Settings(rings=1, chamber=0, inner=249, stroke=1, pellet=2,
                                   gravity=0, drag=0, air_drag=0, spring=0, field_stiffness=0, spin=0, clutch=False,
                                   balls=((251.49, 0, vx, 0),)))
            world.phase[0] = 0.
            world.step()
            self.assertEqual(world.remaining, 1)
        world = World(Settings(rings=1, chamber=0, inner=249, stroke=1, pellet=2,
                               gravity=0, drag=0, air_drag=0, spring=0, field_stiffness=0, spin=0, clutch=False,
                               balls=((240, 0, 400, 0),)))
        world.phase[0] = 0.
        for _ in range(40):
            world.step()
        self.assertEqual(world.remaining, 0)
        self.assertAlmostEqual(world.events[0].x, 251.5)
        self.assertEqual(world.balls[0].vx, 400.)
