"""Source-free production contracts with all external transport blocked or simulated."""
from io import BytesIO
import json
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "factory"))
import cloud_intelligence as cloud
import entertainment_story as story
import intelligence as deps
import research_engine
import server


def river():
    return [
        "Have you ever followed a ribbon of muddy water and wondered what it carries around the next bend?",
        "Water flows toward the valley, gathering into a shallow stream as smaller channels feed it from both sides.",
        "Sediment falls downward, settling on the riverbed as the current slows where the shallow channel begins to widen.",
        "Particles drift sideways, carried off the main current into an eddy that curls behind a protruding rock.",
        "Water moves across the floodplain, leaving a thin layer of fine material as it returns to the channel.",
        "Those layers can preserve traces of former floods long after the river has returned to its familiar banks.",
        "Picture that quiet bend again. A river can move a landscape, one small grain at a time.",
    ]


def forts():
    return [
        "Have you ever wondered what a fortress looked like to the sailors trying to guide a ship past it?",
        "Water moves toward the harbor, funneling between the stone walls where the builders narrowed the harbor entrance.",
        "Wind travels across the harbor, reaching the sails on an approaching vessel before it enters the sheltered basin.",
        "Water flows across an open channel, giving arriving crews a moving boundary to judge before they approach the landing.",
        "Particles fall downward, leaving bands of mud along the quieter shore as harbor water settles behind the breakwater.",
        "A fortress beside a harbor could help a settlement control which ships entered and where they came ashore.",
        "From the deck, that stone outline was more than scenery. It marked the entrance to a guarded city.",
    ]


def moon():
    return [
        "What if a visiting spacecraft found that plumes were dancing over a distant moon instead of a quiet surface?",
        "Particles rise upward, climbing away from a vent in the ground as the escaping gas carries them along.",
        "Particles travel across the sky, following different paths once they leave the jet and spread into the surrounding space.",
        "Particles fall downward, returning to the surface if their paths curve back toward the gravity of the moon.",
        "Particles drift sideways, widening the plume as neighboring streams move away from the vent along different trajectories.",
        "A passing spacecraft could sample some of that material and learn what the plume carries without ever touching down.",
        "Picture a camera following a single grain. The trace it leaves could tell a story about the moon below.",
    ]


def make_plan(title, lines):
    return {"title": title, "scenes": [
        {"narration": line, "image": "Wide cross-section with the moving subject clearly framed against its environment",
         "motion": " FLOW ", "label": f"Beat {i}"}
        for i, line in enumerate(lines, 1)]}


