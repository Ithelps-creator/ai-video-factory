"""Regression checks for grounding animated story beats in usable prose."""

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "factory"))

import intelligence


class GearPlanningTests(TestCase):
    def test_gear_draft_requires_evidence_for_both_driver_orders(self):
        settings = {"topic": "How gear ratios change speed and torque", "instructions": "",
                    "duration": 50, "speed": 1.15, "style": "cinematic", "language": "en-us"}
        text = (
            "Gears allow the transmission of rotation between contacting toothed wheels. "
            "The changes are proportional to the gear ratio, the ratio of the tooth counts. "
            "When a small gear drives a larger one, torque increases but rotational speed decreases. "
            "The opposite effect is obtained when a large gear drives a small one. "
            "A vehicle transmission can change sets of gears to allow a wide range of vehicle speeds. "
            "A gear can transmit linear motion to a rack, a straight bar with a row of compatible teeth. "
            "Gears can trade torque for rotational speed."
        )
        source = {"id": 1, "title": "Gear", "text": text, "url": "https://example.test/gear"}
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            plan = intelligence.draft_from_gear_evidence(settings, [source], directory)
            self.assertIsNotNone(plan)
            self.assertEqual(len(plan["scenes"]), 7)
            anchors = json.loads((directory / "gear-outline.json").read_text())
            for anchor in anchors:
                self.assertEqual(text[anchor["start"]:anchor["end"]], anchor["text"])
            self.assertTrue(anchors[3]["text"].startswith(anchors[2]["text"]))
            motion = json.loads((directory / "motion-review.json").read_text())
            self.assertEqual(motion["animated"], {"scene-01": "gear-pair", "scene-02": "gear-pair",
                                                  "scene-03": "gear-pair", "scene-04": "gear-pair",
                                                  "scene-06": "rack-and-pinion", "scene-07": "gear-pair"})
            for altered in (
                text.replace("The opposite effect is obtained", "Rotational speed decreases"),
                text.replace("decreases. The opposite", "decreases. A second pair turns. The opposite"),
                text.replace("When a small", "It is a myth that when a small"),
                text.replace("can transmit", "cannot transmit"),
                text.replace(" with a row of compatible teeth", ""),
            ):
                self.assertIsNone(intelligence.draft_from_gear_evidence(
                    settings, [{**source, "text": altered}], directory))


