"""Offline contracts for the hybrid worker, budgets and provider wire format."""
from email.message import Message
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
import hybrid_story as hybrid
import intelligence as deps


def fixture_body(output, reasoning=6):
    return {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(output)}}],
            "usage": {"prompt_tokens": 21, "completion_tokens": 14, "total_tokens": 35,
                      "completion_tokens_details": {"reasoning_tokens": reasoning}}}


class CloudTests(TestCase):
    def setUp(self):
        budget = patch.dict(cloud.os.environ, {"FACTORY_GROQ_DAILY_REQUESTS": "12",
                                              "FACTORY_GEMINI_DAILY_REQUESTS": "12"})
        budget.start()
        self.addCleanup(budget.stop)

    def test_groq_transport_caches_without_keychain_and_tracks_reasoning(self):
        with TemporaryDirectory() as path:
            root = Path(path)
            provider = cloud.Cloud(deps.write, root)
            response = BytesIO(json.dumps(fixture_body({"ok": True})).encode())
            with (
                patch.object(cloud, "keychain", return_value="fixture-private-secret") as key,
                patch.object(cloud, "build_opener", return_value=Mock(open=Mock(return_value=response))) as opener,
            ):
                call = (cloud.GROQ, "fixture", "Make JSON", {}, {}, 100, Mock())
                self.assertEqual(provider.generate(*call), {"ok": True})
                self.assertEqual(cloud.Cloud(deps.write, root).generate(*call), {"ok": True})
                self.assertEqual(key.call_count, 1)
                request = opener.return_value.open.call_args.args[0]
                self.assertEqual(request.get_header("User-agent"), "AI-Video-Factory/1.0")
                self.assertEqual(request.get_header("Authorization"), "Bearer fixture-private-secret")
                self.assertNotIn("tools", json.loads(request.data))
            ledger = json.loads((root / "usage.json").read_text())
            row = next(iter(ledger.values()))["groq"]["attempts"][0]
            self.assertEqual(row["usage"]["reasoning"], 6)
            self.assertEqual(row["charged_for_limit"], 35)
            self.assertNotIn("fixture-private-secret", (root / "usage.json").read_text())

    def test_gemini_contract(self):
        body = cloud.request_body(cloud.GEMINI, "prompt", 4800)
        self.assertEqual(body["generationConfig"]["thinkingConfig"], {"thinkingLevel": "low"})
        result = {"candidates": [{"finishReason": "STOP", "content": {"parts": [
            {"thought": True, "text": "hidden"}, {"text": '{"ok":true}'}
        ]}}], "usageMetadata": {"thoughtsTokenCount": 15, "totalTokenCount": 27}}
        self.assertEqual(cloud.answer("gemini", result), {"ok": True})
        self.assertEqual(cloud.usage("gemini", result)["reasoning"], 15)

    def test_daily_budget_stops_before_credentials(self):
        with TemporaryDirectory() as path, patch.dict(cloud.os.environ, {"FACTORY_GROQ_DAILY_REQUESTS": "0"}):
            with patch.object(cloud, "keychain", side_effect=AssertionError("keychain accessed")):
                with self.assertRaisesRegex(cloud.CloudError, "budget exhausted"):
                    cloud.Cloud(deps.write, Path(path)).generate(cloud.GROQ, "fixture", "", {}, {}, 100, Mock())

    def test_provider_quota_and_malformed_outputs_are_bounded_and_redacted(self):
        with TemporaryDirectory() as path:
            root = Path(path)
            headers = Message()
            headers["Retry-After"] = "300"
            error = HTTPError("https://example.invalid/key", 429, "fixture-private-secret", headers, None)
            with (
                patch.object(cloud, "keychain", return_value="fixture-private-secret"),
                patch.object(cloud, "build_opener", return_value=Mock(open=Mock(side_effect=error))) as opener,
            ):
                with self.assertRaisesRegex(cloud.CloudError, "HTTP 429") as caught:
                    cloud.Cloud(deps.write, root).generate(cloud.GROQ, "fixture", "", {}, {}, 100, Mock())
                self.assertNotIn("fixture-private-secret", str(caught.exception))
                self.assertEqual(opener.return_value.open.call_count, 1)
            with (
                patch.object(cloud, "keychain", return_value="fixture-private-secret"),
                patch.object(cloud.time, "sleep"),
                patch.object(cloud, "build_opener", return_value=Mock(open=Mock(
                    side_effect=lambda *a, **kw: BytesIO(b"{}")))) as opener,
            ):
                with self.assertRaisesRegex(cloud.CloudError, "malformed or incomplete"):
                    cloud.Cloud(deps.write, root).generate(cloud.GEMINI, "fixture", "", {}, {}, 100, Mock())
                self.assertEqual(opener.return_value.open.call_count, 1)


