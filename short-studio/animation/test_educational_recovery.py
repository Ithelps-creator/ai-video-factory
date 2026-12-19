"""Offline checks for the educational production route and sequential launcher."""
from email.message import Message
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "factory"))
import intelligence
import research_engine
from research_web import WebDiscovery
from tools import educational_acceptance as acceptance


class EducationalRecoveryTests(TestCase):
    def test_route_ordinary_questions_and_explicit_hypotheticals(self):
        self.assertTrue(intelligence.educational_topic("How do rivers form deltas?"))
        self.assertTrue(intelligence.educational_topic("The history of timekeeping"))
        self.assertFalse(intelligence.educational_topic("What happens if the Moon vanishes?"))
        self.assertFalse(intelligence.educational_topic("What if the Moon vanished?"))
        self.assertFalse(intelligence.educational_topic("Railway switches", "Imagine if no switch could move"))

    def test_title_stays_essential_after_bounded_output_repair(self):
        model = Mock(side_effect=[{"domain": "rail"}, {
            "domain": "physical", "queries": ["railroad turnout switch points", "railway track switching"],
            "evidence_type": "mechanism", "geography": "Europe", "corroborate": False,
        }])
        with patch.object(intelligence, "qwen_json", model):
            plan = research_engine.educational_plan("How do railway switches work?", Path("."), intelligence)
        self.assertEqual(model.call_count, 2)
        self.assertFalse(plan["hypothetical"])
        self.assertEqual(len(plan["concepts"]), 1)
        self.assertEqual(plan["concepts"][0]["question"], "How do railway switches work?")
        self.assertTrue(plan["concepts"][0]["essential"])
        self.assertEqual(plan["concepts"][0]["geography"], "")

    def test_educational_run_requires_evidence_without_accessing_tavily(self):
        title = "How do railway switches work?"
        plan = {"interpretation": title, "concepts": [{
            "question": title, "essential": True, "queries": ["railway switch points"],
        }]}
        with (
            TemporaryDirectory() as path,
            patch.object(research_engine, "educational_plan", return_value=plan),
            patch.object(research_engine, "Tavily", side_effect=AssertionError("Tavily initialized")),
            patch.object(research_engine, "credential", side_effect=AssertionError("Keychain accessed")),
            patch.object(research_engine, "retrieve", return_value=[]) as retrieve,
            patch.object(intelligence, "research_rank", return_value={}),
            patch.object(intelligence, "qwen_json", return_value={"C1": "railroad turnout track routing"}),
        ):
            work = Path(path)
            with self.assertRaisesRegex(research_engine.UnresolvedEvidence, "railway switches"):
                research_engine.run(title, work, intelligence, cache_first=work,
                                    foundations_only=True, educational=True)
            self.assertEqual(retrieve.call_count, 2)
            self.assertTrue(all(call.args[3] is None for call in retrieve.call_args_list))

    def test_wikipedia_references_are_discovery_metadata_only(self):
        with TemporaryDirectory() as directory:
            web = WebDiscovery(Path(directory), Mock(), intelligence.write)
            payloads = [
                (200, {}, json.dumps({"pages": [{"key": "Railroad switch"}]}).encode()),
                (200, Message(), b'<a class="external text" href="https://example.edu/book">Railway handbook</a>'
                 b'<a class="external text" href="https://unknown.invalid/opinion">Opinion</a>'),
            ]
            with (
                patch.object(web, "article_request", side_effect=payloads),
                patch.object(web, "extract", return_value=("https://example.edu/book", "Original article text.")) as extract,
            ):
                hits = web.reference_hits("railroad switch", research_engine.authoritative)
                self.assertEqual(hits, [{"url": "https://example.edu/book", "title": "Railway handbook"}])
                self.assertEqual(web.sources("railroad switch", hits=hits)[0]["text"], "Original article text.")
                extract.assert_called_once_with("https://example.edu/book")

    def test_launcher_uses_shared_worker_and_stops_at_first_failure(self):
        with TemporaryDirectory() as path:
            root = Path(path)
            server = acceptance.server
            with patch.object(server, "JOBS", root), patch.object(acceptance.shutil, "disk_usage",
                    return_value=Mock(free=20 * 1024**3)), patch.object(server, "start") as start:
                def fail(job, *, env, background):
                    self.assertEqual(env["FACTORY_TAVILY_MAX_REQUESTS"], "0")
                    self.assertFalse(background)
                    server.state(job, status="error", error="Fixture evidence unavailable")
                    return Mock(wait=Mock(return_value=1))
                start.side_effect = fail
                manifest = root / "manifest.json"
                self.assertEqual(acceptance.run(acceptance.TITLES, manifest, False), 1)
                start.assert_called_once()
                first = acceptance.TITLES[0]
                ids = server.file_json(manifest)
                self.assertEqual(list(ids), [first])
                self.assertEqual(server.file_json(root / ids[first] / "request.json"),
                                 server.settings({"topic": first}))