class EntertainmentTests(TestCase):
    def setUp(self):
        for target in ((cloud, "keychain"), (cloud, "build_opener"), (research_engine, "retrieve"), (research_engine, "nli")):
            guard = patch.object(*target, side_effect=AssertionError("Unexpected real provider or research call"))
            guard.start()
            self.addCleanup(guard.stop)

    def test_source_free_categories_materialize_in_real_worker(self):
        for title, lines in (("How does a river move sediment?", river()),
                             ("The harbor fortress", forts()),
                             ("What if a moon had visible plumes?", moon())):
            with self.subTest(title=title), TemporaryDirectory() as path:
                job = Path(path)
                settings = server.settings({"topic": title})
                output = make_plan(title, lines)
                # Missing and unreadable optional research must both leave the real worker usable.
                if lines != river():
                    (job / "research.json").write_text("invalid JSON")
                fake = Mock()
                fake.generate.side_effect = [output, {"publishable": True, "reason": "", "plan": output}]
                with (
                    patch.object(story, "Cloud", return_value=fake),
                    patch.object(sys, "argv", ["intelligence.py", path]),
                    patch.dict(deps.os.environ, {"FACTORY_INTELLIGENCE": "production"}),
                ):
                    deps.write(job / "request.json", settings)
                    deps.main()
                self.assertEqual([call.args[0] for call in fake.generate.call_args_list], [cloud.GROQ, cloud.GEMINI])
                self.assertTrue(all(call.kwargs["attempts"] == 1 for call in fake.generate.call_args_list))
                self.assertFalse(fake.generate.call_args.args[3]["local_excerpts"])
                plan = server.file_json(job / "plan.json")
                if lines == river():
                    self.assertFalse((job / "research.json").exists())
                else:
                    self.assertEqual((job / "research.json").read_text(), "invalid JSON")
                self.assertEqual(plan["editorial_review"]["status"], "reviewed")
                self.assertTrue(all("source" not in scene for scene in plan["scenes"]))
                with patch.object(sys, "argv", ["worker.py", path]):
                    worker = runpy.run_path(str(Path(deps.ROOT) / "worker.py"))
                    deps.write(job / "state.json", {"status": "running"})
                    media_started = RuntimeError("preflight passed; stop before media generation")
                    with (
                        patch.dict(worker["main"].__globals__, {"PUBLIC": job / "public"}),
                        patch.object(Path, "mkdir", side_effect=media_started),
                        self.assertRaisesRegex(RuntimeError, "stop before media"),
                    ):
                        worker["main"]()
                    episode = server.file_json(job / "episode.json")
                self.assertEqual((episode["width"], episode["height"], episode["fps"]), (1080, 1920, 30))
                self.assertEqual(lines, [shot["line"] for shot in episode["shots"]])
                self.assertTrue(all("source" not in shot for shot in episode["shots"]))
                motion = server.file_json(job / "motion.json")["shots"]
                deps.require_subject_motion(deps.motion_coverage(motion))

    def test_review_unavailable_preserves_draft_but_explicit_rejection_blocks(self):
        with TemporaryDirectory() as path:
            job = Path(path)
            settings = server.settings({"topic": "How does a river move sediment?"})
            raw = make_plan(settings["topic"], river())
            fake = Mock()
            fake.generate.side_effect = [raw, cloud.CloudError("Fixture review unavailable")]
            with patch.object(story, "Cloud", return_value=fake):
                plan = story.run(settings, job, deps)
            self.assertEqual(plan["editorial_review"]["status"], "unreviewed")
            self.assertTrue((job / "editorial-draft.json").is_file())
            fake.generate.side_effect = [raw, {"publishable": False, "reason": "Central explanation is false"}]
            with patch.object(story, "Cloud", return_value=fake), self.assertRaisesRegex(ValueError, "blocked"):
                story.run(settings, job, deps)

    def test_technical_errors_do_not_gain_a_pass(self):
        settings = server.settings({"topic": "How does a river move sediment?"})
        raw = make_plan(settings["topic"], river())
        raw["scenes"][0]["motion"] = "imaginary-mode"
        with self.assertRaisesRegex(ValueError, "Unsupported animation"):
            story.normalize(raw, deps)
        with self.assertRaisesRegex(ValueError, "seven"):
            story.normalize({"title": settings["topic"], "scenes": []}, deps)
        raw["scenes"][0]["motion"] = "flow"
        raw["scenes"][1]["narration"] = "Too short."
        with self.assertRaises(deps.NarrationLengthError):
            story.preflight(story.normalize(raw, deps), settings, deps)
        with self.assertRaisesRegex(ValueError, "Subject motion"):
            no_motion = ["A still frame shows the shoreline at a quiet moment of the morning before anyone arrives."
                         f" Marker {i}." for i in range(7)]
            story.preflight(story.normalize(make_plan(settings["topic"], no_motion), deps), settings, deps)

    def test_two_live_shaped_fixture_responses_are_replayed_at_zero_budget(self):
        with TemporaryDirectory() as path:
            job = Path(path)
            settings = server.settings({"topic": "How does a river move sediment?"})
            raw = make_plan(settings["topic"], river())
            provider = cloud.Cloud(deps.write, job / "responses")
            bodies = [
                {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(raw)}}]},
                {"candidates": [{"finishReason": "STOP", "content": {"parts": [
                    {"text": json.dumps({"publishable": True, "reason": "", "plan": raw})}]}}]},
            ]
            transport = Mock()
            transport.open.side_effect = [BytesIO(json.dumps(item).encode()) for item in bodies]
            with (
                patch.object(story, "Cloud", return_value=provider),
                patch.object(cloud, "build_opener", return_value=transport),
                patch.object(cloud, "keychain", return_value="fixture-key"),
                patch.dict(deps.os.environ, {"FACTORY_GROQ_DAILY_REQUESTS": "1", "FACTORY_GEMINI_DAILY_REQUESTS": "1"}),
            ):
                expected = story.run(settings, job, deps)
            ledger = job / "responses" / "usage.json"
            before = ledger.read_bytes()
            with (
                patch.object(story, "Cloud", return_value=cloud.Cloud(deps.write, job / "responses")),
                patch.dict(deps.os.environ, {"FACTORY_GROQ_DAILY_REQUESTS": "0", "FACTORY_GEMINI_DAILY_REQUESTS": "0"}),
            ):
                self.assertEqual(story.run(settings, job, deps), expected)
            self.assertEqual(transport.open.call_count, 2)
            self.assertEqual(before, ledger.read_bytes())

    def test_default_and_explicit_strict_dispatch(self):
        with patch.dict(deps.os.environ, {}, clear=True):
            self.assertEqual(deps.intelligence_mode(), "production")
        with TemporaryDirectory() as path:
            job = Path(path)
            settings = server.settings({"topic": "How does a river move sediment?", "intelligence": "strict"})
            deps.write(job / "request.json", settings)
            with (
                patch.object(sys, "argv", ["intelligence.py", path]),
                patch.object(story, "run", side_effect=AssertionError("Production used for strict request")),
                patch("hybrid_story.run", return_value=({"scenes": []}, [])) as strict,
            ):
                deps.main()
            strict.assert_called_once()
            uncited = story.normalize(make_plan(settings["topic"], river()), deps)
            uncited.pop("story_version")
            with self.assertRaisesRegex(ValueError, "Invalid evidence source ID"):
                deps.validate(uncited, settings, [])