class PulleyPlanningTests(TestCase):
    def test_pulley_plan_requires_each_routing_and_both_travel_relations(self):
        settings = {"topic": "How do fixed and movable pulleys work?", "instructions": "", "duration": 50}
        fixed = (
            "Starting at left, we have a single pulley, with a mass hanger at either end of the string. "
            "This pulley is a fixed pulley; it hangs from the hook collar, and it does not move "
            "(besides rotation) during operation. As we pull, we lift the mass on the right by the "
            "same distance that we pull down the left end of the string. In the ideal case, we must apply "
            "the same force to lift the load as we would without the pulley. The pulley merely changes "
            "the direction in which we apply that force to do the lifting."
        )
        redirected = (
            "Next is a pair of pulleys, one fixed and one moveable, with the load applied to the moveable pulley. "
            "There are two lengths of string between the pulleys. So to raise the load a distance h, "
            "we must pull the free end down by 2h. We can lift the load by pulling with just over half "
            "its weight, but must pull twice as far as we lift it. The mechanical advantage is thus 2:1, "
            "but the work we do is the same as it would be without the pulleys."
        )
        movable = (
            "If the pulley is movable and we attach a weight to it, it rises with the load. A rope passes "
            "around it, with one end attached to a fixed point and a pulling force is applied upward to the "
            "free end, with the two lengths parallel. In this situation the distance the lifter must pull "
            "the rope becomes twice the distance the weight travels, allowing the force applied to be halved."
        )
        sources = [
            {"id": 17, "title": "Fixed and redirected rigs", "url": "https://example.test/fixed",
             "text": f"{fixed}\n{redirected}"},
            {"id": 43, "title": "Single moving rig", "url": "https://example.test/movable", "text": movable},
        ]
        with TemporaryDirectory() as tmp, patch.object(intelligence.subprocess, "run") as model:
            directory = Path(tmp)
            plan = intelligence.generate(settings, sources, directory)
            model.assert_not_called()
            self.assertEqual([scene["source"] for scene in plan["scenes"]], [17, 17, 43, 43, 17, 17, 17])
            outline = json.loads((directory / "pulley-outline.json").read_text())
            self.assertEqual([anchor["source"] for anchor in outline[4]["anchors"]], [17, 43])
            by_id = {source["id"]: source["text"] for source in sources}
            for beat in outline:
                for anchor in beat["anchors"]:
                    self.assertEqual(by_id[anchor["source"]][anchor["start"]:anchor["end"]], anchor["text"])
            expected = {0: ("fixed", None), 2: ("movable", None), 3: ("movable", "strand-forces"),
                        4: ("comparison", None), 5: ("redirected-movable", None),
                        6: ("redirected-movable", "work-tradeoff")}
            for index, (mount, view) in expected.items():
                process = intelligence.visual_layers(plan["scenes"][index], settings["topic"])["process"]
                self.assertEqual(process["mount"], mount)
                self.assertEqual(process.get("view"), view)
            for fixed_text, movable_text in (
                (fixed.replace("same distance", "half the distance") + "\n" + redirected, movable),
                (fixed + "\n" + redirected.replace("end down", "end up"), movable),
                (fixed + "\n" + redirected, movable.replace("applied upward", "applied downward")),
                (fixed + "\n" + redirected, ""),
            ):
                changed = [{**source, "text": line} for source, line in zip(sources, (fixed_text, movable_text))]
                self.assertIsNone(intelligence.draft_from_pulley_evidence(settings, changed, directory))
            self.assertIsNone(intelligence.draft_from_pulley_evidence(
                {**settings, "instructions": "Explain a different configuration."}, sources, directory,
            ))


