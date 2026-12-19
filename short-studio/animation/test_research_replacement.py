"""Offline regressions without API credits or heavy model execution."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "factory"))
import intelligence
import research_engine as engine
from research_tavily import SearchStopped, Tavily


class ReplacementTests(TestCase):
    def test_heldout_deterministic_rejections_and_positive_eligibility(self):
        cases = json.loads((Path(__file__).with_name("research-nli-holdout.json")).read_text())
        by_name = {c["name"]: engine.verify_shape(c["concept"], c["source"], c["claim"]) for c in cases}
        for case in cases:
            if case["expected"]:
                self.assertIsNone(by_name[case["name"]], case["name"])
        for name in ("archived-monocot", "archived-labor", "archived-nasa-animation",
                     "archived-ice-spike", "historic-date", "physical-condition", "geography",
                     "unit", "compound", "signed-value"):
            self.assertIsNotNone(by_name[name], name)

    def test_nli_scores_are_required_and_threshold_is_fixed(self):
        item = {"source": {"title": "Flow measurements", "url": "https://example.edu/flow",
                           "text": "A wider passage reduces flow speed at a constant volume flux."},
                "claim": "At a constant volume flux, widening the passage slows the stream.",
                "concept": {"question": "How does passage width affect stream speed?"}}
        for score, accepted in ((.8999, False), (.90, True)):
            observed = []

            def worker(pairs):
                observed.extend(pairs)
                return {"scores": [{"entailment": score, "contradiction": 0, "neutral": 1-score}]}

            results, _ = engine.verified_proposals([item], worker=worker)
            self.assertEqual(results[0]["accepted"], accepted)
            self.assertEqual(observed[0]["passage"], item["source"]["text"])

    def test_missing_credentials_stop_before_planning_or_fallback(self):
        with (TemporaryDirectory() as tmp,
              patch.object(engine, "credential", side_effect=SearchStopped("Keychain unavailable")),
              patch.object(intelligence, "qwen_json") as planner,
              patch.object(engine, "Tavily") as tavily):
            with self.assertRaisesRegex(SearchStopped, "Keychain"):
                engine.run("An unfamiliar documentary topic", Path(tmp), intelligence)
            planner.assert_not_called()
            tavily.return_value.search.assert_not_called()

    def test_basic_budget_cache_and_quota_are_persistent(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            reports = []
            provider = Tavily(intelligence.write, lambda e, **kw: reports.append((e, kw)), directory)
            provider.limit = 2
            with (patch("research_tavily.credential", return_value="tvly-fixture"),
                  patch("research_tavily.build_opener") as opener):
                response = opener.return_value.open.return_value.__enter__.return_value
                response.read.return_value = b'{"results":[{"title":"A source","url":"https://sample.edu","content":"discard this"}]}'
                self.assertEqual(provider.search("Bridge corrosion")[0]["title"], "A source")
                result = Tavily(intelligence.write, lambda *a, **k: None, directory).search("bridge  CORROSION")
                self.assertNotIn("content", result[0])
                request = opener.return_value.open.call_args.args[0]
                payload = json.loads(request.data)
                self.assertEqual(payload["search_depth"], "basic")
                self.assertFalse(payload["auto_parameters"])
                self.assertFalse(payload["include_raw_content"])
                opener.return_value.open.side_effect = HTTPError("https://api.tavily.com/search", 429, "rate", {}, None)
                with self.assertRaisesRegex(SearchStopped, "429"):
                    provider.search("steel coating performance")
                with self.assertRaisesRegex(SearchStopped, "paused"):
                    provider.search("bridge bearing lubrication")
                self.assertEqual(opener.return_value.open.call_count, 2)
            self.assertEqual(json.loads((directory / "usage.json").read_text())["basic_attempts"], 2)

    def test_offline_concept_resumes_after_coverage_interruption_without_credentials(self):
        concept = {"question": "How do glaciers erode bedrock?", "essential": True,
                   "queries": ["glacier bedrock erosion mechanism"]}
        brief = {"hypothetical": False, "ambiguities": [], "concepts": [concept]}
        meta = {"C1": {"domain": "earth", "evidence_type": "proportion",
                       "geography": "Canada", "corroborate": False}}
        row = {"title": "Glacial erosion", "url": "https://example.edu/glaciers", "provider": "tavily",
               "text": "Glaciers erode rock by dragging embedded debris over their beds."}
        claim = "Debris carried by glaciers can wear away underlying rock."
        original = engine.verified_proposals
        with (TemporaryDirectory() as tmp, patch.object(engine, "credential") as key,
              patch.object(engine, "Tavily") as tavily,
              patch.object(engine, "retrieve") as network,
              patch.object(engine, "archived_candidates", return_value=[row]),
              patch.object(intelligence, "qwen_json", side_effect=[
                  brief, meta, {"C1": [{"claim": claim, "id": 1}]}, KeyboardInterrupt(),
                  {"C1": {"answered": True, "why": "Direct cause"}}]) as model,
              patch.object(intelligence, "research_rank", return_value={"C1": [{**row, "id": 1}]}),
              patch.object(engine, "verified_proposals", side_effect=lambda rows: original(
                  rows, worker=lambda pairs: {"scores": [{"entailment": .98}]})) as verifier):
            directory = Path(tmp)
            title = "How do glaciers erode bedrock?"
            with self.assertRaises(KeyboardInterrupt):
                engine.run(title, directory, intelligence, archive=directory)
            state = json.loads((directory / "research-state-v6.json").read_text())
            self.assertEqual(state["facts"][0]["claim"], claim)
            package = engine.run(title, directory, intelligence, archive=directory)
            self.assertEqual(package["retrieval_mode"], "archived_only")
            self.assertEqual(package["scenario"]["concepts"][0]["evidence_type"], "mechanism")
            self.assertEqual(package["scenario"]["concepts"][0]["geography"], "")
            self.assertEqual(engine.downstream_sources(package)[0]["claim_id"], "F1")
            self.assertEqual(verifier.call_count, 1)
            self.assertEqual(model.call_count, 5)
            self.assertTrue(model.call_args_list[0].kwargs["model"].name.startswith("Qwen3.5"))
            key.assert_not_called()
            tavily.assert_not_called()
            network.assert_not_called()

    def test_decomposition_rejects_speculation_and_redundancy(self):
        first = {"question": "How does ice insulate lake water?", "essential": True,
                 "queries": ["surface ice lake insulation"]}
        engine.validate_decomposition({"concepts": [first]})
        with self.assertRaisesRegex(ValueError, "Redundant"):
            engine.validate_decomposition({"concepts": [first, {**first, "question": "How does lake ice insulate water?"}]})
        with self.assertRaisesRegex(ValueError, "speculative"):
            engine.validate_decomposition({"concepts": [{**first, "question": "What would happen if lake water froze?"}]})

    def test_numeric_observation_matches_question_and_only_justified_rounding(self):
        from evidence import observation_text
        observation = {"measure": "Population, female (% of total population)", "value": "50.2729",
                       "geography": "World", "geography_code": "WLD", "unit": "%", "year": "2024",
                       "denominator": "total population"}
        row = {"title": observation["measure"], "url": "https://data.worldbank.org/test",
               "text": observation_text(observation), "observation": observation, "id": 1}
        question = {"question": "What percentage of the world population is female?", "evidence_type": "proportion"}
        mismatched = {"question": "What percentage of workers are female worldwide?", "evidence_type": "proportion"}
        self.assertTrue(engine.observation_matches(question, row))
        self.assertFalse(engine.observation_matches(mismatched, row))
        self.assertFalse(engine.observation_matches({"question": "How does human reproduction work?",
                                                     "evidence_type": "mechanism"}, row))
        claim = "In 2024, women were approximately 50.27 percent of the total population worldwide."
        self.assertIsNone(engine.verify_shape(question, row, claim))
        self.assertIsNotNone(engine.verify_shape(question, row, claim.replace("50.27", "50.28")))
        self.assertIsNotNone(engine.verify_shape(question, row, claim.replace("approximately ", "")))
        self.assertIsNotNone(engine.verify_shape(question, row, claim.replace("2024", "2023")))
        with TemporaryDirectory() as tmp, patch.object(intelligence, "qwen_json") as model:
            proposals = engine.propose_claims({"C1": question}, {"C1": [row]}, Path(tmp), intelligence, 1)
            self.assertIn("50.2729", proposals["C1"][0]["claim"])
            self.assertIn("2024", proposals["C1"][0]["claim"])
            model.assert_not_called()

    def test_malformed_concept_generation_is_bounded_and_empty_is_valid(self):
        concept = {"question": "How do glaciers erode rock?"}
        row = {"id": 1, "title": "Glaciers", "url": "https://sample.edu/glaciers",
               "text": "Glaciers wear down bedrock as they move."}
        malformed = {"C1": [{"id": 17, "claim": "An invented finding."}]}
        with (TemporaryDirectory() as tmp, patch.object(intelligence, "qwen_json",
                                                        side_effect=[malformed, {"C1": []}]) as planner):
            self.assertEqual(engine.propose_claims({"C1": concept}, {"C1": [row]},
                                                   Path(tmp), intelligence, 1), {"C1": []})
            self.assertEqual(planner.call_count, 2)
        with (TemporaryDirectory() as tmp, patch.object(intelligence, "qwen_json",
                                                        side_effect=[malformed, malformed]) as planner):
            self.assertEqual(engine.propose_claims({"C1": concept}, {"C1": [row]},
                                                   Path(tmp), intelligence, 1), {"C1": None})
            self.assertEqual(planner.call_count, 2)


    def test_local_budget_exhaustion_uses_free_providers_but_auth_failure_propagates(self):
        from unittest.mock import Mock
        from research_tavily import SearchBudgetExhausted
        tavily = Mock()
        web = Mock()
        web.sources.return_value = [{"title": "Urban drainage", "url": "https://example.edu/runoff",
                                      "text": "Vegetation slows runoff and reduces peak flows."}]
        c = {"question": "How does vegetation influence runoff?", "domain": "general",
             "evidence_type": "mechanism"}
        def quiet(event, **fields):
            pass
        with patch.object(intelligence, "crossref_background", return_value=[]) as academic:
            tavily.search.side_effect = SearchBudgetExhausted("local cap reached")
            rows = engine.retrieve(c, "vegetation runoff", "", tavily, web, intelligence, quiet, set())
            self.assertEqual(rows[0]["provider"], "free-web")
            self.assertTrue(academic.called)
            web.sources.reset_mock()
            academic.reset_mock()
            tavily.search.side_effect = SearchStopped("Tavily basic search budget exhausted")
            with self.assertRaises(SearchStopped):
                engine.retrieve(c, "vegetation runoff", "", tavily, web, intelligence, quiet, set())
            web.sources.assert_not_called()
            academic.assert_not_called()

    def test_condition_in_unrelated_sentence_uses_standalone_support(self):
        passage = ("Sealed glass bottles trap air above their liquid contents. "
                   "If the thermometer is exposed to direct sunlight, its reading may rise.")
        source = {"title": "Lab equipment", "url": "https://example.edu/containers", "text": passage}
        concept = {"question": "What is above the liquid in sealed glass bottles?"}
        claim = "Sealed glass bottles hold trapped air over their liquid contents."
        self.assertIsNone(engine.verify_shape(concept, source, claim))
        observed = []

        def worker(pairs):
            observed.extend(pairs)
            return {"scores": [{"entailment": .98}]}

        rows, _ = engine.verified_proposals([{"source": source, "concept": concept, "claim": claim}], worker)
        self.assertTrue(rows[0]["accepted"])
        self.assertEqual(rows[0]["source"]["full_passage"], passage)
        self.assertNotIn("thermometer", observed[0]["passage"])

    def test_material_condition_and_historical_assumption_remain_binding(self):
        concept = {"question": "How do the measurements change?"}
        source = {"title": "Measurements", "url": "https://example.edu/measure", "text":
                  "A sealed vessel's pressure increases only when the temperature rises at constant volume. "
                  "The apparatus was mounted in the classroom."}
        reason = engine.verify_shape(concept, source, "A sealed vessel's pressure increases at any temperature.")
        self.assertIn("source condition", reason)
        source["text"] = ("Three assumptions were made about the experimental apparatus. "
                          "Copper contacts produce a negligible resistance at room temperature.")
        reason = engine.verify_shape(concept, source, "Copper contacts have negligible resistance at room temperature.")
        self.assertIn("source assumption", reason)
