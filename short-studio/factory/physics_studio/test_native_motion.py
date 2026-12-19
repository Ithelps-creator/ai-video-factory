"""Physical and visual gates for the locked Dune review, without media jobs."""

from dataclasses import replace
from pathlib import Path
import unittest

from .directed import check_config, replay, VERSION
from .motion_quality import failures
from .storage import prepare, read
from .dune_preview import request


class NativeReviewTests(unittest.TestCase):
    def test_visual_controls(self):
        approved = read(Path(__file__).with_name("approved_motion.json"))
        rejected = read(Path(__file__).with_name("orbital_motion.json"))
        self.assertEqual(failures(approved, 58.86667), [])
        self.assertIn("orbit", failures(rejected, 65.6))

    def test_injected_motion_prohibited(self):
        _, _, c, _ = prepare({})
        for changed in (
            replace(c, spring=1),
            replace(c, gravity=0),
            replace(c, air_drag=0),
            replace(c, feed_limit=112),
        ):
            with self.assertRaises(ValueError):
                check_config(changed)

    def test_native_review_cannot_be_mistaken_for_sync(self):
        try:
            p, _, c, _ = prepare(request()["project"])
        except FileNotFoundError:
            self.skipTest("Local Dune snapshot unavailable")
        # Replay a recorded regression case without tuning it to the assertions.
        plan = dict(
            version=VERSION, offsets=[[1685, -0.01630512774388318]], target=None
        )
        w, frames, m, events = replay(p, c, plan)
        self.assertFalse(m["exact"])
        self.assertEqual(m["within_frame"], 0)
        self.assertEqual(
            [e.ring for e in w.events if e.kind == "pass"], list(range(c.rings))
        )
        self.assertEqual(m["visual"]["windows"][1]["orbit_windows"], 0)
        self.assertEqual(m["actual"], [e.time for e in events])
        self.assertEqual(len(frames), round((p["end"] - p["start"]) * 60))
        self.assertLessEqual(m["penetration"], 0.01)