class StoryPlanningTests(TestCase):
    def test_story_event_offsets_keep_destinations_and_actors_with_their_own_actions(self):
        text = (
            "Homebound from Port Vale, Mara raids a fort. "
            "Mara and her sailors repair a mast.\n"
            "Driven off course by storms for three days, they visit the Alder Islanders "
            "and are captured near a lagoon. "
            "The giant drinks the wine, falling asleep. "
            "Mara sails on and visits the witch-goddess Nera. "
            "She turns some of the sailors into pigs. "
            "When Mara returns, she is recognized by her dog."
        )
        source = {"id": 17, "title": "Mara", "text": text, "url": "https://example.test/voyage"}
        events = intelligence.story_events(source)
        self.assertEqual([e["role"] for e in events],
                         ["opening", "disruption", "event", "event", "event", "transformation", "return"])
        for event in events:
            self.assertEqual(event["source"], 17)
            for span in filter(None, (event["event"], event["context"])):
                self.assertEqual(text[span["start"]:span["end"]], span["text"])
        self.assertEqual(events[1]["line"], "Mara and her sailors are driven off course by storms for three days.")
        self.assertEqual(events[2]["line"], "Mara and her sailors visit the Alder Islanders.")
        self.assertEqual(events[3]["process"], "drink-and-sleep")
        self.assertEqual(events[5]["line"], "Nera turns some of the sailors into pigs.")
        self.assertEqual(events[6]["process"], "dog-recognition")
        self.assertEqual(intelligence.story_event_candidates([source]), events)
        settings = {"topic": "The story of Mara's voyage", "instructions": "", "duration": 32}
        with TemporaryDirectory() as folder, patch.object(intelligence.subprocess, "run") as model:
            plan = intelligence.generate(settings, [source], Path(folder))
            model.assert_not_called()
            self.assertEqual([row["narration"] for row in plan["scenes"]], [event["line"] for event in events])
            self.assertEqual(json.loads((Path(folder)/"story-outline.json").read_text()), events)

    def test_story_event_extraction_omits_unresolved_pronouns(self):
        text = (
            "Mara and her sailors meet Jonas and his sailors. "
            "Driven off course by storms, they visit Alder Island.\n"
            "Driven off course by storms, they visit Pine Island."
        )
        self.assertEqual(intelligence.story_events({"id": 1, "text": text}), [])

    def test_story_crew_lookup_stays_within_one_adjacent_paragraph(self):
        text = (
            "Mara and her sailors repair the mast.\n"
            "Driven off course by storms, they visit Alder Island.\n"
            "After packing their gear, they re-embark and encounter the Pine Islanders."
        )
        events = intelligence.story_events({"id": 1, "text": text})
        self.assertEqual([e["role"] for e in events], ["disruption", "event"])
        competing = (
            "Mara and her sailors meet Jonas and his sailors.\n"
            "Driven off course by storms, they visit Alder Island."
        )
        self.assertEqual(intelligence.story_events({"id": 1, "text": competing}), [])
        intervening = text.splitlines()[:2]
        gapped = intelligence.story_excerpt(zip((2, 4), intervening, strict=True), 250)
        self.assertEqual(intelligence.story_events({"id": 1, "text": gapped}), [])

    def test_motion_retry_retains_late_evidence_and_supported_action_guidance(self):
        late_event = "The ship reaches the island, and the sailors finally return home."
        settings = {"topic": "The story of the Cedar Voyage", "instructions": "", "duration": 36}
        sources = [{"id": 1, "title": "Cedar Voyage", "text": "The crew waits for wind. " * 24 + late_event}]
        scenes = [
            {
                "narration": f"The crew pauses along the coastline to rest at stop {stop} before the next leg.",
                "image": "Wide view of a boat beside the coast",
                "label": "Coast",
                "motion": "route",
                "source": 1,
            }
            for stop in range(7)
        ]
        result = SimpleNamespace(
            returncode=0, stdout=json.dumps({"title": "Cedar Voyage", "scenes": scenes}), stderr="",
        )
        with (
            TemporaryDirectory() as folder,
            patch.object(intelligence.subprocess, "run", return_value=result) as model,
            patch.object(intelligence, "polish_hook"),
            patch.object(intelligence, "validate"),
            patch.object(intelligence, "prepare_draft", side_effect=[
                intelligence.SubjectMotionError("Some beats lack motion."), (105, []),
            ]),
        ):
            intelligence.generate(settings, sources, Path(folder))
        self.assertEqual(model.call_count, 2)
        retry_prompt = model.call_args.args[0][-1]
        self.assertIn("Some beats lack motion", retry_prompt)
        self.assertIn(late_event, retry_prompt)

        rack = "A gear can transmit linear motion to a rack, a straight toothed bar."
        settings["topic"] = "How gears transfer motion"
        sources = [{"id": 1, "title": "Gear", "text": "A gear ratio relates speed and torque. " * 15 + rack}]
        with (
            TemporaryDirectory() as folder,
            patch.object(intelligence.subprocess, "run", return_value=result) as model,
            patch.object(intelligence, "polish_hook"),
            patch.object(intelligence, "prepare_draft", side_effect=[
                intelligence.SubjectMotionError("Need more moving subjects."), (105, []),
            ]),
        ):
            intelligence.generate(settings, sources, Path(folder))
        for call in model.call_args_list:
            prompt = call.args[0][-1]
            self.assertIn(rack, prompt)
            self.assertIn("a small gear drives", prompt)

    def test_length_repair_uses_relevant_sentences_and_keeps_other_beats(self):
        passage = (
            "The voyage has many names and titles. "
            "Storms drive the ship off course while it crosses the open sea. "
            "The boat later reaches a small island and its crew meets the local people."
        )
        original = "The ship was traveling on the open sea when storms drove it off course. "
        original += "More from the old draft " * 6
        plan = {"scenes": [
            {"narration": original, "source": 1, "label": "Storms"},
            {"narration": "The crew reaches a nearby island and meets the people there.", "source": 1, "label": "Arrival"},
        ]}
        settings = {"topic": "The story of the Cedar Voyage", "duration": 12}
        revised = "A storm drives the ship off course during the crew's open sea crossing."
        result = SimpleNamespace(returncode=0, stdout=json.dumps({"1": revised}), stderr="")
        with TemporaryDirectory() as folder, patch.object(intelligence.subprocess, "run", return_value=result) as model:
            candidate = intelligence.repair_scene_lengths(plan, settings, [{"id": 1, "text": passage}], Path(folder), 1)
        prompt = model.call_args.args[0][-1]
        self.assertIn("Storms drive the ship off course", prompt)
        self.assertNotIn("many names and titles", prompt)
        self.assertNotIn("More from the old draft", prompt)
        self.assertEqual(candidate["scenes"][0]["narration"], revised)
        self.assertEqual(candidate["scenes"][1], plan["scenes"][1])

    def test_story_research_prefers_story_sections_and_skips_inline_styles(self):
        topic = "The story of the Cedar Voyage,"
        query = intelligence.research_query(topic)
        self.assertEqual(query, "the Cedar Voyage")
        name_section = "".join(
            f"<p>The Cedar Voyage got its present name from scribe {i}. Older versions of the Cedar Voyage "
            "are known by a variety of different names.</p>" for i in range(5)
        )
        article = f"""
        <p>The Cedar Voyage is an adventure story.
        <style>.mw-parser-output {{font-size:85%}}</style>
        The story describes an open-sea crossing and a journey back to the harbor.</p>
        <h2>Etymology</h2>{name_section}
        <h2>Plot</h2><h3>Departure</h3>
        <p>The crew sets sail across the sea in daylight, then steers around a rocky headland.
        Their boat leaves a visible wake behind it.</p>
        """
        def response(url):
            if "search/page" in url:
                return json.dumps({"pages": [{"key": "voyage", "title": "The Cedar Voyage"}]})
            if "/html" in url:
                return article
            return '{"resultList": {"result": []}}'

        with patch.object(intelligence, "read_url", side_effect=response):
            sources = intelligence.wikipedia_research(topic, query, [query])
        self.assertEqual(len(sources), 1)
        self.assertIn("The crew sets sail", sources[0]["text"])
        self.assertNotIn("font-size", sources[0]["text"])

    def test_story_excerpt_never_splices_truncated_paragraphs(self):
        opening = "The crew sails across the open sea."
        final = "The boat reaches the island."
        paragraphs = [(1, opening + " " + "It travels " * 50 + "onward."), (2, final)]
        excerpt = intelligence.story_excerpt(paragraphs, 540)
        self.assertEqual(excerpt, opening + "\n" + final)
        self.assertEqual(intelligence.story_excerpt(paragraphs, len(opening)), opening)
        self.assertEqual(intelligence.story_excerpt([(1, "An unfinished passage")], 100), "")

    def test_title_only_story_rejects_passage_repeated_after_distinct_actions(self):
        suffix = "after storms during three days in the land of the Cicones."
        lines = ["The ship reaches an island " + suffix, "Odysseus sails onward " + suffix]
        lines.extend(f"The crew discovers a different landmark at stop {i} after a long crossing." for i in range(4))
        lines.append("The traveler finally returns home and finds a familiar old friend waiting.")
        draft = {"title": "The Cedar Voyage", "scenes": [
            {"narration": line, "label": "Ship", "image": "A wide view of a ship", "motion": "route", "source": 1}
            for line in lines
        ]}
        settings = {"topic": "The story of the Cedar Voyage", "instructions": "", "duration": 45}
        sources = [{"id": 1}]
        with self.assertRaisesRegex(ValueError, "Repeated narration passage in scenes 1 and 2"):
            intelligence.validate(draft, settings, sources)
        settings["instructions"] = "Use a repeated chorus with deliberate changing images."
        intelligence.validate(draft, settings, sources)

    def test_duplicate_beats_are_rejected_before_length_repair(self):
        lines = ["oversized " * 34, "The crew sails across the sea.", "THE crew sails across the sea!"]
        lines.extend(f"The crew discovers a different landmark at stop {i}." for i in range(4))
        draft = {"title": "The Cedar Voyage", "scenes": [
            {"narration": line, "label": "Ship", "image": "A wide view of a ship", "motion": "route", "source": 1}
            for line in lines
        ]}
        result = SimpleNamespace(returncode=0, stdout=json.dumps(draft), stderr="")
        settings = {"topic": "The story of the Cedar Voyage", "instructions": "", "duration": 50}
        sources = [{"id": 1, "title": draft["title"], "text": "Sample evidence"}]
        with TemporaryDirectory() as folder, patch.object(intelligence.subprocess, "run", return_value=result) as model:
            with self.assertRaisesRegex(ValueError, "Repeated narration in scenes 2 and 3"):
                intelligence.generate(settings, sources, Path(folder))
        self.assertEqual(model.call_count, 3)
        self.assertIn("different supported action", model.call_args.args[0][-1])
        self.assertIn("Retell the cited story in order", model.call_args.args[0][-1])
        self.assertNotIn("thought experiment", model.call_args.args[0][-1])


