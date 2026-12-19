from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from physics import Settings
from render import Painter, ROOT
from search import simulate


class RenderTests(unittest.TestCase):
    def test_native_painter_consumes_escape_at_first_eligible_frame(self):
        config = Settings(rings=1, inner=100, pitch=2, stroke=1, pellet=3,
                          chamber=0, gravity=0, spring=0, field_stiffness=0,
                          drag=0, air_drag=0, spin=0, orientation=0,
                          balls=((67, 0, 300, 0),))
        world, frames = simulate(config, 60, .6)
        after = next(i for i, frame in enumerate(frames) if frame[1] == 0)
        escape = world.events[-1].time
        self.assertLess((after-1)/60, escape)
        self.assertLessEqual(escape, after/60)
        with TemporaryDirectory() as temporary:
            native = Path(temporary)/"shade.dylib"
            subprocess.run(["cc", "-O3", "-dynamiclib", str(ROOT/"shade.c"), "-o", str(native)],
                           check=True)
            painter = Painter(config, world, 480, native)
            painter.prepare_finale()
            before = painter.render((after-1)/60, frames[after-1], [])
            self.assertTrue(painter.alive[0])
            self.assertIsNone(painter.blast)
            end = painter.render(after/60, frames[after], [])
            self.assertFalse(painter.alive[0])
            self.assertEqual(painter.blast[0], escape)
            self.assertEqual(end.size, (270, 480))
            self.assertNotEqual(end.tobytes(), before.tobytes())
