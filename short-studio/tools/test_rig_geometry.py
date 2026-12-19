"""Check mechanism relationships the existing motion probes cannot see."""
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "animation"), str(ROOT / "factory")]

import capstan_rig
import compass_rig
import dune_rig
import ginkgo_rig
import glacier_bend_rig
import ice_crystal_rig
import iris_rig
import lobster_molt_rig
import lockstitch_rig
import piano_damper_rig
from scene_director import compile_book
from scene_raster import node


def sample(rig, index, clocks):
    original = rig.scene_book()["scenes"][index-1]
    scene, = compile_book({"scenes": [{**original, "index": 1}]}, 1)
    return node({"scene": scene, "clocks": clocks})


def location(frame, name):
    return frame[name]["m"][4:]


class MechanismGeometryTests(unittest.TestCase):
    def test_lockstitch_hook_tip_pulls_connected_loop_outside_case(self):
        clocks = [i/24 for i in range(25)]
        for frame in sample(lockstitch_rig, 4, clocks):
            center = location(frame,"bobbinCase")
            self.assertEqual(center,[270,506])
            a,b,_,_,x,y=frame["hook"]["m"]
            tip=(x+101*a,y+101*b)
            self.assertLess(math.dist(tip,location(frame,"wrap15")),.02)
            for name in (f"wrap{i}" for i in range(3,28)):
                self.assertGreater(math.dist(center,location(frame,name)),92.9)

    def test_piano_vibration_has_two_directions_and_damper_contact(self):
        ringing = sample(piano_damper_rig,4,[i/40 for i in range(41)])
        for direction in (-1,1):
            self.assertTrue(any(row[f"travel{direction}"]["opacity"]>.8 for row in ringing))
        damped = sample(piano_damper_rig,5,[1])[0]
        self.assertEqual(location(damped,"felt")[1]+24,location(damped,"wire")[1])
        for direction in (-1,1):
            self.assertLess(damped[f"travel{direction}"]["opacity"],.01)

    def test_capstan_messenger_and_cable_move_same_direction_as_lashings(self):
        start,end=sample(capstan_rig,5,[0,1])
        for pair in ("lash0","messengermark0","heavymark0"):
            self.assertAlmostEqual(location(end,pair)[0]-location(start,pair)[0],49)
        self.assertEqual(location(end,"drum"), location(start,"drum"))

    def test_hexagonal_growth_keeps_six_directions(self):
        frame=sample(ice_crystal_rig,6,[1])[0]
        for i in range(6):
            a,b=frame[f"armsaxis{i}"]["m"][:2]
            self.assertAlmostEqual(a,math.cos(i*math.tau/6),places=6)
            self.assertAlmostEqual(b,math.sin(i*math.tau/6),places=6)

    def test_radial_iris_fibers_shorten_as_pupil_opens(self):
        start,end=sample(iris_rig,6,[0,1])
        self.assertEqual(location(start,"viewanchor0"),location(end,"viewanchor0"))
        self.assertGreater(location(end,"viewtip0")[0],location(start,"viewtip0")[0])
        for frame in (start,end):
            pupil_radius=frame["viewpupil"]["m"][0]*125
            self.assertAlmostEqual(location(frame,"viewtip0")[0]-270,pupil_radius+9)

    def test_ginkgo_gold_blade_stays_while_green_overlay_fades(self):
        start,end=sample(ginkgo_rig,5,[0,1])
        self.assertEqual(location(start,"canopyblade"),location(start,"canopygreen"))
        self.assertEqual(end["canopyblade"]["opacity"],1)
        self.assertEqual(end["canopygreen"]["opacity"],0)

    def test_dune_moves_past_fixed_rocks(self):
        start,end=sample(dune_rig,6,[0,1])
        self.assertEqual(location(start,"rock0"),location(end,"rock0"))
        self.assertGreater(location(end,"dune")[0],location(start,"dune")[0])

    def test_horizontal_projection_approaches_zero_at_dip_pole(self):
        start,end=sample(compass_rig,5,[0,1])
        self.assertAlmostEqual(start["dipaxis"]["m"][0],math.cos(math.radians(45)))
        self.assertLessEqual(end["dipaxis"]["m"][0],.01)

    def test_crevasse_opens_without_scaling_its_length(self):
        start,end=sample(glacier_bend_rig,5,[0,1])
        a,b,c,d,*_=start["seam0"]["m"]
        self.assertAlmostEqual(math.hypot(a,b),1)
        self.assertLess(math.hypot(c,d),.04)
        self.assertAlmostEqual(math.hypot(*end["seam0"]["m"][2:4]),1)

    def test_lobster_leaves_the_stationary_husk(self):
        start,end=sample(lobster_molt_rig,5,[0,1])
        self.assertEqual(location(start,"empty"),location(end,"empty"))
        self.assertGreater(math.dist(location(end,"animal"),location(end,"empty")),200)


if __name__ == "__main__":
    unittest.main()