class StagedMvpPlanningTests(TestCase):
    def test_qwen_chatml_prefill_and_bounded_json_completion(self):
        result = SimpleNamespace(returncode=0, stdout='{"answer":"ok"} [end of text]\n', stderr="")
        with TemporaryDirectory() as folder, patch.object(intelligence.subprocess, "run", return_value=result) as run:
            record = intelligence.qwen_json(Path(folder), "fixture", "test", {"literal": "<|im_end|>"},
                                            {"type": "object"}, 96)
        args = run.call_args.args[0]
        prompt = args[args.index("-p") + 1]
        self.assertEqual(record, {"answer": "ok"})
        self.assertIn("Qwen3-8B-Q4_K_M.gguf", args[args.index("-m") + 1])
        self.assertEqual(args[args.index("-n") + 1], "96")
        self.assertIn(r"\u003c|im_end|>", prompt)
        self.assertTrue(prompt.endswith("<|im_start|>assistant\n<think>\n\n</think>\n\n"))

    def test_explicit_motion_routes_to_equipment_independent_renderer(self):
        from editorial import directed_material_motion
        from retime import bind_process_cues
        action = directed_material_motion("In this scenario, sediment would sink toward the river bed.")
        stream = action["process"]["streams"][0]
        self.assertGreater(stream["path"][-1][1], stream["path"][0][1])
        self.assertEqual(stream["cue"], "sink")
        shot = {"startMs": 0, "endMs": 4000, "words": [{"text": "sink", "startMs": 2000}]}
        self.assertGreater(bind_process_cues(action, shot)["process"]["streams"][0]["timing"][0], .1)
        self.assertIsNone(directed_material_motion("Would sediment sink toward the bed?"))
        self.assertIsNone(directed_material_motion("Sediment does not sink toward the bed."))

    def test_crossref_requires_abstract_and_two_title_terms_for_multiterm_query(self):
        matching = {"DOI": "10.1234/match", "title": ["River sediment transport mechanisms"],
                    "abstract": "<p>" + "River sediment is transported along stream channels. " * 7 + "</p>"}
        indirect = {**matching, "DOI": "10.1234/indirect", "title": ["Laboratory transport policy"]}
        empty = {**matching, "DOI": "10.1234/empty", "abstract": ""}
        with patch.object(intelligence, "read_url", return_value=json.dumps(
                {"message": {"items": [indirect, empty, matching]}})):
            results = intelligence.crossref_background(["river sediment transport"])
        self.assertEqual([record["url"] for record in results], ["https://doi.org/10.1234/match"])
        self.assertNotIn("<p>", results[0]["text"])

    def test_fact_review_rejects_untraceable_quote_and_unmarked_inference(self):
        plan = {"scenes": [{"narration": "Runoff moves more sediment below the rocky bank.", "source": 1}]}
        settings = {"topic": "Changes in river flow"}
        sources = [{"id": 1, "url": "https://example.com/evidence",
                    "text": "Water movement transports sediment through a stream."}]
        with TemporaryDirectory() as folder, patch.object(intelligence, "qwen_json") as call:
            call.return_value = {"1": {"judgment": "supported", "quote": "A made up evidence quote.", "issue": ""}}
            result = intelligence.review_staged(plan, settings, sources, Path(folder), 1)
            self.assertIn("directly relevant quote", result["1"])
            call.return_value = {"1": {"judgment": "conditional", "quote": sources[0]["text"], "issue": ""}}
            result = intelligence.review_staged(plan, settings, sources, Path(folder), 2)
            self.assertIn("conditional", result["1"])

    def test_research_keeps_verified_synonyms_and_reformulates_only_open_questions(self):
        from research_web import WebDiscovery

        unrelated = {"title": "Sex chromosomes and RNA", "url": "https://example.org/chromosomes",
                     "text": "Human chromosomes have genetic material involved in chromosomal variation."}
        queries = {
            "baseline": {"query": "honeybee floral pollination", "question": "How do bees pollinate flowers?"},
            "mechanism": {"query": "bee foraging stigma transfer", "question": "How does pollen reach the stigma?"},
            "dependency": {"query": "pollinator fruit yield comparison", "question": "What crop output depends on pollinators?"},
        }
        revised = {"mechanism": {**queries["mechanism"], "query": "insect visits pollen deposition"},
                   "dependency": {**queries["dependency"], "query": "pollen limitation agricultural productivity"}}
        evidence = {
            "baseline": "Workers carry pollen grains between blossoms on their legs.",
            "mechanism": "An insect transfers grains from anthers onto the receiving stigma.",
            "dependency": "Access by pollinating insects raises harvests for some crops.",
        }

        def discover(_, query):
            for key, entry in {"baseline": queries["baseline"], **revised}.items():
                if query == entry["query"]:
                    return [{"title": key, "url": f"https://example.org/{key}", "text": evidence[key]}]
            return [unrelated]

        def review(*args, **kwargs):
            return {key: {"id": 1 if key in {"baseline"} or args[1].endswith("reformulate") else 0,
                          "quote": evidence[key], "reason": "Different mechanism",
                          "subject_matches": True, "relationship_supported": True,
                          "scope_matches": True, "type_matches": True}
                    for key in args[3]["questions"]}

        with (TemporaryDirectory() as tmp, patch.object(intelligence, "staged_queries",
              side_effect=[queries, revised]) as briefs,
              patch.object(WebDiscovery, "sources", autospec=True, side_effect=discover),
              patch.object(intelligence, "wikipedia_research", side_effect=intelligence.ResearchRateLimited),
              patch.object(intelligence, "crossref_background", return_value=[]),
              patch.object(intelligence, "usgs_background") as geology,
              patch.object(intelligence, "literature_fallback") as medicine,
              patch.object(intelligence.subprocess, "run", side_effect=OSError("Fixture ranker off")),
              patch.object(intelligence, "qwen_json", side_effect=review)):
            vetted = intelligence.vet_research("How does a flower get pollinated?", Path(tmp))
            self.assertEqual([source["text"] for source in vetted], list(evidence.values()))
            self.assertEqual(briefs.call_args.args[-1]["requested"], ["mechanism", "dependency"])
            self.assertNotIn(unrelated["url"], [source["url"] for source in vetted])
            geology.assert_not_called()
            medicine.assert_not_called()

    def test_public_article_respects_robots_and_extracts_only_page_text(self):
        from email.message import Message
        from research_web import WebDiscovery
        headers = Message()
        headers["Content-Type"] = "text/html; charset=utf-8"
        content = b"<nav><p>Menu entry that is not a real passage.</p></nav><p>" + (
            b"Bridge paint protects steel from humid air and reduces the likelihood of corrosion during storms."
        ) + b"</p>"
        with (TemporaryDirectory() as tmp,
              patch("research_web.fetch_page", side_effect=[
                  (200, headers, b"User-agent: *\nDisallow: /private\nDisallow: /*.pdf$\n"),
                  (200, headers, content)]) as fetch,
              patch("research_web.time.sleep")):
            web = WebDiscovery(Path(tmp), lambda *a, **kw: None, intelligence.write)
            with self.assertRaisesRegex(ValueError, "robots"):
                web.article("https://example.org/private")
            with self.assertRaisesRegex(ValueError, "robots"):
                web.article("https://example.org/public/report.pdf")
            body = web.article("https://example.org/bridges")
            self.assertIn("protects steel", body)
            self.assertNotIn("Menu entry", body)
            self.assertEqual(fetch.call_count, 2)

    def test_narration_review_withholds_visuals_and_requests_missing_material(self):
        plan = {"scenes": [{"narration": "Floodwater could back up behind the channel barrier.",
                            "source": 1, "image": "An invented billboard", "motion": "compare", "label": "Flood"}]}
        sources = [{"id": 1, "url": "https://example.org/source",
                    "text": "Sediment was sampled downstream after the channel barrier was removed."}]
        missing = {}
        with TemporaryDirectory() as tmp, patch.object(intelligence, "qwen_json") as model:
            model.return_value = {"1": {"judgment": "missing_evidence", "quote": "",
                                        "issue": "Find water level response to channel barriers"}}
            rejected = intelligence.review_staged(plan, {"topic": "River barriers"}, sources, Path(tmp), 1, missing)
            payload = model.call_args.args[3]
        self.assertEqual(payload["spoken"], [{"id": "1", "text": plan["scenes"][0]["narration"], "source": 1}])
        self.assertNotIn("billboard", json.dumps(payload))
        self.assertEqual(missing["1"]["needed"], rejected["1"])


    def test_actual_failed_package_and_cross_domain_evidence(self):
        from evidence import rejection
        cases = json.loads(Path(__file__).with_name("research-evidence-fixtures.json").read_text())
        for case in cases:
            with self.subTest(case=case["name"]):
                row = case["row"]
                reason = rejection({"question": case["question"]}, row, row["text"])
                self.assertEqual(reason is None, case["expected"])
                if "reason" in case:
                    self.assertTrue(reason.startswith(case["reason"]), reason)

    def test_world_bank_comparison_uses_matched_provenance(self):
        from evidence import changes, rejection
        title = "Population, female (% of total population)"
        code = "SP.POP.TOTL.FE.ZS"
        rows = [{"date": year, "value": value, "countryiso3code": "WLD", "indicator": {"id": code}}
                for year, value in (("2024", 49.75), ("2022", 49.50))]
        q = {"question": "How did the proportion of women change globally?", "evidence_type": "comparison"}
        with patch.object(intelligence, "read_url", return_value=json.dumps([{}, rows])):
            source, = intelligence.world_bank_observations(code, title, q)
        record = source["observation"]
        self.assertEqual(record["value"], "0.25")
        self.assertEqual(record["unit"], "percentage points")
        self.assertEqual(record["denominator"], "total population")
        self.assertIsNone(rejection(q, source, source["text"]))
        first, last = record["calculation"]["inputs"]
        self.assertIsNone(changes(first, {**last, "geography_code": "USA"}))

    def test_repeated_queries_use_a_distinct_alternate(self):
        previous = [sorted(intelligence.concrete_terms("steel bridge corrosion"))]
        query = {"query": "corrosion steel bridge overview",
                 "alternate_query": "protective coatings highway infrastructure"}
        self.assertEqual(intelligence.different_query(query, previous)[0], query["alternate_query"])
        self.assertEqual(intelligence.route_research({
            "question": "Which sectors employ workers?", "query": "labor workforce by sector",
            "domain": "earth"}), "society")

    def test_redirect_checks_destination_robots_before_fetching_page(self):
        from email.message import Message
        from research_web import WebDiscovery
        redirect = Message()
        redirect["Location"] = "https://other.example/secret"
        with (TemporaryDirectory() as tmp,
              patch("research_web.fetch_page", side_effect=[
                  (404, Message(), b""), (302, redirect, b""),
                  (200, Message(), b"User-agent: *\nDisallow: /secret\n")]) as fetch,
              patch("research_web.time.sleep")):
            web = WebDiscovery(Path(tmp), lambda *a, **kw: None, intelligence.write)
            with self.assertRaisesRegex(ValueError, "robots policy"):
                web.extract("https://first.example/start")
            self.assertEqual([r.args[0] for r in fetch.call_args_list],
                             ["https://first.example/robots.txt", "https://first.example/start",
                              "https://other.example/robots.txt"])
