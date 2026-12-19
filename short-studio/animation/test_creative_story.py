"""Focused creativity-first tests, with no model or provider calls."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "factory"))
import creative_story as story
import intelligence as deps


def clause(kind, text, *refs):
    return {"text": text, "kind": kind, "refs": list(refs)}


def raw(*clauses):
    return {"title": "A flow experiment", "scenes": [
        {"clauses": list(clauses), "motion": "flow", "image": "Cross section of flowing water", "label": "Flow"}
    ]}


def package():
    return {
        "version": "v6", "scenario": {"concepts": [{"essential": True}, {"essential": False}],
                                       "assumptions": ["Suppose the passage becomes wider."], "hypothetical": False},
        "facts": [{"claim_id": "F1", "concept_id": "C1", "claim": "A wider passage slows flow at constant volume flux.",
                   "accepted": True, "nli": {"entailment": .97},
                   "concept": {"question": "How does width affect flow speed?"},
                   "source": {"title": "Flow", "url": "https://example.edu/flow",
                              "text": "At a constant volume flux, a wider passage reduces the speed of the current."}}],
        "conditional_inferences": [{"inference": "The current could slow as the channel widens if the volume flux stays fixed.",
                                    "fact_ids": ["F1"], "assumption_ids": ["A1"],
                                    "uncertainty": "The volume flux need not stay fixed."}],
        "unresolved_optional": {"C2": {"question": "How did a historical channel change?"}},
    }


class CreativeStoryTests(TestCase):
    def test_imaginary_scene_has_no_fake_citation(self):
        p = package()
        fact = clause("FACT", p["facts"][0]["claim"], "F1")
        draft = raw(clause("CREATIVE", "Imagine a silent canal at dawn."))
        draft["scenes"] += raw(fact)["scenes"]
        plan, failures = story.compile_and_check(draft, p, deps)
        self.assertFalse(failures)
        self.assertEqual(plan["scenes"][0]["source"], 0)
        self.assertEqual(deps.audit(plan, [p["facts"][0]["source"] | {"id": 1}])[0]["source"], "")
        self.assertEqual(plan["scenes"][1]["statements"][0]["fact_ids"], ["F1"])

    def test_missing_fact_and_mixed_creative_are_blocked(self):
        p = package()
        for item in (clause("FACT", "A wider passage makes any river faster."),
                     clause("CREATIVE", "Imagine a canal where ice sinks because it is heavier."),
                     clause("CREATIVE", "Imagine a canal overflowing after 17 minutes."),
                     clause("POSSIBILITY", "The canal could dry up by next season.")):
            with self.subTest(item=item):
                _, failures = story.compile_and_check(raw(item), p, deps)
                self.assertIn("1", failures)

    def test_changed_fact_must_pass_both_nli_checks_and_numeric_gate(self):
        p = package()
        observations = []
        def unsupported(pairs):
            observations.extend(pairs)
            return {"scores": [{"entailment": .95}, {"entailment": .55}]}
        _, failures = story.compile_and_check(raw(clause(
            "FACT", "A wider passage always makes a current slow down.", "F1")), p, deps, unsupported)
        self.assertIn("entailed", failures["1"])
        self.assertEqual(len(observations), 2)
        _, failures = story.compile_and_check(raw(clause(
            "FACT", "The flow slows by 30 percent when the passage widens.", "F1")), p, deps)
        self.assertRegex(failures["1"], "numeric|number")

    def test_deduction_retains_assumptions_and_optional_gap_is_fine(self):
        p = package()
        deduction = clause("DEDUCTION", p["conditional_inferences"][0]["inference"], "I1")
        plan, failures = story.compile_and_check(raw(clause("FACT", p["facts"][0]["claim"], "F1"),
                                                    deduction), p, deps)
        self.assertFalse(failures)
        proof = plan["scenes"][0]["statements"][1]
        self.assertEqual(proof["fact_ids"], ["F1"])
        self.assertEqual(proof["assumption_ids"], ["A1"])
        p["conditional_inferences"][0]["assumption_ids"] = ["A9"]
        _, failures = story.compile_and_check(raw(deduction), p, deps)
        self.assertIn("assumptions", failures["1"])

    def test_unfamiliar_title_bounded_selection_resumes(self):
        setting = {"topic": "Why do some bridges sing in the wind?"}
        angle = {"hook": "Listen to the bridge.", "arc": "Follow a humming cable to its physical cause.",
                 "visual": "Show the cable oscillate.", "payoff": "Reveal the repeating pattern."}
        with TemporaryDirectory() as tmp, patch.object(deps, "qwen_json", side_effect=[
            "Ten different notes about a bridge, humming vibrations, unexpected sounds, "
            "wind over an exposed structure, music, dramatic contrast, motion in the cables, "
            "closer framing, a surprising physical puzzle, and following the sound to a cause.",
            ValueError("bad JSON"), {"angles": [angle]},
        ]) as model:
            directory = Path(tmp)
            self.assertEqual(story.choose_angles(setting, directory, deps, package()), [angle])
            self.assertEqual(story.choose_angles(setting, directory, deps, package()), [angle])
            self.assertEqual(model.call_count, 3)
            self.assertIsNone(model.call_args_list[0].args[4])

    def test_cache_only_recovers_by_switching_angle_and_blocks_unresolved_core(self):
        topic = {"topic": "What makes pipes rattle?"}
        angles = [{"arc": "Assisted account"}, {"arc": "Documented alternative"}]
        order = []
        def foundations(*args, **kwargs):
            order.append("foundations")
            return package()

        def select(*args, **kwargs):
            order.append("angles")
            return angles

        with (TemporaryDirectory() as tmp, patch.object(story, "choose_angles", side_effect=select),
              patch.object(story.research, "run", side_effect=foundations) as research,
              patch.object(story, "draft_story", side_effect=[
                  ValueError("First direction failed motion"), {"title": "Validated fixture"}])):
            root = Path(tmp)
            plan, _ = story.run(topic, root, root / "offline", deps, offline=True)
            self.assertEqual(plan["title"], "Validated fixture")
            self.assertEqual(order, ["foundations", "angles"])
            self.assertEqual(research.call_count, 1)
            self.assertTrue(research.call_args.kwargs["foundations_only"])
            for call in research.call_args_list:
                self.assertEqual(call.kwargs["archive"], root)
                self.assertIsNone(call.kwargs["cache_first"])
        with (TemporaryDirectory() as tmp, patch.object(story, "choose_angles") as select,
              patch.object(story.research, "run", side_effect=story.research.UnresolvedEvidence("No fluid evidence")),
              patch.object(story, "draft_story") as draft):
            with self.assertRaisesRegex(ValueError, "No fluid evidence"):
                story.run(topic, Path(tmp), Path(tmp) / "offline", deps, offline=True)
            draft.assert_not_called()
            select.assert_not_called()

    def test_rhetorical_questions_allow_imagery_without_hidden_causes(self):
        p = package()
        hook = "Have you ever watched a ribbon of light shimmer above a quiet street?"
        draft = raw(clause("CREATIVE", hook), clause("FACT", p["facts"][0]["claim"], "F1"))
        plan, failures = story.compile_and_check(draft, p, deps)
        self.assertFalse(failures)
        self.assertEqual(plan["scenes"][0]["statements"][0]["source_ids"], [])
        bad = raw(clause("CREATIVE", "Have you ever wondered why heavier objects always fall faster?"),
                  clause("FACT", p["facts"][0]["claim"], "F1"))
        _, failures = story.compile_and_check(bad, p, deps)
        self.assertIn("implied fact", failures["1"])
