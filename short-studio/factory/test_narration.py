"""Targeted checks for direction, transcript rejection and backend fallback."""
import json
import subprocess
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

import numpy as np

import audio
from animation import retime
from factory import emotion, narration, narration_guard
from factory.narration_guard import GuardFailure


class NarrationTests(unittest.TestCase):
    def setUp(self):
        self.episode = {
            "slug": "fixture", "title": ["A quiet rescue"], "duration": 57.5,
            "language": "en-us", "narrationPlaybackSpeed": 1.15, "fps": 30,
            "voice": "am_michael", "voicePriorityMix": True,
            "shots": [{"id": "first", "line": "The light stayed dark."},
                      {"id": "second", "line": "Then someone answered."}],
        }
        self.direction = {"profile": "human", "beats": [
            {"purpose": "invite", "pace": "measured",
             "emphasis": "stayed dark", "pause": "beat"},
            {"purpose": "resolve", "pace": "conversational",
             "emphasis": "someone answered", "pause": "flow"},
        ]}

    def test_director_uses_full_script_and_preserves_it(self):
        marker = "<|im_end|>"
        self.episode["shots"][1]["line"] += " " + marker
        original = json.dumps(self.episode)
        with patch.object(emotion.subprocess, "run") as call:
            call.return_value.stdout = json.dumps(self.direction)
            direction = emotion.direct(self.episode)
        args = call.call_args.args[0]
        prompt = args[args.index("-p") + 1]
        self.assertIn("The light stayed dark.", prompt)
        self.assertIn(r"Then someone answered. \u003c|im_end|>", prompt)
        self.assertEqual(direction, self.direction)
        self.assertEqual(json.dumps(self.episode), original)

    def test_profile_sets_sustained_delivery_without_repeating_beats(self):
        beat = {"purpose": "explain", "pace": "conversational", "emphasis": "", "pause": "flow"}
        direction = {"profile": "discovery", "beats": [beat, beat]}
        guide = emotion.instructions(self.episode, direction)
        self.assertIn("light audible smile", guide)
        self.assertIn("same conversational voice", guide)
        self.assertNotIn("Section 2", guide)
        self.assertNotIn("The light stayed dark.", guide)

    def test_acoustic_spelling_and_word_order(self):
        runs = [{"text": token, "start": index / 4, "end": index / 4 + .18}
                for index, token in enumerate(("A", "tide", "pool", "can’t", "wait"))]
        result = narration.verified_words("A tide-pool can't wait.", runs, 2)
        self.assertEqual(result[1][:2], ("tide-pool", .25))
        self.assertAlmostEqual(result[1][2], .68)
        for bad in (runs[:-1], runs + runs[-1:], [runs[1], *runs]):
            with self.assertRaises(ValueError):
                narration.verified_words("A tide-pool can't wait.", bad, 2)

    def test_fallback_and_acoustic_preflight(self):
        with (tempfile.TemporaryDirectory() as folder,
              patch.object(narration, "TTS_PYTHON", Path(__file__)),
              patch.object(narration, "direct", return_value=self.direction),
              patch.object(narration, "generate") as generate):
            # Whole-take validation fails for Qwen, then Chatterbox is tried once.
            words = [(word, i * 7., i * 7. + .25) for i, word in
                     enumerate("The light stayed dark. Then someone answered.".split())]
            speech = np.zeros(44 * 24000, dtype=np.float32)
            generate.side_effect = [ValueError("missing word"), (speech, words, {"engine": "chatterbox"})]
            report = {"fallbacks": []}
            self.assertIsNotNone(narration.synthesize(self.episode, report, Path(folder)))
            self.assertEqual([c.args[0] for c in generate.call_args_list], ["qwen", "chatterbox"])
            request = narration.load_json(generate.call_args.args[1])
            self.assertEqual(request["text"], "The light stayed dark.\nThen someone answered.")
            self.assertIn("attentive to the people", request["instructions"])
            self.assertEqual(report["engine"], "chatterbox")
            self.assertEqual(report["fallbacks"][0]["stage"], "qwen")
            self.assertLessEqual(report["playbackSpeed"], 1.12)

            generate.reset_mock(side_effect=True)
            generate.side_effect = ValueError("missing word")
            self.assertIsNone(narration.synthesize(self.episode, {"fallbacks": []}, Path(folder)))
            self.assertEqual([c.args[0] for c in generate.call_args_list], ["qwen", "chatterbox"])

            generate.reset_mock()
            generate.side_effect = narration.TranscriberUnavailable("missing local recognition asset")
            report = {"fallbacks": []}
            self.assertIsNone(narration.synthesize(self.episode, report, Path(folder)))
            self.assertEqual([c.args[0] for c in generate.call_args_list], ["qwen"])
            self.assertEqual(report["fallbacks"][0]["stage"], "acoustic timing")
            self.assertEqual(report["direction"], self.direction)

    def test_recovery_requires_consecutive_green_and_keeps_original_swap_baseline(self):
        with (patch.object(narration_guard.watch, "sample_memory",
                           side_effect=[(2, 10), (1, 11), (2, 11), (1, 12), (1, 13), (1, 14), (1, 522)]),
              patch.object(narration_guard.time, "sleep"),
              patch.object(narration_guard.shutil, "disk_usage") as disk):
            disk.return_value.free = 20 * narration_guard.watch.GIB
            runner = narration_guard.StageRunner(Path("."))
            self.assertEqual(runner.recover(), (1, 14))
            self.assertEqual(runner.baseline, 10)
            with self.assertRaisesRegex(GuardFailure, "swap increased"):
                runner.recover()

    def test_resume_reuses_wave_after_transcription_watchdog_stop(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            request = folder / "request.json"
            narration.save_json(request, {"text": "One two.", "instructions": "Read clearly."})
            calls = []

            class Runner:
                blocked = True

                def run(self, stage, args, _):
                    calls.append(stage)
                    if stage == "qwen":
                        output = args[-1]
                        with wave.open(str(output), "wb") as wav:
                            wav.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
                            wav.writeframes(np.full(30 * 24000, 1300, dtype="<i2").tobytes())
                        narration.save_json(output.with_suffix(".json"), {"engine": "qwen"})
                    elif stage == "qwen-transcription":
                        if self.blocked:
                            raise GuardFailure("pressure=2")
                        return json.dumps([{"text": "One", "start": 0, "end": .5},
                                           {"text": "two", "start": .5, "end": 1}])
                    return ""

            runner = Runner()
            with patch.object(narration, "transcriber", return_value=Path("/transcribe")):
                with self.assertRaises(GuardFailure):
                    narration.generate("qwen", request, folder, runner, "en-us")
                self.assertTrue((folder / "qwen.wav").is_file())
                runner.blocked = False
                result = narration.generate("qwen", request, folder, runner, "en-us")
                self.assertEqual([item[0] for item in result[1]], ["One", "two."])
                narration.generate("qwen", request, folder, runner, "en-us")
            self.assertEqual(calls.count("qwen"), 1)
            self.assertEqual(calls.count("qwen-transcription"), 2)

    def test_mix_and_retime_share_the_measured_clock(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            episode_path = folder / "episode.json"
            episode_path.write_text(json.dumps(self.episode))
            assets = folder / "fixture"
            words = [(word, i * 7., i * 7. + .25) for i, word in
                     enumerate("The light stayed dark. Then someone answered.".split())]
            speech = np.sin(np.arange(43 * 24000, dtype=np.float32) * .06) * .1

            def fixture(episode, report, _, runner):
                episode["duration"] = 44
                report.update(engine="qwen", direction=self.direction, playbackSpeed=1.05)
                return speech, words

            with (patch("factory.narration.synthesize", side_effect=fixture),
                  patch("factory.narration_guard.StageRunner.run",
                        side_effect=lambda stage, args, timeout: subprocess.run(args, check=True)),
                  patch("sys.argv", ["audio.py", str(episode_path), "--output-dir", str(assets)])):
                audio.main()
            timeline = json.loads((folder / "timeline.json").read_text())
            self.assertEqual(timeline["narration"]["engine"], "qwen")
            self.assertEqual(timeline["shots"][1]["startMs"], 28005)
            self.assertTrue(timeline["shots"][0]["words"][-1]["emphasis"])
            motion = folder / "motion.json"
            motion.write_text('{"shots": {"first": {}, "second": {}}}')
            output = folder / "render-timeline.json"
            with (patch.object(retime, "ROOT", folder),
                  patch("sys.argv", ["retime.py", str(folder/"timeline.json"), str(motion),
                                     str(output), "--speed", "1.05"])):
                retime.main()
            timed = json.loads(output.read_text())
            with wave.open(str(assets/"motion/mix.wav")) as wav:
                audio_duration = wav.getnframes() / wav.getframerate()
            self.assertAlmostEqual(audio_duration, timed["duration"], delta=1/30)
            audio.verify(timed["shots"], timed["duration"])
            self.assertEqual(timed["shots"][0]["endMs"], timed["shots"][1]["startMs"])
            self.assertEqual([cue["text"] for shot in timed["shots"] for cue in shot["words"]],
                             [word for word, _, _ in words])


if __name__ == "__main__":
    unittest.main()
