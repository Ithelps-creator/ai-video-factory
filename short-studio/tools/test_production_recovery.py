"""Offline provider and compiler tests for recovery. All HTTP is mocked."""
import hashlib
from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "factory"))
import cloud_intelligence as cloud
import compact_scene
from intelligence import write
from scene_director import compile_book
from scenegraph_job import COMBINED_GUIDE, COMBINED_STAGE, combined_inputs, combined_result


class RecoveryTests(TestCase):
    def test_compact_schema_once_on_wire_and_full_http_400_diagnostic(self):
        settings = {"topic": "How a sewing machine locks stitches", "duration": 50}
        data, schema = combined_inputs(settings)
        prompt, body, wire = cloud.generation_body(cloud.GEMINI, COMBINED_STAGE, COMBINED_GUIDE,
                                                   data, schema, 3700, native_schema=True)
        self.assertNotIn("maxItems", prompt)
        self.assertEqual(body["generationConfig"]["responseJsonSchema"], schema)
        self.assertLess(len(wire), 4000)
        secret = "gsk_fixture_hidden_value"
        payload = {"error": {"code": 400, "status": "INVALID_ARGUMENT",
                              "message": "Schema test " + secret,
                              "details": [{"field": "generationConfig.responseJsonSchema"}]}}
        with TemporaryDirectory() as temp:
            path = Path(temp)
            delivery = Mock()
            delivery.open.side_effect = HTTPError("https://example.invalid", 400, "fixture",
                                                   {"x-request-id": "fake-123"},
                                                   BytesIO(json.dumps(payload).encode()))
            with (patch.object(cloud, "keychain", return_value=secret),
                  patch.object(cloud, "build_opener", return_value=delivery),
                  patch.dict(cloud.os.environ, {"FACTORY_GEMINI_DAILY_REQUESTS": "12"})):
                client = cloud.Cloud(write, path)
                def request():
                    client.generate(cloud.GEMINI, COMBINED_STAGE, COMBINED_GUIDE, data, schema,
                                    3700, lambda x: x, native_schema=True)
                with self.assertRaisesRegex(cloud.CloudError, "HTTP 400"):
                    request()
                with self.assertRaisesRegex(cloud.CloudError, "already rejected"):
                    request()
            self.assertEqual(delivery.open.call_count, 1)
            text = next(path.glob("http-*.json")).read_text()
            self.assertNotIn(secret, text)
            record = json.loads(text)
            self.assertEqual(record["response"]["error"]["code"], 400)
            self.assertEqual(record["response_headers"]["x-request-id"], "fake-123")
            self.assertEqual(record["schema_sha256"], hashlib.sha256(cloud.encode(schema).encode()).hexdigest())

    def test_unrelated_motion_contracts_and_missing_geometry(self):
        tracks = [
            ["B #213044 slider", "N slider r - 120 420 #eaae67 85 48", "K slider x 120 360"],
            ["B #201f38 fin", "N rig g - 200 395 -", "N fin p rig 0 0 #65b1ba 0 0 90 -28 24 56", "K fin a 0 60"],
            ["B #091930 orb", "N orb e - 245 310 #f0a184 33 24", "K orb y 310 520", "K orb sx 1 2"],
        ]
        for commands in tracks:
            scene = compile_book(compact_scene.expand({"scenes": [{"index": 1, "commands": commands}]}, historical=True), 1)[0]
            self.assertTrue(scene["active"])
        bad = {"scenes": [{"index": 1, "commands": ["B #151c26 part",
             "N part r - 270 420 #aeb466 80", "K part y 300 500"]}]}
        with self.assertRaisesRegex(ValueError, "both width and height"):
            compile_book(compact_scene.expand(bad, historical=True), 1)

    def test_typed_strokes_have_explicit_geometry_and_allow_a_calibrated_width(self):
        row = {"index": 0, "commands": ["P mark #e0b070"], "background": "#23273a",
               "subjects": ["subject"], "tracks": [{"id": "subject", "property": "y", "values": [180, 480]}],
               "nodes": [{"id": "subject", "kind": "l", "x": 220, "y": 180,
                          "paint": "@mark", "geometry": [-90, 0, 70, 40], "width": 8}]}
        compiled = compile_book(compact_scene.expand({"scenes": [row]}), 1)
        self.assertEqual(compiled[0]["nodes"][0]["width"], 8)
        self.assertEqual(compiled[0]["nodes"][0]["points"], [[-90, 0], [70, 40]])
        row["nodes"][0]["x"] = "@mark"
        with self.assertRaisesRegex(ValueError, "must be numbers"):
            compact_scene.expand({"scenes": [row]})

    def test_historical_line_notation_does_not_become_a_new_wire_format(self):
        row = {"index": 1, "commands": ["P mark #abcdef", "B #000000 bar",
                       "N bar l - @mark 4 10 20 30 40", "K bar x 80 300"]}
        compiled = compile_book(compact_scene.expand({"scenes":[row]}, historical=True), 1)
        self.assertEqual(compiled[0]["nodes"][0]["points"], [[10,20],[30,40]])
        with self.assertRaisesRegex(ValueError, "expected typed nodes"):
            compact_scene.expand({"scenes":[row]})

    def test_archived_typed_command_variant_preserves_subject_identity(self):
        row = {"index": 0, "commands": ["P metal #cbd5e1", "P steel #94a3b8", "P threadTop #ef4444",
                "P fabric #e2e8f0", "B #0f172a needle needleTip", "K needle y 220 380 220",
                "K threadPath y 220 380 220", "C downward piercing stroke"],
               "nodes": [{"geometry":[540,26],"id":"fabricBar","kind":"r","paint":"@fabric","x":0,"y":420},
                         {"geometry":[18,300],"id":"needle","kind":"r","paint":"@steel","x":261,"y":220},
                         {"geometry":[0,0,18,0,9,36],"id":"needleTip","kind":"p","paint":"@metal",
                          "parent":"needle","x":0,"y":300},
                         {"geometry":[9,-160,9,316],"id":"threadPath","kind":"l","paint":"@threadTop",
                          "parent":"needle","width":6,"x":0,"y":0}]}
        repairs = []
        canonical = compact_scene.expand({"scenes":[row]}, historical=True, repairs=repairs)
        shot = compile_book(canonical,1)[0]
        self.assertEqual(shot["subjects"], ["needle", "needleTip"])
        self.assertEqual(shot["index"],1)
        self.assertEqual(len(repairs),2)
        self.assertEqual(shot["nodes"][3]["parent"],"needle")
