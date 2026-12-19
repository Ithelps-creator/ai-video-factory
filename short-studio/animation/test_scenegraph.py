"""Offline scene compiler, rendered motion and transport regressions."""
from copy import deepcopy
from io import BytesIO
from math import dist
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT.parent / "factory")]
import cloud_intelligence as cloud
import intelligence
import scene_director as director
import scene_raster as raster


def fixture(name):
    return json.loads((ROOT / "fixtures" / (name + ".json")).read_text())


class SceneGraphTests(TestCase):
    def test_approved_tidal_geometry_and_incomplete_original(self):
        result = raster.node({"scenes": [fixture("tidal-approved-v1")]})[0]
        self.assertTrue(raster.visual_check(result)["passed"])
        with self.assertRaisesRegex(ValueError, "Invalid rect"):
            raster.node({"scenes": [fixture("tidal-invalid-v1")]})

    def test_missing_geometry_invalid_gradient_and_invalid_keyframes(self):
        raw = fixture("fragmentation-v2")
        for mutation, reason in (
            (lambda x: x["nodes"][0].update(geom=[300]), "needs both width and height"),
            (lambda x: x["background"].update(stops=[{"offset": 1, "color": "#abc"}]), "Invalid gradient"),
            (lambda x: x["nodes"][1]["keys"].update(x=[[0, 137], [0, 138], [1, 50]]), "Invalid keyframe"),
            (lambda x: x["nodes"][1]["keys"].update(x=[[0, 137], [1, 50, 99]]), "Invalid keyframe"),
        ):
            with self.subTest(reason=reason):
                changed = deepcopy(raw)
                mutation(changed)
                with self.assertRaisesRegex(ValueError, reason):
                    raster.node({"scenes": [changed]})

    def test_hierarchy_joint_motion_and_missing_link_endpoint(self):
        raw = fixture("linked-slider-v2")
        scene = raster.node({"scenes": [raw]})[0]
        a, b = raster.node({"scene": scene, "clocks": [0, .25]})
        self.assertNotEqual(a["pin"]["m"], b["pin"]["m"])
        self.assertEqual(a["stand"]["m"], b["stand"]["m"])
        for pose in (a, b):
            self.assertAlmostEqual(dist(pose["pin"]["m"][4:], pose["sled"]["m"][4:]), 187)
            self.assertEqual(pose["sled"]["m"][5], 500)
        invalid = deepcopy(raw)
        invalid["constraints"][0]["length"] = 20
        with self.assertRaisesRegex(ValueError, "cannot reach"):
            raster.node({"scenes": [invalid]})
        raw["links"][0]["to"]["id"] = "absent"
        with self.assertRaisesRegex(ValueError, "Invalid anchor"):
            raster.node({"scenes": [raw]})

    def test_actual_pixels_reject_an_offscreen_or_occluded_subject(self):
        for location, occlude in (([3400, 3400], False), ([270, 430], True)):
            raw = {"name": "Visible subject control", "duration": 3, "version": 2, "background": "#212b41",
                   "subjects": ["item"], "nodes": [
                       {"id": "item", "kind": "r", "geom": [124, 78], "color": "#dafaee", "at": location,
                        "keys": {"y": [[0, location[1]], [1, location[1]+100]]}},
                   ]}
            visible = deepcopy(raw)
            visible["nodes"][0].update(at=[270, 430], keys={"y": [[0,430], [1,530]]})
            self.assertTrue(raster.visual_check(raster.node({"scenes": [visible]})[0])["passed"])
            if occlude:
                raw["nodes"].append({"id": "cover", "kind": "r", "geom": [320,340],
                                     "at": [270,490], "color": "#30384d"})
            self.assertFalse(raster.visual_check(raster.node({"scenes": [raw]})[0])["passed"])

    def test_decorative_motion_does_not_qualify(self):
        raw = fixture("fragmentation-v2")
        raw["subjects"] = ["pedestal"]
        with self.assertRaisesRegex(ValueError, "No painted focal subject"):
            raster.node({"scenes": [raw]})

    def test_book_continuity_and_missing_scene(self):
        first = fixture("fragmentation-v2")
        first["index"] = 1
        second = deepcopy(first)
        second.update(index=2, carry=["right"])
        with self.assertRaisesRegex(ValueError, "Discontinuous"):
            director.compile_book({"scenes": [first, second]}, 2)
        with self.assertRaisesRegex(ValueError, "exactly 2"):
            director.compile_book({"scenes": [first]}, 2)
        second["nodes"][2]["keys"]["x"][0][1] = 327
        second["nodes"][2]["keys"]["a"][0][1] = 13
        self.assertEqual(len(director.compile_book({"scenes": [first, second]}, 2)), 2)

    def test_native_schema_and_raw_response_survive_output_token_exhaustion(self):
        with TemporaryDirectory() as path:
            root = Path(path)
            raw = json.dumps({"candidates": [{"finishReason": "MAX_TOKENS",
                 "content": {"parts": [{"text": '{"scenes":['}]}}],
                 "usageMetadata": {"totalTokenCount": 42}}).encode()
            transport = Mock()
            transport.open.return_value = BytesIO(raw)
            adapter = cloud.Cloud(intelligence.write, root / "ledger")
            file = root / "capture.json"
            with (
                patch.object(cloud, "build_opener", return_value=transport),
                patch.object(cloud, "keychain", return_value="fixture-key"),
                patch.dict(cloud.os.environ, {"FACTORY_GEMINI_DAILY_REQUESTS": "1"}),
                self.assertRaisesRegex(cloud.CloudError, "MAX_TOKENS"),
            ):
                adapter.generate(cloud.GEMINI, "motion fixture", "Make scene", {}, director.schema(1), 5500, Mock(),
                                 attempts=1, native_schema=True, capture=file)
            self.assertEqual(file.read_bytes(), raw)
            self.assertEqual(transport.open.call_count, 1)
            body = json.loads(transport.open.call_args.args[0].data)
            self.assertIn("responseJsonSchema", body["generationConfig"])
            ledger = json.loads((root / "ledger" / "usage.json").read_text())
            row = next(iter(ledger.values()))["gemini"]["attempts"][0]
            self.assertEqual((row["finish_reason"], row["usage"]["total"]), ("MAX_TOKENS", 42))

    def test_approved_narration_cue_flows_into_plate_contract(self):
        with TemporaryDirectory() as path:
            root = Path(path)
            raw = fixture("fragmentation-v2")
            raw["cue"] = "splits"
            scene = raster.node({"scenes": [raw]})[0]
            timeline = {"fps": 30, "shots": [{"id": "scene-01", "startMs": 1000, "endMs": 3000,
                        "words": [{"text": "splits", "startMs": 1600}],
                        "animation": {"background": "procedural", "sceneGraph": scene, "blendMs": 0}}]}
            raster.attach(timeline, root, root / "timeline.json", root / "motion.json")
            saved = json.loads((root / "timeline.json").read_text())["shots"][0]
            self.assertNotIn("sceneGraph", saved["animation"])
            self.assertEqual(saved["words"], timeline["shots"][0]["words"])
            self.assertTrue((root / saved["animation"]["plate"]).is_file())
            self.assertEqual(json.loads((root / "motion.json").read_text())["scene-01"]["cue_progress"], .3)

    def test_worker_keeps_graph_plates_separate_from_the_script_and_sound(self):
        import runpy
        from retime import bind_sequence_cues
        from server import settings

        with TemporaryDirectory() as path, patch.object(sys, "argv", ["worker.py", path]):
            root = Path(path)
            worker = runpy.run_path(str(ROOT.parent / "factory" / "worker.py"))
            config = settings({"topic": "Overview of linked crank mechanisms"})
            scene = raster.node({"scenes": [fixture("linked-slider-v2")]})[0]
            lines = [f"Here is view {i+1} of the linkage as it carries rotary movement through the anchored rod."
                     for i in range(7)]
            plan = {"title": config["topic"], "story_version": intelligence.ENTERTAINMENT_VERSION,
                    "scenes": [{"narration": line, "image": "Clean side view of the mechanism on a dark ground",
                                "label": "Linkage", "motion": "flow"} for line in lines]}
            episode = worker["materialize"](config, [], plan, {}, [scene] * 7)
            directions = json.loads((root / "motion.json").read_text())["shots"]
            self.assertEqual([s["line"] for s in episode["shots"]], lines)
            self.assertEqual((episode["width"], episode["height"], episode["fps"]), (1080, 1920, 30))
            self.assertTrue(episode["soundCues"])
            shot = {"id": "scene-01", "startMs": 0, "endMs": 3000,
                    "words": [{"text": "linkage", "startMs": 1200}]}
            bind_sequence_cues([shot], directions, 30)
            self.assertEqual(shot["animation"]["sceneGraph"]["active"], ["shaft", "sled"])
            self.assertEqual(shot["words"][0]["startMs"], 1200)

    def test_acceptance_marker_prevents_a_second_billable_attempt(self):
        with TemporaryDirectory() as path:
            root = Path(path)
            capture = root / "provider.json"
            marker = root / "attempt"
            raw = json.dumps({"candidates": [{"finishReason": "MAX_TOKENS"}],
                              "usageMetadata": {"totalTokenCount": 19}}).encode()
            transport = Mock()
            transport.open.return_value = BytesIO(raw)
            with (
                patch.object(cloud, "keychain", return_value="fixture-key"),
                patch.object(cloud, "build_opener", return_value=transport),
                patch.dict(cloud.os.environ, {"FACTORY_GEMINI_DAILY_REQUESTS": "2"}),
            ):
                client = cloud.Cloud(intelligence.write, root)
                with self.assertRaisesRegex(cloud.CloudError, "MAX_TOKENS"):
                    client.generate(cloud.GEMINI, "fixture", "test", {}, director.schema(1), 100, Mock(),
                                    attempts=1, capture=capture, once=marker)
                self.assertEqual(capture.read_bytes(), raw)
                with self.assertRaisesRegex(cloud.CloudError, "already reserved"):
                    client.generate(cloud.GEMINI, "fixture", "test", {}, director.schema(1), 100, Mock(),
                                    attempts=1, capture=root/"never.json", once=marker)
            self.assertEqual(transport.open.call_count, 1)
