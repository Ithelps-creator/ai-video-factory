"""Directed production regression suite. No project writes or export jobs."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import wave

from .acoustic_state import observe
from .directed import replay, solve, cached_solve
from .engines import Settings, World
from .section_audio import arrangement_audio, physical_blend
from .storage import DATA, prepare, read


def arrangement(ends, offset=0):
    parts = [
        dict(
            effect="spacious" if i % 2 else "muffled",
            end=t,
            reverb={"preset": "Soft Hall"} if i % 2 else None,
        )
        for i, t in enumerate(ends)
    ]
    return prepare(dict(start=offset, end=offset + ends[-1], sections=parts))


class DirectedTests(unittest.TestCase):
    def test_calibration(self):
        fixture = read(Path(__file__).with_name("directed_calibration.json"))
        controls = fixture["physics"].pop("ring_overrides")
        c = Settings(**fixture["physics"])

        def audited(c):
            w = World(c)
            for j, angle, spin, half in controls:
                w.phase[j], w.spin[j], w.half[j] = angle, spin, half
            w.audit_geometry = True
            return w

        _, changes, w = observe(c, fixture["duration"], audited)
        self.assertEqual(w.remaining, 0)
        self.assertEqual(len(changes), 3)
        self.assertEqual(sum(e.kind == "pass" for e in w.events), 10)
        self.assertLessEqual(w.maximum_step_overlap, 0.01)
        for e, (t, direction) in zip(changes, fixture["targets"]):
            self.assertEqual(e.outside, direction)
            self.assertLess(abs(e.time - t), 0.00105)

    def test_edited_long_excursion(self):
        previous = None
        for ends in [[4, 12, 17, 22, 26, 30], [3.18, 11.28, 16.4, 23.51, 27.75, 30]]:
            p, _, c, _ = arrangement(ends, 35.0)
            cfg, plan, (w, frames, r, events) = solve(p, c)
            self.assertEqual(len(events), 5)
            self.assertGreater(r["actual_lengths"][1], 7.99)
            self.assertGreater(r["collisions"], 50)
            self.assertGreater(r["removals"], 0)
            self.assertGreater(w.remaining, 0)
            self.assertNotEqual(previous, cfg.balls)
            previous = cfg.balls
            for t, e in zip(ends, events):
                self.assertLess(abs(t - e.time), 1 / 60)
            self.assertEqual(r["directions"], ["outward", "inward"] * 2 + ["outward"])

    def test_production_replay(self):
        p, _, c, _ = arrangement([8.4, 16.1, 23.7, 31.2, 42.8, 49.6, 55.3, 60])
        p["directed_time"] = 59.2
        cfg, plan, (w, frames, r, events) = solve(p, c, escape=True)
        self.assertEqual(len(frames), 3600)
        self.assertLessEqual(abs(r["final_escape"] - 59.2), 1 / 60)
        self.assertEqual(r["removals"], 2000)
        self.assertEqual(w.remaining, 0)
        self.assertGreaterEqual(r["agreement"], 0.99)
        self.assertLessEqual(max(r["errors_ms"]), 1000 / 60)
        self.assertLessEqual(max(r["frame_errors_ms"]), 1000 / 60 + 1e-8)
        self.assertLessEqual(r["penetration"], 0.01)
        w2, f2, r2, e2 = replay(p, cfg, json.loads(json.dumps(plan)))
        self.assertEqual((w.events, frames, r, events), (w2.events, f2, r2, e2))

    def test_cache_and_cancellation(self):
        p, _, c, _ = arrangement([1, 2.5, 4])
        p["fps"] = 30
        with TemporaryDirectory() as name:

            def generate():
                return cached_solve(Path(name), p, c, lambda: None, False, "asset")[2][
                    2
                ]

            first = generate()
            self.assertEqual(first, generate())
            p["sections"][0]["end"] = 1.17
            second = generate()
            self.assertNotEqual(first["trajectory_sha256"], second["trajectory_sha256"])
            self.assertEqual(len(list(Path(name).glob("*.json"))), 2)

        def stop():
            raise InterruptedError("Canceled")

        with self.assertRaises(InterruptedError):
            solve(p, c, stop)

    def test_infeasible(self):
        p, _, c, _ = arrangement([1, 1.022, 4])
        with self.assertRaisesRegex(ValueError, "1.022"):
            solve(p, c)

    def test_local_music_samples(self):
        sources = list((DATA / "assets").glob("*/music.mp3"))
        if not sources:
            self.skipTest("No local music")
        p, engine, c, a = arrangement([0.9, 2.2, 3], 12.0)
        cfg, plan, (w, frames, r, events) = solve(p, c)
        with TemporaryDirectory() as name:
            root = Path(name)
            blend = physical_blend(events, 3, p["sections"])
            arrangement_audio(
                sources[0], root / "design.wav", 12.0, 3, a, p["sections"], root, blend
            )
            with wave.open(str(root / "design.wav")) as reader:
                self.assertEqual(reader.getnchannels(), 2)
                self.assertEqual(reader.getnframes(), reader.getframerate() * 3)
                self.assertTrue(any(reader.readframes(4000)))


class DuneStackTests(unittest.TestCase):
    def test_watched_dune_stack(self):
        from .dune_preview import request

        try:
            p, _, c, _ = prepare(request()["project"])
        except FileNotFoundError:
            self.skipTest("Saved Dune preview snapshot unavailable")
        cfg, plan, (world, frames, report, events) = solve(p, c)
        self.assertEqual(c.rings, 2000)
        self.assertEqual(
            [e.ring for e in world.events if e.kind == "pass"], list(range(c.rings))
        )
        self.assertFalse(any(world.alive))
        self.assertEqual([e.outside for e in events], [True, False, True])
        self.assertGreater(events[1].ring, events[0].ring)
        self.assertLess(abs(report["actual_lengths"][1] - 7.6588115), 1 / 60)
        self.assertLessEqual(max(report["errors_ms"]), 1000 / 60)
        self.assertGreaterEqual(report["agreement"], 0.99)
        self.assertLessEqual(report["penetration"], 0.01)
        self.assertGreater(report["feed_moving_frames"], 1000)
        self.assertGreater(
            len({round(e.strength) for e in world.events if e.kind == "face"}), 80
        )
        self.assertTrue(
            all(b[0] >= a[0] and b[1] <= a[1] for a, b in zip(frames, frames[1:]))
        )
        self.assertEqual([e.time for e in events], report["actual"])