class HybridTests(TestCase):
    def setUp(self):
        budget = patch.dict(cloud.os.environ, {"FACTORY_GROQ_DAILY_REQUESTS": "12",
                                              "FACTORY_GEMINI_DAILY_REQUESTS": "12"})
        budget.start()
        self.addCleanup(budget.stop)

    def test_normal_production_dispatches_hybrid_before_local_model_checks(self):
        with TemporaryDirectory() as path:
            job = Path(path)
            deps.write(job / "request.json", {"topic": "How do pennants flutter?"})
            with (
                patch.object(sys, "argv", ["intelligence.py", path]),
                patch.dict(deps.os.environ, {"FACTORY_INTELLIGENCE": "hybrid"}),
                patch.object(hybrid, "run", return_value=({"scenes": []}, [{"id": 1}])) as generate,
            ):
                deps.main()
            generate.assert_called_once()
            self.assertEqual(json.loads((job / "research.json").read_text()), [{"id": 1}])

    def test_conditional_dependencies_and_missing_central_claim_are_rejected(self):
        row = {"essential": True, "question": "What would happen to the light?",
               "queries": ["reflection direction"], "domain": "physical", "geography": "",
               "corroborate": False, "evidence_type": "mechanism"}
        with self.assertRaisesRegex(ValueError, "factual questions"):
            hybrid.dependencies({"dependencies": [row]})
        with self.assertRaisesRegex(ValueError, "essential dependency"):
            hybrid.dependencies({"dependencies": [dict(row, essential=False,
                                                       question="How does a mirror reflect light?")]})

    def test_draft_then_retrieval_then_review_and_bounded_repair(self):
        with TemporaryDirectory() as path:
            job = Path(path)
            setting = {"topic": "How do pennants flutter?", "instructions": "", "style": "cinematic", "duration": 50}
            draft = {"angle": "Follow one ripple.", "draft": ["Unverified beat."] * 7,
                     "assumptions": [], "dependencies": [{
                         "essential": True, "question": "How does moving air interact with flexible fabric?",
                         "queries": ["airflow flexible fabric"], "domain": "physical", "geography": "",
                         "corroborate": False, "evidence_type": "mechanism"}]}
            row = {"concept_id": "C1", "title": "Fixture", "url": "https://example.edu/fabric",
                   "text": "Fixture evidence used by fakes only."}
            calls = []
            provider = Mock()
            reviewed = {"inferences": [], "story": {"scenes": []}}

            def generate(model, stage, instruction, data, schema, tokens, validate):
                calls.append(stage)
                if model == cloud.GROQ:
                    return {"pass": True, "reason": ""} if stage == "final spoken accuracy" else draft
                self.assertEqual(data["sources"]["C1-S1"]["text"], row["text"])
                return reviewed

            def retrieve(*args, **kwargs):
                calls.append("research expanded" if kwargs.get("live") else "research")
                return {"C1-S1": row}

            provider.generate.side_effect = generate
            facts = [{"claim_id": "F1", "claim": "Fixture fact", "source": row, "nli": {"entailment": 1}}]
            plan = {"scenes": [{"statements": []}]}
            with (
                patch.object(hybrid, "Cloud", return_value=provider),
                patch.object(hybrid, "evidence", side_effect=retrieve),
                patch.object(hybrid, "check_review", side_effect=[
                    (None, {"facts": []}, {"C1": "Missing support"}), (plan, {"facts": facts}, {}),
                ]),
            ):
                self.assertEqual(hybrid.run(setting, job, deps)[0], plan)
            self.assertEqual(calls, ["writing and research targets", "research", "editorial review",
                                     "research expanded", "targeted editorial repair", "final spoken accuracy"])

    def test_schema_allows_optional_fields_but_checks_nested_values(self):
        schema = {"type": "object", "additionalProperties": False, "properties": {
            "items": {"type": "array", "items": {"type": "boolean"}}}}
        hybrid.validate_schema({}, schema)
        hybrid.validate_schema({"items": [True]}, schema)
        for value in ({"items": ["yes"]}, {"extra": []}):
            with self.assertRaises(ValueError):
                hybrid.validate_schema(value, schema)

    def test_zero_request_cache_hit_never_accesses_transport_or_keychain(self):
        with TemporaryDirectory() as path:
            root = Path(path)
            provider = cloud.Cloud(deps.write, root)
            call = (cloud.GROQ, "fixture", "Make JSON", {}, {}, 100, Mock())
            with (
                patch.dict(cloud.os.environ, {"FACTORY_GROQ_DAILY_REQUESTS": "2"}),
                patch.object(cloud, "keychain", return_value="synthetic-key"),
                patch.object(cloud, "build_opener", return_value=Mock(open=Mock(
                    return_value=BytesIO(json.dumps(fixture_body({"ok": True})).encode())))),
            ):
                provider.generate(*call)
            before = (root / "usage.json").read_bytes()
            with (
                patch.dict(cloud.os.environ, {"FACTORY_GROQ_DAILY_REQUESTS": "0"}),
                patch.object(cloud, "keychain", side_effect=AssertionError("credential access")),
                patch.object(cloud, "build_opener", side_effect=AssertionError("network")),
            ):
                self.assertEqual(provider.generate(*call), {"ok": True})
                with self.assertRaises(cloud.CloudCacheMiss):
                    provider.generate(*call[:2], "Different request", *call[3:])
            self.assertEqual(before, (root / "usage.json").read_bytes())

    def test_optional_clause_can_be_dropped_but_essential_does_not_disappear(self):
        good = {"text": "This verified statement supplies enough words to retain the complete beat.",
                "kind": "FACT", "refs": ["F3"]}
        bad = {"text": "An unsupported claim.", "kind": "FACT", "refs": ["F2"]}
        draft = {"scenes": [{"clauses": [good, bad]}]}
        fact = {"accepted": False, "concept_id": "C2", "concept": {"essential": False}}
        fixed = hybrid.repair_clauses(draft, {("1", 1): "unsupported"}, {"F2": fact}, deps)
        self.assertEqual(fixed["scenes"][0]["clauses"], [good])
        fact["concept"]["essential"] = True
        fixed = hybrid.repair_clauses(draft, {("1", 1): "unsupported"}, {"F2": fact}, deps)
        self.assertEqual(fixed, draft)
        concepts = {"C1": {"essential": True}, "C2": {"essential": True}}
        self.assertFalse(hybrid.central_concepts(concepts, "Why do bridges move?", False)["C2"]["essential"])
        self.assertTrue(hybrid.central_concepts(concepts, "Why and how do bridges move?", False)["C2"]["essential"])

    def test_invalid_intermediate_records_never_reach_source_consumers(self):
        plan, _, issues = hybrid.check_review({"story": {"scenes": [{}] * 7}}, {}, {}, {}, {}, Path("."), deps)
        self.assertIsNone(plan)
        self.assertIn("statement records", issues["plan"])

    def test_supported_fixture_passes_exact_worker_media_contract(self):
        import runpy
        import server
        import creative_story
        from research_engine import downstream_sources

        sentences = [
            "Air rises upward from the warm ground, as the surface transfers heat to the surrounding layer.",
            "Water flows toward the valley, through a shallow channel cut across the surrounding floodplain by erosion.",
            "Sediment falls downward through the column, once the turbulent water loses enough energy to suspend it.",
            "Particles drift sideways across the chamber, as the circulating current carries them away from the inlet.",
            "Wind moves across exposed ground, and lifts loose grains into the moving air above the surface.",
            "Water sinks downward through the gaps between grains, as the saturated sediment releases its trapped moisture.",
            "Air travels toward open spaces along the channel, under the broad arch beneath the stone bridge.",
        ]
        # Approved fixture propositions model a previously verified review. Motion and worker code are real.
        facts = [{"claim_id": f"F{i}", "concept_id": "C1", "claim": line, "accepted": True,
                  "nli": {"entailment": .99}, "source": {"url": f"https://example.edu/flow/{i}", "text": line}}
                 for i, line in enumerate(sentences, 1)]
        package = {"facts": facts, "scenario": {"concepts": [{"essential": True}],
                   "assumptions": [], "hypothetical": False}, "conditional_inferences": []}
        settings = server.settings({"topic": "How do particles and fluids move?"})
        draft = {"title": settings["topic"], "scenes": [
            {"clauses": [{"text": line, "kind": "FACT", "refs": [f"F{i}"]}],
             "image": "Wide framing showing the moving material in context", "motion": "flow", "label": "Material flow"}
            for i, line in enumerate(sentences, 1)]}
        plan, issues = creative_story.compile_and_check(draft, package, deps)
        self.assertEqual(issues, {})
        self.assertEqual([scene["source"] for scene in plan["scenes"]], list(range(1, 8)))
        with TemporaryDirectory() as path, patch.object(sys, "argv", ["worker.py", path]):
            root = Path(path)
            sources = downstream_sources(package)
            coverage = hybrid.production_preflight(plan, settings, sources, deps, root)
            worker = runpy.run_path(str(Path(deps.ROOT) / "worker.py"))
            episode = worker["materialize"](settings, sources, plan, {})
            self.assertEqual((episode["width"], episode["height"], episode["fps"]), (1080, 1920, 30))
            self.assertEqual([shot["line"] for shot in episode["shots"]], sentences)
            self.assertGreaterEqual(len(coverage["animated"]), 4)
            self.assertEqual(deps.motion_coverage(json.loads((root / "motion.json").read_text())["shots"]), coverage)
