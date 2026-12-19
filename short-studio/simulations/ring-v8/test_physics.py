from dataclasses import replace
import json
from math import hypot
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import wave

import numpy as np
from physics import Event, Settings, World
from render import SR, mix


class PhysicsTests(unittest.TestCase):
    base = Settings(**json.loads(Path(__file__).with_name("default.json").read_text()))

    def test_three_seeds_conserve_event_accounting_and_keep_the_ball_visible(self):
        for seed in (1549, 1550, 1551):
            with self.subTest(seed=seed):
                c = replace(self.base, seed=seed)
                world = World(c)
                world.record_motion = True
                for _ in range(70*c.step_hz):
                    world.step()
                    if not world.remaining:
                        break
                self.assertEqual(world.remaining, sum(world.alive))
                self.assertEqual(world.remaining, 0)
                passes = [item for item in world.events if item.kind == "pass"]
                self.assertEqual(len({item.ring for item in passes}), c.rings)
                self.assertLessEqual(world.max_step_displacement, world.max_speed/c.step_hz+1e-8)
                for _, kind, x, y, vx, vy, ax, ay, nx, ny, ux, uy in world.motion:
                    self.assertLessEqual(hypot(x, y), c.chamber-c.pellet+1e-5)
                    if kind == "field":
                        self.assertAlmostEqual((ax-vx)*c.step_hz, -nx*x-ny*vx, places=7)
                        self.assertAlmostEqual((ay-vy)*c.step_hz, -nx*y-ny*vy+c.gravity, places=7)
                    elif kind == "pass":
                        self.assertGreater(x*vx+y*vy, 0)
                        self.assertEqual((vx, vy), (ax, ay))
                    else:
                        self.assertAlmostEqual(hypot(nx, ny), 1, places=5)
                        self.assertAlmostEqual((ax-vx)*ny-(ay-vy)*nx, 0, places=6)
                        # Kinetic energy cannot rise beyond the motor work at a contact.
                        kinetic = (ax*ax+ay*ay-vx*vx-vy*vy)/2
                        work = (ax-vx)*ux+(ay-vy)*uy
                        self.assertLessEqual(kinetic, work+1e-5)
                        if kind == "face":
                            self.assertEqual((ux, uy), (0., 0.))

    def test_feed_cannot_claim_an_inward_pass(self):
        world = World(replace(self.base, spin=0, balls=((251.5, 0, -1., 0),)))
        world.phase[0] = 0.
        self.assertFalse(any(hit[1] == "pass" for hit in world.ring_hits(world.balls[0], 0, 0, .1, -70)))

    def test_repeatability(self):
        worlds = [World(self.base), World(self.base)]
        for world in worlds:
            for _ in range(3*self.base.step_hz):
                world.step()
        self.assertEqual(worlds[0].events, worlds[1].events)
        self.assertEqual(worlds[0].balls, worlds[1].balls)

    def test_event_audio_is_sample_aligned_and_stereo(self):
        with TemporaryDirectory() as directory:
            first, second = (Path(directory)/name for name in ("baseline.wav", "event.wav"))
            mix([], 1, first, 1)
            mix([Event(.35, "face", 0, 0, 210, 0, 400)], 1, second, 1)
            with wave.open(str(first)) as base, wave.open(str(second)) as event:
                decode = lambda stream: np.frombuffer(stream.readframes(SR), "<i2").reshape(-1, 2)
                residual = decode(event).astype(int)-decode(base).astype(int)
            indexes = np.flatnonzero(np.any(residual, axis=1))
            self.assertLessEqual(abs(indexes[0]-.35*SR), 3)
            self.assertGreater(np.linalg.norm(residual[:, 1]), np.linalg.norm(residual[:, 0]))


if __name__ == "__main__":
    unittest.main()
