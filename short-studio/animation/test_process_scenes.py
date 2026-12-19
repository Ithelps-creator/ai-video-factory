"""Regression tests for narration-led process planning and cue binding."""

from copy import deepcopy
from math import hypot
from pathlib import Path
import sys
from unittest import TestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "factory"))

from editorial import (direct_process, direct_sequence, motion_coverage, require_subject_motion,
                       validate_process, visual_layers)
from retime import bind_process_cues, bind_sequence_cues


class ProcessDirectionTests(TestCase):
    def test_drink_and_sleep_preserves_order_and_subject(self):
        direction = direct_process("The Cyclops drinks the wine and falls asleep.", "")
        self.assertTrue(direction["process"]["oneEye"])
        shot = {"startMs": 0, "endMs": 5000, "words": [
            {"text": "drinks", "startMs": 1100}, {"text": "falls", "startMs": 3150},
        ]}
        result = bind_process_cues(direction, shot)["process"]
        self.assertEqual(result["timing"], [.22, .94])
        self.assertEqual(result["sleepAt"], .63)
        validate_process(result)
        shot["words"][0]["startMs"] = 4900
        validate_process(bind_process_cues(direction, shot)["process"])
        self.assertFalse(direct_process("The guard drank the wine, falling asleep.", "")["process"]["oneEye"])
        for text in (
            "The Cyclops drinks the wine, and the guard falls asleep.",
            "Does the Cyclops drink the wine and fall asleep?",
            "The Cyclops drinks the wine and falls asleep?",
            "The Cyclops drinks the wine but never falls asleep.",
        ):
            self.assertIsNone(direct_process(text, ""))

    def test_story_stage_changes_cut_without_dissolving_repeated_staging(self):
        lines = [
            "They sail across the sea.",
            "They sail through rough waters.",
            "The ship reaches the island.",
            "The boat arrives at the harbor.",
            "The ship leaves the coast.",
            "Circe turns the crew into swine.",
            "The crew rests overnight.",
            "The travelers share a meal.",
        ]
        scenes = [{"narration": line, "label": "Journey", "motion": "route"} for line in lines]
        decisions = [{"blendMs": 170} for _ in scenes]
        directions = direct_sequence(scenes, "The story of a voyage", decisions)
        self.assertEqual(
            [direction["blendMs"] for direction in directions], [170, 170, 0, 170, 0, 0, 0, 170],
        )
        self.assertEqual([edit["blendMs"] for edit in decisions], [170] * len(scenes))

    def test_dog_recognition_binds_the_reaction_and_cuts_to_the_doorway(self):
        line = "He is recognized only by his faithful dog, Argos."
        for text in (
            line,
            "His dog recognizes Odysseus.",
            "The dog recognises the returning traveler.",
            "Odysseus returns in disguise. The dog Argos still recognizes him.",
        ):
            with self.subTest(text=text):
                scene = {"label": "Recognition", "narration": text, "motion": "environment"}
                self.assertEqual(visual_layers(scene, "")["process"]["setting"], "dog-recognition")
        arrived = {"label": "Arrival", "narration": "The ships reach the island.", "motion": "route"}
        recognised = {"label": "Recognition", "narration": line, "motion": "environment"}
        directed = direct_sequence([arrived, recognised], "", [{"blendMs": 170}] * 2)
        self.assertEqual([scene["blendMs"] for scene in directed], [170, 0])
        shot = {"startMs": 2000, "endMs": 7000,
                "words": [{"text": "recognized", "startMs": 4550}]}
        self.assertEqual(bind_process_cues(directed[1], shot)["process"]["recognitionAt"], .51)
        shot["words"][0]["startMs"] = 6900
        self.assertEqual(bind_process_cues(directed[1], shot)["process"]["recognitionAt"], .94 - .20)
        for text in (
            "Did the dog recognize its owner?",
            "Has the dog recognized the visitor?",
            "The dog never recognizes the visitor.",
            "The dog recognizes the sound of a bell.",
            "The dog recognizes her scent.",
            "The dog recognizes the visitor. A neighbor recognizes him too.",
        ):
            self.assertIsNone(direct_process(text, "Recognition"))
        with self.assertRaisesRegex(ValueError, "bounded recognition cue"):
            validate_process({**directed[1]["process"], "recognitionAt": .95})

    def test_trail_travel_binds_the_walk_and_leaves_mere_locations_alone(self):
        motion = direct_process("Odysseus travels through the mountains.", "Mountain path")
        self.assertEqual(motion["process"]["setting"], "trail-traverse")
        shot = {"startMs": 1000, "endMs": 7000, "words": [{"text": "travels", "startMs": 2800}]}
        self.assertEqual(bind_process_cues(motion, shot)["process"]["timing"], [.3, .94])
        self.assertIsNone(direct_process("Mountains line the coast near the trail.", "Mountain path"))
        self.assertIsNone(direct_process("Did he walk along the trail?", "Mountain path"))

    def test_freezing_front_requires_a_spoken_direction(self):
        for line, direction, cue in (
            ("Fresh water freezes at the surface.", "surface", "freezes"),
            ("What if water froze from the bottom up?", "bed", "froze"),
            ("Lake water freezes from the top down. Imagine it freezing from the bottom up.", "compare", "freezes"),
        ):
            with self.subTest(line=line):
                animation = direct_process(line, "Ice front")
                self.assertEqual(animation["process"]["direction"], direction)
                self.assertEqual(animation["process"]["cue"], cue)
                shot = {"startMs": 0, "endMs": 6000, "words": [{"text": cue, "startMs": 1800}]}
                self.assertEqual(bind_process_cues(animation, shot)["process"]["timing"], [.3, .92])
                with self.assertRaisesRegex(ValueError, "direction"):
                    validate_process({**animation["process"], "direction": "side"})
        self.assertIsNone(direct_process("Frozen water is called ice.", "Ice"))
        self.assertIsNone(direct_process("Does lake water freeze at the surface?", "Ice"))

    def test_voyage_tracks_the_spoken_sailing_action(self):
        line = "What lies beyond the harbor? Odysseus and his crew sail across the sea."
        motion = direct_process(line, "Ocean")
        process = motion["process"]
        self.assertEqual(process["setting"], "sea-voyage")
        self.assertEqual(process["cue"], "sail")
        shot = {"startMs": 1000, "endMs": 6000, "words": [{"text": "sail", "startMs": 3000}]}
        self.assertEqual(bind_process_cues(motion, shot)["process"]["timing"], [.4, .94])
        for update in ({"timing": [.65, .94]}, {"cue": "harbor"}, {"streams": []}):
            with self.assertRaisesRegex(ValueError, "bounded sailing cue"):
                validate_process({**process, **update})
        for narration in (
            "Could they sail across the sea?",
            "The crew never sails across the ocean.",
            "The crew inspects a ship with a red sail.",
        ):
            self.assertIsNone(direct_process(narration, "Ocean"), narration)
        storm = direct_process("They sail across the sea and run into storms.", "Ocean")
        timed_shot = {**shot, "words": shot["words"] + [{"text": "storms.", "startMs": 4500}]}
        self.assertEqual(bind_process_cues(storm, timed_shot)["process"]["stormAt"], .7)

    def test_motion_gate_uses_actual_directions_instead_of_mode_counts(self):
        directions = {
            "scene-01": visual_layers(
                {"narration": "The crew sails across the ocean.", "label": "Ocean", "motion": "environment"},
                "A voyage",
            ),
        }
        for i, mode in enumerate(("flow", "route", "compare", "structure", "timeline", "environment"), 2):
            directions[f"scene-{i:02d}"] = visual_layers(
                {"narration": "The harbor is visible from this hillside.", "label": "Harbor", "motion": mode},
                "A voyage",
            )
        coverage = motion_coverage(directions)
        self.assertEqual(coverage["animated"], {"scene-01": "sea-voyage"})
        with self.assertRaisesRegex(ValueError, "1 of 7 shots. Need at least 4"):
            require_subject_motion(coverage)
        for i in range(2, 5):
            directions[f"scene-{i:02d}"] = directions["scene-01"]
        require_subject_motion(motion_coverage(directions))

    def test_homebound_fleet_uses_the_spoken_count_and_a_separate_cut(self):
        lines = [
            "Homebound from Port Vale, Mara and her twelve ships begin the voyage.",
            "Storms drive Mara and her crew off course.",
        ]
        scenes = [{"narration": line, "label": "Voyage", "motion": "route"} for line in lines]
        directions = direct_sequence(scenes, "A voyage", [{"blendMs": 150}, {"blendMs": 150}])
        process = directions[0]["process"]
        self.assertEqual(process["fleetSize"], 12)
        self.assertEqual(directions[1]["blendMs"], 0)
        shot = {"startMs": 0, "endMs": 5000, "words": [{"text": "Homebound", "startMs": 100}]}
        self.assertEqual(bind_process_cues(directions[0], shot)["process"]["timing"], [.02, .96])
        for update in ({"fleetSize": True}, {"fleetSize": 13}, {"landfall": True}, {"cue": "sail"}):
            with self.assertRaisesRegex(ValueError, "bounded sailing cue"):
                validate_process({**process, **update})
        for line in (
            "Homebound from Port Vale, Mara and her twelve ships begin the voyage?",
            "Homebound from Port Vale, Mara and her twenty ships begin the voyage.",
            "Mara sees twelve ships from shore.",
        ):
            self.assertIsNone(direct_process(line, "Voyage"))
    def test_boarding_resolves_the_embark_token_inside_a_spoken_compound(self):
        line = "Mara and her sailors re-embark and meet the islanders."
        motion = direct_process(line, "Crossing")
        process = motion["process"]
        self.assertTrue(process["boarding"])
        self.assertEqual(process["cue"], "embark")
        shot = {"startMs": 1000, "endMs": 6000, "words": [{"text": "re-embark", "startMs": 2250}]}
        self.assertEqual(bind_process_cues(motion, shot)["process"]["timing"], [.25, .95])
        self.assertTrue(direct_process("The crew boards the boat.", "Boarding")["process"]["boarding"])
        for narration in ("When do the sailors re-embark?", "The sailors never re-embark.",
                          "The crew boards the train."):
            self.assertIsNone(direct_process(narration, "Boarding"))
        for fields in ({"departure": True}, {"fleetSize": 4}, {"boarding": ["crew"]}):
            with self.assertRaisesRegex(ValueError, "bounded sailing cue"):
                validate_process({**process, **fields})

    def test_storm_course_change_is_bound_separately_from_sailing(self):
        line = "Storms drive Odysseus and his crew off course. They visit the Lotus-Eaters on their voyage home."
        motion = direct_process(line, "Off course")
        self.assertEqual(motion["process"]["cue"], "course")
        self.assertEqual(motion["process"]["stormCue"], "storms")
        for narration in (
            "Driven off course by a storm, the ship reaches another island.",
            "The fleet is blown off course by storms.",
            "The fishing boats are blown off course by a severe storm.",
            "Odysseus, steering his ships through treacherous seas, is driven off course by a fierce storm that rages for three days.",
        ):
            self.assertEqual(direct_process(narration, "")["process"]["cue"], "course")
        for narration in (
            "Could a storm drive the fleet off course?",
            "Storms never drive the fleet off course.",
            "Storms drive the traffic off course.",
            "A storm approaches the ship.",
            "Were the ships driven off course by a fierce storm?",
            "The boats are driven off course by a powerful current.",
        ):
            self.assertIsNone(direct_process(narration, "Storm"), narration)
        shot = {"startMs": 1000, "endMs": 6000, "words": [
            {"text": "Storms", "startMs": 2200},
            {"text": "course.", "startMs": 4200},
        ]}
        bound = bind_process_cues(motion, shot)["process"]
        self.assertEqual(bound["timing"], [.04, .94])
        self.assertEqual(bound["stormAt"], .24)
        self.assertEqual(bound["courseAt"], .64)
        with self.assertRaisesRegex(ValueError, "bounded sailing cue"):
            validate_process({**bound, "courseAt": .95})
        shot["words"][0]["startMs"] = 4850
        self.assertEqual(bind_process_cues(motion, shot)["process"]["stormAt"], .64)

    def test_ship_landfall_arrives_on_the_destination_word(self):
        motion = direct_process("The ship finally reaches the island.", "Landfall")
        process = motion["process"]
        self.assertTrue(process["landfall"])
        self.assertEqual(process["cue"], "island")
        shot = {"startMs": 1000, "endMs": 6000, "words": [{"text": "island.", "startMs": 4700}]}
        self.assertEqual(bind_process_cues(motion, shot)["process"]["timing"], [.04, .74])
        for text in (
            "The boat arrived off the coast.",
            "The ships reach the island.",
            "Odysseus and his sailors land on the shore of the Lotus-Eaters.",
        ):
            self.assertTrue(direct_process(text, "Landfall")["process"]["landfall"])
        for text in (
            "Will the boat reach the island?",
            "The boat could reach the island?",
            "The ship never reaches the island.",
            "The traveler reaches the island.",
            "The pilots land on the island.",
            "A ship appears in the distance near the island.",
        ):
            self.assertIsNone(direct_process(text, "Landfall"), text)
        for update in ({"landfall": "island"}, {"stormCue": "storms", "stormAt": .55}):
            with self.assertRaisesRegex(ValueError, "bounded sailing cue"):
                validate_process({**process, **update})

    def test_ship_departure_starts_on_the_spoken_action(self):
        motion = direct_process("The ship leaves the island.", "Departure")
        process = motion["process"]
        self.assertTrue(process["departure"])
        self.assertEqual(process["coastLayout"], "headlands")
        validate_process({key: value for key, value in process.items() if key != "coastLayout"})
        self.assertEqual(process["cue"], "leaves")
        shot = {"startMs": 1000, "endMs": 6000, "words": [{"text": "leaves", "startMs": 2300}]}
        self.assertEqual(bind_process_cues(motion, shot)["process"]["timing"], [.26, .94])
        self.assertTrue(direct_process("The boat departed from the harbor.", "Departure")["process"]["departure"])
        plural = direct_process("The ships depart from the harbor.", "Departure")["process"]
        self.assertTrue(plural["departure"])
        self.assertEqual(plural["cue"], "depart")
        self.assertIsNone(direct_process("When does the ship leave the island?", "Departure"))
        self.assertIsNone(direct_process("The ship never leaves the island.", "Departure"))
        with self.assertRaisesRegex(ValueError, "bounded sailing cue"):
            validate_process({**process, "landfall": True})
        with self.assertRaisesRegex(ValueError, "bounded sailing cue"):
            validate_process({**process, "coastLayout": "river"})

    def test_swine_transformation_uses_the_action_cue(self):
        motion = direct_process("Circe turns half of his men into swine.", "Circe")
        process = motion["process"]
        self.assertEqual(process["setting"], "human-to-swine")
        self.assertEqual(process["resultCue"], "swine")
        named = direct_process("Circe turned half of Odysseus’s sailors into swine.", "Circe")
        self.assertEqual(named["process"]["cue"], "turned")
        self.assertEqual(named["process"]["resultCue"], "swine")
        shot = {"startMs": 0, "endMs": 6000, "words": [{"text": "turns", "startMs": 2100}]}
        self.assertEqual(bind_process_cues(motion, shot)["process"]["timing"], [.35, .90])
        shot["words"].append({"text": "swine.", "startMs": 4560})
        self.assertEqual(bind_process_cues(motion, shot)["process"]["timing"], [.35, .76])
        shot["words"][-1]["startMs"] = 2400
        self.assertAlmostEqual(bind_process_cues(motion, shot)["process"]["timing"][1], .69)
        shot["words"][-1]["startMs"] = 2000
        self.assertEqual(bind_process_cues(motion, shot)["process"]["timing"], [.35, .90])
        repeated = direct_process("Circe turns her crew into swine. The swine stay here.", "Circe")
        self.assertNotIn("resultCue", repeated["process"])
        self.assertIsNone(direct_process("Could Circe turn the men into swine?", "Circe"))
        self.assertIsNone(direct_process("Circe never turns his men into swine.", "Circe"))
        self.assertIsNone(direct_process("Circe turns the men into stone.", "Circe"))
        with self.assertRaisesRegex(ValueError, "bounded action cue"):
            validate_process({**process, "cue": "swine"})
        with self.assertRaisesRegex(ValueError, "bounded action cue"):
            validate_process({**process, "resultCue": "turns"})

    def test_eccentric_cam_uses_the_spoken_rotation(self):
        for line, cue in (
            ("As the eccentric cam turns, the flat-faced follower rises and falls.", "turns"),
            ("When a circular cam with an off-center axle rotates, it raises and lowers the follower.", "rotates"),
        ):
            with self.subTest(line=line):
                animation = direct_process(line, "Cams")
                self.assertEqual(animation["background"], "procedural")
                self.assertEqual(animation["process"]["setting"], "eccentric-cam")
                self.assertEqual(animation["process"]["cue"], cue)
                shot = {"startMs": 1000, "endMs": 6000, "words": [{"text": cue, "startMs": 2750}]}
                self.assertEqual(bind_process_cues(animation, shot)["process"]["timing"], [.35, .90])
                self.assertEqual(animation["process"]["timing"], [.10, .90])
        for invalid in ({"timing": [.67, .90]}, {"cue": "push"}, {"streams": []}):
            with self.assertRaisesRegex(ValueError, "bounded rotation cue"):
                validate_process({**animation["process"], **invalid})

    def test_eccentric_cam_requires_an_explicit_compatible_mechanism(self):
        for line in (
            "As the cam turns, the follower rises and falls.",
            "As the eccentric cam turns, the follower moves sideways.",
            "As the eccentric cam turns, the follower never rises and falls.",
            "What turns? As the eccentric cam turns, the follower rises and falls.",
        ):
            self.assertIsNone(direct_process(line, "Cams"), line)

    def test_pendulum_comparison_routes_and_binds_a_joint_release(self):
        for line, cue in (
            ("When you release both pendulums together, the shorter pendulum swings faster.", "release"),
            ("What sets the pace? When you release both pendulums together, the shorter pendulum swings faster.", "release"),
            ("When the two pendulums are released together, the longer pendulum swings more slowly.", "released"),
            ("Release both pendulums together and the shorter pendulum swings faster than the longer one.", "release"),
        ):
            with self.subTest(line=line):
                animation = direct_process(line, "Pendulums")
                self.assertEqual(animation["background"], "procedural")
                self.assertEqual(animation["process"]["setting"], "pendulum-comparison")
                self.assertEqual(animation["process"]["cue"], cue)
                shot = {"startMs": 1000, "endMs": 6000, "words": [{"text": cue, "startMs": 2750}]}
                self.assertEqual(bind_process_cues(animation, shot)["process"]["timing"], [.35, .90])
                self.assertEqual(animation["process"]["timing"], [.10, .90])
        for invalid in ({"timing": [.67, .90]}, {"cue": "push"}, {"streams": []}):
            with self.assertRaisesRegex(ValueError, "bounded release cue"):
                validate_process({**animation["process"], **invalid})

    def test_pendulum_comparison_requires_qualitative_simultaneous_release(self):
        for line in (
            "The shorter pendulum swings faster.",
            "When the two pendulums are released together, the longer pendulum swings faster.",
            "When you release both pendulums together, the shorter pendulum swings twice as fast.",
            "When you release both pendulums separately, the shorter pendulum swings faster.",
            "When you release both pendulums together, the shorter pendulum does not swing faster.",
            "Which one should you release first? When you release both pendulums together, the shorter pendulum swings faster.",
        ):
            self.assertIsNone(direct_process(line, "Pendulums"), line)

    def test_rack_and_pinion_binds_drive_cue_and_reserves_result_hold(self):
        for line, verb in (
            ("The pinion drives the rack in a straight line.", "drives"),
            ("A pinion can drive a rack in a straight line.", "drive"),
            ("The pinion moves the rack linearly.", "moves"),
            ("The pinion pushes the rack in a straight line.", "pushes"),
            ("The pinion makes the rack slide.", "makes"),
            ("The pinion turns, driving the rack in a straight line.", "turns"),
            ("The pinion rotates, moving the rack linearly.", "rotates"),
            ("As the teeth mesh, the pinion drives the rack in a straight line.", "drives"),
        ):
            with self.subTest(verb=verb):
                animation = direct_process(line, "Rack and pinion")
                self.assertEqual(animation["background"], "procedural")
                process = animation["process"]
                self.assertEqual(process["setting"], "rack-and-pinion")
                self.assertEqual(process["cue"], verb)
                shot = {"startMs": 1000, "endMs": 6000, "words": [
                    {"text": verb, "startMs": 3000},
                ]}
                bound = bind_process_cues(animation, shot)["process"]
                self.assertAlmostEqual(bound["timing"][0], .36)
                self.assertEqual(bound["timing"][1], .86)
                self.assertEqual(process["timing"], [.10, .86])
                late_word = {**shot, "words": [{"text": verb, "startMs": 5800}]}
                late = bind_process_cues(animation, late_word)["process"]
                self.assertAlmostEqual(late["timing"][1] - late["timing"][0], .34)
                for invalid in ({"timing": [.7, .9]}, {"cue": "slides"}, {"streams": []}):
                    with self.assertRaisesRegex(ValueError, "bounded drive cue"):
                        validate_process({**process, **invalid})

    def test_rack_and_pinion_requires_explicit_single_simple_drive(self):
        for line in (
            "A rack and pinion are used in this mechanism.",
            "The rack drives the pinion and the pinion turns.",
            "The pinion never moves the rack linearly.",
            "The pinion drives the rack in a straight line to the left.",
            "A 20-tooth pinion moves the rack linearly.",
            "The pinion drives the rack in a straight line through a second gear.",
        ):
            self.assertIsNone(direct_process(line, "Rack and pinion"), line)

    def test_gear_pair_preserves_driver_order_and_binds_drive_cue(self):
        for driver, driven in [(15, 30), (30, 15), (24, 24)]:
            with self.subTest(teeth=(driver, driven)):
                line = f"A {driver}-tooth spur gear drives a {driven}-tooth gear."
                animation = direct_process(line, "Gears")
                process = animation["process"]
                self.assertEqual(process["setting"], "gear-pair")
                self.assertEqual(process["teeth"], [driver, driven])
                shot = {"startMs": 5000, "endMs": 10000, "words": [
                    {"text": "drives", "startMs": 7000},
                ]}
                bound = bind_process_cues(animation, shot)["process"]
                self.assertAlmostEqual(bound["timing"][0], .36)
                self.assertEqual(bound["timing"][1], .88)
                self.assertEqual(process["timing"], [.10, .88])
                with self.assertRaisesRegex(ValueError, "supported tooth counts"):
                    validate_process({**process, "teeth": [driver, True]})

    def test_gear_pair_falls_back_for_unsupported_geometry(self):
        for line in (
            "An 11-tooth gear drives a 30-tooth gear.",
            "A 15-tooth gear drives a 99-tooth gear.",
            "A 15-tooth gear drives the 30-tooth gear clockwise.",
            "A 15-tooth gear drives a 30-tooth gear via a belt.",
            "A 15-tooth gear drives a 30-tooth gear through an idler.",
            "A 15-tooth gear drives a 30-tooth gear, which drives a third gear.",
            "A 15-tooth gear drives a 30-tooth gear in a planetary system.",
            "A small gear drives a larger gear in a planetary system.",
            "A small gear turns a larger gear at half the speed.",
            "A small gear drives a smaller one.",
            "A larger gear drives a smaller gear, reducing speed.",
            "A small gear drives a larger gear, and torque decreases.",
        ):
            self.assertIsNone(direct_process(line, "Gears"), line)

    def test_relative_gear_pair_illustrates_only_spoken_size_order(self):
        for line, size_order, cue in (
            ("A small gear drives a larger one.", [16, 28], "drives"),
            ("A larger gear turns a smaller gear.", [28, 16], "turns"),
        ):
            with self.subTest(line=line):
                process = direct_process(line, "Gears")["process"]
                self.assertEqual(process["setting"], "gear-pair")
                self.assertEqual(process["teeth"], size_order)
                self.assertEqual(process["cue"], cue)
                self.assertEqual(process["illustration"], "relative-size")
                with self.assertRaisesRegex(ValueError, "supported tooth counts"):
                    validate_process({**process, "illustration": "unknown"})

    def test_meshing_cue_reuses_example_pair_without_claiming_a_ratio(self):
        line = "When two gears mesh, the gear ratio determines the mechanical advantage."
        process = direct_process(line, "Gears")["process"]
        self.assertEqual(process["illustration"], "meshing")
        self.assertEqual(process["cue"], "mesh")
        self.assertIsNone(direct_process("Two planetary gears mesh.", "Gears"))

    def test_gear_tooth_count_uses_illustrative_pair_on_spoken_cue(self):
        animation = direct_process("A gear ratio compares the tooth counts.", "Gears")
        process = animation["process"]
        self.assertEqual(process["illustration"], "tooth-count")
        self.assertEqual(process["teeth"], [16, 28])
        bound = bind_process_cues(animation, {"startMs": 1000, "endMs": 6000, "words": [
            {"text": "tooth", "startMs": 3000},
        ]})["process"]
        self.assertAlmostEqual(bound["timing"][0], .36)
        for line in (
            "The gear ratio compares the tooth counts of 12 and 18.",
            "The gear ratio compares the tooth counts in a planetary train.",
            "A gear ratio does not compare the tooth counts.",
        ):
            self.assertIsNone(direct_process(line, "Gears"), line)

    def test_relative_gear_torque_binds_only_matching_spoken_tradeoff(self):
        for line, matches in (
            ("A small gear drives a larger one, which increases torque.", True),
            ("A large gear drives a smaller one, and torque decreases.", True),
            ("A large gear drives a smaller one, which rotates faster.", False),
        ):
            with self.subTest(line=line):
                animation = direct_process(line, "Gears")
                process = animation["process"]
                shot = {"startMs": 1000, "endMs": 6000, "words": [
                    {"text": "torque.", "startMs": 3500},
                ]}
                bound = bind_process_cues(animation, shot)["process"]
                if matches:
                    self.assertEqual(process["torqueCue"], "torque")
                    self.assertEqual(bound["torqueAt"], .5)
                else:
                    self.assertNotIn("torqueAt", bound)

    def test_gear_tradeoff_selects_a_distinct_comparison_on_the_torque_cue(self):
        animation = direct_process(
            "The tradeoff between torque and rotational speed depends on which of the two gears drives.",
            "Gears",
        )
        process = animation["process"]
        self.assertEqual(process["illustration"], "tradeoff")
        bound = bind_process_cues(animation, {"startMs": 1000, "endMs": 6000, "words": [
            {"text": "torque", "startMs": 2250},
        ]})["process"]
        self.assertAlmostEqual(bound["timing"][0], .21)
        with self.assertRaises(ValueError):
            validate_process({**process, "teeth": [28, 16]})

    def test_lever_arm_ratio_and_push_cue(self):
        for geometry, ratio in (
            ("an equal-arm lever", 1),
            ("a first-class lever whose effort arm is twice as long as the load arm", 2),
        ):
            with self.subTest(ratio=ratio):
                line = f"On {geometry}, pushing down on the effort arm lifts the load."
                animation = direct_process(line, "Lever")
                process = animation["process"]
                self.assertEqual(process["setting"], "lever")
                self.assertEqual(process["effortRatio"], ratio)
                shot = {"startMs": 0, "endMs": 5000, "words": [
                    {"text": "pushing", "startMs": 2000},
                ]}
                bound = bind_process_cues(animation, shot)["process"]
                self.assertAlmostEqual(bound["timing"][0], .36)
                self.assertEqual(bound["timing"][1], .86)
                with self.assertRaisesRegex(ValueError, "supported arm ratio"):
                    validate_process({**process, "effortRatio": True})
        animation = direct_process(
            "This lever has equal length arms, and its fulcrum is between the load and the effort. "
            "Pressing down on the effort end raises the load.", "Lever"
        )
        self.assertEqual(animation["process"]["effortRatio"], 1)
        self.assertEqual(animation["process"]["cue"], "pressing")

    def test_lever_falls_back_when_geometry_or_motion_is_ambiguous(self):
        for line in (
            "On a first-class lever, pushing down on the effort arm lifts the load.",
            "On an equal-arm lever, pushing up on the effort arm lifts the load.",
            "On an equal-arm lever, pushing down on the effort arm does not lift the load.",
            "On an equal-arm lever whose effort arm is twice as long as the load arm, "
            "pushing down on the effort arm lifts the load.",
            "The lever has equal-length arms. Pushing down on the effort arm bends it. "
            "Another lever lifts the load.",
        ):
            self.assertIsNone(direct_process(line, "Lever"), line)

    def test_single_pulley_mount_and_pull_cue(self):
        for mount, direction in (("fixed", "down"), ("movable", "up")):
            with self.subTest(mount=mount):
                line = f"With a single {mount} pulley, pulling {direction} on the rope lifts the load."
                animation = direct_process(line, "Single pulley")
                self.assertEqual(animation["background"], "procedural")
                process = animation["process"]
                self.assertEqual(process["setting"], "pulley")
                self.assertEqual(process["mount"], mount)
                self.assertEqual(process["cue"], "pulling")
                self.assertEqual(process["timing"], [.10, .88])
                shot = {"startMs": 1000, "endMs": 7000, "words": [
                    {"text": "pulling", "startMs": 3400},
                ]}
                bound = bind_process_cues(animation, shot)["process"]
                self.assertAlmostEqual(bound["timing"][0], .36)
                self.assertEqual(bound["timing"][1], .88)
                self.assertEqual(bind_process_cues(animation, {**shot, "words": []}), animation)
                late = {**shot, "words": [{"text": "pulling", "startMs": 5200}]}
                late_timing = bind_process_cues(animation, late)["process"]["timing"]
                self.assertAlmostEqual(late_timing[0], .63)
                self.assertAlmostEqual(late_timing[1], .97)
                with self.assertRaisesRegex(ValueError, "bounded pull cue"):
                    validate_process({**process, "timing": [.7, .8]})
                with self.assertRaisesRegex(ValueError, "fixed or movable mount"):
                    validate_process({**process, "mount": "compound"})

    def test_pulley_direction_requires_a_matching_single_wheel_rig(self):
        for line in (
            "With a movable pulley, pulling down on the rope lifts the load.",
            "With a pulley, pulling down on the rope lifts the load.",
            "With a fixed pulley and another pulley, pulling down lifts the load.",
            "With a fixed pulley, pulling down on the rope does not lift the load.",
        ):
            self.assertIsNone(direct_process(line, "Pulley"), line)

    def test_pulley_configuration_change_cuts_between_rigs(self):
        lines = (
            "With a fixed pulley, pulling down on the rope lifts the load.",
            "With a fixed pulley, pulling down raises the weight.",
            "With a movable pulley, pulling up on the rope lifts the load.",
            "With a fixed pulley and a movable pulley, pulling down on the rope lifts the load.",
        )
        scenes = [{"narration": line, "motion": "flow", "label": "Pulley"} for line in lines]
        directions = direct_sequence(scenes, "Pulleys", [{"blendMs": 170}] * len(scenes))
        self.assertEqual([direction["blendMs"] for direction in directions], [170, 170, 0, 0])
        self.assertEqual(directions[0]["process"]["labels"][0]["position"], [.80, .302])
        self.assertEqual(directions[1]["process"]["labels"][0]["position"], [.5, .204])

    def test_pulley_support_forces_follow_the_lift_and_spoken_half(self):
        line = ("With a movable pulley, two rope strands share the weight. "
                "Ideally, half the load's weight in pulling force holds it steady.")
        direction = direct_process(line, "")
        shot = {"startMs": 0, "endMs": 6000, "words": [
            {"text": "share", "startMs": 1200}, {"text": "half", "startMs": 3600},
        ]}
        process = bind_process_cues(direction, shot)["process"]
        self.assertEqual(process["view"], "strand-forces")
        self.assertAlmostEqual(process["timing"][0], .10)
        self.assertLessEqual(process["timing"][1], process["forceAt"])
        self.assertEqual(process["forceAt"], .60)
        validate_process(process)
        with self.assertRaises(ValueError):
            validate_process({**process, "mount": "fixed"})
        self.assertIsNone(direct_process(line.replace("half", "a third of"), ""))

    def test_pulley_force_view_holds_only_an_adjacent_completed_lift(self):
        lift = direct_process("With a movable pulley, pulling up on the rope lifts the load.", "")
        forces = direct_process(
            "With a movable pulley, two rope strands share the weight. "
            "Ideally, half the load's weight in pulling force holds it steady.", "",
        )
        for duration, gap, blend, matches in (
            (6000, 0, 0, True),
            (200, 0, 0, False),
            (6000, 300, 0, False),
            (6000, 0, 170, False),
        ):
            with self.subTest(duration=duration, gap=gap, blend=blend):
                start = duration + gap
                shots = [
                    {"id": "lift", "startMs": 0, "endMs": duration, "words": []},
                    {"id": "forces", "startMs": start, "endMs": start + 6000, "words": [
                        {"text": "half", "startMs": start + 3600},
                    ]},
                ]
                bind_sequence_cues(shots, {"lift": lift, "forces": {**forces, "blendMs": blend}}, 30)
                process = shots[1]["animation"]["process"]
                self.assertEqual(process.get("holdPreviousLift", False), matches)
                self.assertEqual(process["forceAt"], .60)
        self.assertNotIn("holdPreviousLift", forces["process"])

    def test_two_pulleys_redirect_a_downward_pull_to_the_movable_load(self):
        line = "With a fixed pulley and a movable pulley, pulling down on the rope lifts the load."
        animation = direct_process(line, "Pulley")
        self.assertEqual(animation["process"]["mount"], "redirected-movable")
        bound = bind_process_cues(animation, {"startMs": 0, "endMs": 5000, "words": [
            {"text": "pulling", "startMs": 1500},
        ]})["process"]
        self.assertAlmostEqual(bound["timing"][0], .26)
        reverse = line.replace("a fixed pulley and a movable pulley", "a movable pulley and a fixed pulley")
        self.assertEqual(direct_process(reverse, "Pulley"), animation)
        self.assertIsNone(direct_process(line.replace("down", "up"), "Pulley"))
        self.assertIsNone(direct_process(line.replace("on the rope", "through a third pulley"), "Pulley"))
        self.assertIsNone(direct_process(line + " The travel ratio is 1:1.", "Pulley"))

    def test_redirected_pulley_accepts_explicit_upper_and_lower_roles(self):
        line = ("The upper wheel is fixed, while the lower movable pulley carries the load. "
                "The free end of the rope is pulled down.")
        animation = direct_process(line, "Pulleys")
        self.assertEqual(animation["process"]["mount"], "redirected-movable")
        self.assertEqual(animation["process"]["cue"], "pulled")
        for incompatible in (
            line.replace("is fixed", "moves"),
            line.replace("pulled down", "pulled up"),
            line.replace("free end", "load"),
            line + " Then the free end is pulled up.",
        ):
            self.assertIsNone(direct_process(incompatible, "Pulleys"), incompatible)

    def test_equal_rope_travel_compares_fixed_and_movable_load_rise(self):
        line = ("For the same rope travel, the load rises just as far with a fixed pulley "
                "and half as far with a movable pulley.")
        animation = direct_process(line, "Pulleys")
        self.assertEqual(animation["process"]["mount"], "comparison")
        shot = {"startMs": 1000, "endMs": 7000, "words": [
            {"text": "rises", "startMs": 3400},
        ]}
        process = bind_process_cues(animation, shot)["process"]
        self.assertAlmostEqual(process["timing"][0], .36)
        self.assertEqual(process["timing"][1], .88)
        inverse_order = ("With the same rope travel, a single movable pulley raises the load half the distance, "
                         "while a fixed pulley raises it the full distance.")
        reversed_animation = direct_process(inverse_order, "Pulleys")
        self.assertEqual(reversed_animation["process"]["mount"], "comparison")
        self.assertEqual(reversed_animation["process"]["cue"], "raises")
        for incompatible in (
            line.replace("half", "twice"),
            line.replace("same", "different"),
            line.replace("fixed pulley", "fixed and movable pulley"),
            line[:-1] + "?",
        ):
            self.assertIsNone(direct_process(incompatible, "Pulleys"))

    def test_puddle_evaporation_lowers_the_liquid_surface(self):
        animation = direct_process(
            "Water evaporates from the surface of a puddle.", "Puddle drying"
        )
        process = animation["process"]
        self.assertEqual(animation["background"], "procedural")
        self.assertEqual(process["setting"], "liquid-level")
        self.assertNotIn("streams", process)
        self.assertLess(*process["level"]["range"])
        self.assertEqual(process["level"]["cue"], "evaporates")
        with self.assertRaisesRegex(ValueError, "receding liquid surface"):
            validate_process({**process, "level": {**process["level"], "range": [.55, .48]}})
        self.assertIsNone(direct_process("Water evaporates from the surface of the ocean.", "Ocean"))

    def test_growth_and_evaporation_use_opposite_size_changes(self):
        scene = direct_process(
            "Condensation adds new droplets and drier air makes droplets evaporate.",
            "Droplet balance",
        )["process"]
        self.assertEqual(scene["setting"], "droplet-comparison")
        for stream in scene["streams"][:2]:
            self.assertLess(*stream["radii"])
            self.assertEqual(stream["cue"], "condensation")
        for stream in scene["streams"][2:]:
            self.assertGreater(*stream["radii"])
            self.assertEqual(stream["cue"], "drier")
        for stream in scene["streams"]:
            self.assertEqual(stream["form"], "droplet")
            self.assertEqual(stream["path"], [stream["path"][0]] * 3)

    def test_condensing_droplets_enlarge_at_persistent_centers(self):
        growth = direct_process(
            "Droplets get larger as water vapor condenses around them.", "Lens on glass"
        )["process"]
        nucleation = direct_process(
            "Water vapor condenses around airborne particles.", "Nucleation"
        )["process"]
        self.assertEqual(growth["setting"], "macro")
        self.assertFalse(growth.get("nuclei"))
        self.assertTrue(nucleation["nuclei"])
        for drop, nucleus in zip(growth["streams"], nucleation["streams"], strict=True):
            self.assertEqual(drop["form"], nucleus["form"])
            self.assertEqual(nucleus["form"], "droplet")
            self.assertEqual(drop["path"], nucleus["path"])
            self.assertEqual(nucleus["path"], [nucleus["path"][0]] * 3)
            self.assertEqual(nucleus["radii"][-1], drop["radii"][0])
            self.assertEqual(nucleus["cue"], "condenses")
            self.assertLess(*drop["radii"])
            self.assertEqual(drop["cue"], "larger")
        with self.assertRaises(ValueError):
            validate_process({**growth, "setting": "sky"})
        nucleus = nucleation["streams"][0]
        with self.assertRaises(ValueError):
            validate_process({**nucleation, "streams": [{**nucleus, "path": [[.25, .39], [.5, .4], [.75, .39]]}]})

    def test_channel_comparison_requires_water_context_and_varies_speed(self):
        narration = "The steeper the gradient, the faster the flow."
        self.assertIsNone(direct_process(narration, "Traffic"))
        animation = direct_process(narration, "Aqueduct")
        process = animation["process"]
        gentle, steep = process["streams"]
        self.assertLess(steep["timing"][1], gentle["timing"][1])
        self.assertTrue(all(stream["repeat"] for stream in (gentle, steep)))
        self.assertEqual(gentle["path"][0][0], steep["path"][0][0])
        self.assertEqual(gentle["path"][-1][0], steep["path"][-1][0])
        shot = {"startMs": 1000, "endMs": 5000, "words": [
            {"text": "faster", "startMs": 2800},
        ]}
        bound = bind_process_cues(animation, shot)["process"]
        self.assertAlmostEqual(bound["flowRelease"]["at"], .27)
        self.assertEqual(bound["streams"], process["streams"])
        self.assertEqual(process["flowRelease"]["at"], .25)
        self.assertEqual(bind_process_cues(animation, {**shot, "words": []}), animation)
        with self.assertRaisesRegex(ValueError, "shared flow release"):
            validate_process({**process, "streams": [steep, gentle]})

    def test_channel_grade_guide_compares_elevations_on_the_downhill_cue(self):
        animation = direct_process(
            "Rainwater is collected, and water flows downhill to the ditch.", "Drainage"
        )
        process = animation["process"]
        stream, = process["streams"]
        self.assertTrue(stream["repeat"])
        self.assertEqual(process["grade"]["cue"], "downhill")
        shot = {"startMs": 1000, "endMs": 5000, "words": [
            {"text": "downhill", "startMs": 3800},
        ]}
        self.assertAlmostEqual(bind_process_cues(animation, shot)["process"]["grade"]["at"], .7)
        fallback = bind_process_cues(animation, {**shot, "words": []})["process"]
        self.assertEqual(fallback["grade"], process["grade"])
        self.assertNotIn("grade", direct_process(
            "Gravity drives water along the gradient.", "Drainage"
        )["process"])
        level = [[.12, .46], [.5, .46], [.88, .46]]
        with self.assertRaisesRegex(ValueError, "descending channel"):
            validate_process({**process, "streams": [{**stream, "path": level}]})

    def test_buried_conduits_keep_flow_visible_in_a_terrain_cutaway(self):
        animation = direct_process(
            "The irrigation pipes are buried underground and follow the terrain.",
            "Field irrigation",
        )
        process = animation["process"]
        stream, = process["streams"]
        self.assertEqual(process["setting"], "channel")
        self.assertEqual(stream["construction"], "buried")
        self.assertTrue(stream["repeat"])
        self.assertLess(stream["path"][0][1], stream["path"][-1][1])
        bound = bind_process_cues(animation, {
            "startMs": 1000, "endMs": 6000, "words": [{"text": "buried", "startMs": 2050}],
        })["process"]
        self.assertAlmostEqual(bound["cutaway"]["timing"][0], .165)
        self.assertGreater(bound["labels"][1]["at"], bound["cutaway"]["timing"][1])
        with self.assertRaisesRegex(ValueError, "timed cutaway"):
            validate_process({**process, "streams": [{**stream, "construction": "arches"}]})
        self.assertIsNone(direct_process(
            "The fibre conduits are buried beneath a road.", "Fibre network"
        ))

    def test_bridge_and_pressure_conduit_share_a_valley_comparison(self):
        line = "Water crosses valleys on bridges or through high-pressure conduits."
        process = direct_process(line, "Irrigation supply")["process"]
        bridge, pipe = process["streams"]
        self.assertEqual((bridge["construction"], pipe["construction"]), ("arches", "valley-pipe"))
        inlet, bend, outlet = pipe["path"]
        midpoint_y = (inlet[1] + 2 * bend[1] + outlet[1]) / 4
        self.assertLess(inlet[1], outlet[1])
        self.assertLess(outlet[1], midpoint_y)
        self.assertEqual([label["cue"] for label in process["labels"]], ["bridges", "pressure"])
        for start_ms, expected in [(760, .76), (990, .82)]:
            bound = bind_process_cues({"process": process}, {
                "startMs": 0, "endMs": 1000,
                "words": [{"startMs": 395, "text": "bridges"},
                          {"startMs": start_ms, "text": "high-pressure"}],
            })["process"]
            self.assertEqual(bound["bridgeTrace"]["at"], .395)
            self.assertEqual(bound["pressureTrace"]["at"], expected)
        self.assertEqual(process["bridgeTrace"]["at"], .45)
        self.assertEqual(process["pressureTrace"]["at"], .68)
        singular = direct_process(line.replace("bridges", "a bridge"), "Irrigation supply")
        self.assertEqual(singular["process"]["bridgeTrace"]["cue"], "bridge")
        with self.assertRaisesRegex(ValueError, "bounded cue"):
            validate_process({**process, "bridgeTrace": {"at": -.1, "cue": "bridges"}})
        with self.assertRaisesRegex(ValueError, "bounded cue"):
            validate_process({**process, "pressureTrace": {"at": .99, "cue": "pressure"}})
        with self.assertRaisesRegex(ValueError, "one bridge"):
            validate_process({**process, "streams": [pipe]})
        with self.assertRaisesRegex(ValueError, "dip below"):
            validate_process({**process, "streams": [
                bridge, {**pipe, "path": [outlet, bend, inlet]},
            ]})
        self.assertIsNone(direct_process(
            "High-pressure gas crosses valleys on bridges.", "Gas distribution"
        ))

    def test_water_delivery_uses_a_fixed_route_between_source_and_settlement(self):
        animation = direct_process(
            "The canal carries water from a reservoir to a nearby village.", "Local supply"
        )
        process = animation["process"]
        stream, = process["streams"]
        self.assertEqual(process["setting"], "water-route")
        self.assertTrue(stream["repeat"])
        self.assertGreater(stream["path"][-1][0], stream["path"][0][0])
        self.assertEqual(process["routeFill"]["cue"], "village")
        shot = {"startMs": 1000, "endMs": 6000, "words": [
            {"text": "water", "startMs": 2500},
            {"text": "village.", "startMs": 4800},
        ]}
        bound, = bind_process_cues(animation, shot)["process"]["streams"]
        self.assertAlmostEqual(bound["timing"][0], .14)
        self.assertAlmostEqual(bound["timing"][1], .76)
        fallback, = bind_process_cues(animation, {**shot, "words": []})["process"]["streams"]
        self.assertEqual(fallback["timing"], [0, .68])
        early, = bind_process_cues(animation, {**shot, "words": [
            {"text": "village", "startMs": 1000},
            {"text": "water", "startMs": 5900},
        ]})["process"]["streams"]
        self.assertAlmostEqual(early["timing"][1] - early["timing"][0], .18)
        with self.assertRaisesRegex(ValueError, "arrival cue"):
            validate_process({**process, "routeFill": {"cue": "not a word"}})
        self.assertIsNone(direct_process(
            "The pipes carry water from a town into a river.", "Drainage"
        ))
        for changes in ({"repeat": False}, {"path": [[.01, .3], [.5, .4], [.8, .5]]}):
            with self.subTest(changes=changes):
                with self.assertRaisesRegex(ValueError, "continuous stream"):
                    validate_process({**process, "streams": [{**stream, **changes}]})

    def test_stone_channel_follows_terrain_with_continuous_water(self):
        narration = "The channel was made of stone and followed the terrain."
        process = direct_process(narration, "Farm irrigation")["process"]
        stream, = process["streams"]
        self.assertEqual(process["setting"], "channel")
        self.assertEqual(stream["construction"], "open-masonry")
        self.assertTrue(stream["repeat"])
        self.assertEqual(sorted(point[1] for point in stream["path"]),
                         [point[1] for point in stream["path"]])
        label, = process["labels"]
        self.assertEqual(label["cue"], "stone")
        self.assertIsNone(direct_process(narration, "Road engineering"))
        self.assertIsNone(direct_process(
            "The irrigation channel was made of plastic and followed the terrain.", "Supply"
        ))

    def test_gravity_fed_aqueduct_can_open_with_a_lit_crossing(self):
        narration = "Gravity carries water along the aqueduct."
        process = direct_process(narration, "Water supply")["process"]
        self.assertEqual(process["streams"][0]["construction"], "arches")
        self.assertIn("terrainLight", process)
        self.assertEqual(process["labels"][0]["cue"], "water")
        self.assertIsNone(direct_process(
            "The aqueduct supplied water to the city.", "Water supply"
        ))
        with self.assertRaisesRegex(ValueError, "Terrain light"):
            validate_process({**process, "terrainLight": [1.1, .4]})

    def test_light_scattering_is_composed_from_the_spoken_material_and_action(self):
        animation = direct_process(
            "In fog, small water droplets scatter light from a street lamp.", "Fog"
        )
        process = animation["process"]
        self.assertEqual(animation["background"], "procedural")
        self.assertEqual(process["target"]["material"], "droplets")
        self.assertGreater(process["target"]["revealRadius"], 0)
        self.assertEqual(process["cue"], "scatter")
        self.assertGreater(len({tuple(ray[2]) for ray in process["rays"]}), 1)
        self.assertIsNone(direct_process(
            "Water droplets form on the glass, and a rough wall scatters light.", "Optics"
        ))
        self.assertIsNone(direct_process(
            "A curved mirror reflects light onto the wall.", "Optics"
        ))
        isolated = direct_process("Water droplets scatter light across the room.", "Optics")
        self.assertNotIn("revealRadius", isolated["process"]["target"])

    def test_plane_mirror_uses_equal_incoming_and_outgoing_angles(self):
        process = direct_process(
            "A plane mirror reflects a beam of light.", "Reflection"
        )["process"]
        self.assertEqual(process["target"]["material"], "mirror")
        for origin, impact, exit in process["rays"]:
            self.assertAlmostEqual(impact[0] - origin[0], exit[0] - impact[0])
            self.assertEqual(origin[1], exit[1])
            self.assertEqual(impact[1], process["target"]["position"][1])

    def test_air_to_water_ray_refracts_toward_the_normal(self):
        animation = direct_process(
            "Light bends as it passes from air into water.", "Light at a surface"
        )
        process = animation["process"]
        self.assertEqual(process["target"]["material"], "water-surface")
        (x0, y0), (x1, y1), (x2, y2) = process["rays"][0]
        self.assertEqual([x1, y1], process["target"]["position"])
        self.assertLess(y0, y1)
        self.assertLess(y1, y2)
        run_air, run_water = (x1 - x0) * 9 / 16, (x2 - x1) * 9 / 16
        self.assertAlmostEqual(run_air / hypot(run_air, y1 - y0),
                               1.333 * run_water / hypot(run_water, y2 - y1))
        for wrong_x in ((x1 + x2) / 2, .95):
            with self.subTest(wrong_x=wrong_x), self.assertRaisesRegex(ValueError, "Snell"):
                validate_process({**process, "rays": [[[x0, y0], [x1, y1], [wrong_x, y2]]]})

    def test_underwater_rays_distinguish_emergence_and_total_internal_reflection(self):
        emerging = direct_process(
            "Light bends as it passes from water into air.", "Emergence"
        )["process"]
        reflection = direct_process(
            "Light undergoes total internal reflection at the water-air interface.", "Reflection"
        )
        reflected = reflection["process"]
        self.assertEqual(emerging["target"], reflected["target"])
        self.assertEqual(emerging["interfaceAction"], "emergence")
        self.assertEqual(reflected["interfaceAction"], "total-reflection")
        for process, expected_sine in ((emerging, .5), (reflected, 3 ** .5 / 2)):
            (x0, y0), (x1, y1), (x2, y2) = process["rays"][0]
            self.assertGreater(y0, y1)
            run_in, run_out = (x1 - x0) * 9 / 16, (x2 - x1) * 9 / 16
            self.assertAlmostEqual(run_in / hypot(run_in, y0 - y1), expected_sine)
            if process is emerging:
                self.assertLess(y2, y1)
                self.assertAlmostEqual(run_out / hypot(run_out, y2 - y1), 1.333 * expected_sine)
            else:
                self.assertEqual(y0, y2)
                self.assertAlmostEqual(run_in, run_out)
        for process, wrong_action in ((emerging, "total-reflection"), (reflected, "emergence")):
            with self.assertRaises(ValueError):
                validate_process({**process, "interfaceAction": wrong_action})
        with self.assertRaisesRegex(ValueError, "above the critical angle"):
            origin, impact, exit_point = reflected["rays"][0]
            validate_process({**reflected, "rays": [[origin, impact, [.9, exit_point[1]]]]})
        bound = bind_process_cues(reflection, {"startMs": 1000, "endMs": 7000, "words": [
            {"text": "total", "startMs": 3700},
        ]})["process"]
        self.assertAlmostEqual(bound["labels"][-1]["at"], .45)
        start, end = bound["timing"]
        self.assertAlmostEqual(start + .36 * (end - start), .45)
        for line in (
            "Light undergoes total internal reflection in glass.",
            "Light does not undergo total internal reflection at the water-air interface.",
            "Light undergoes total internal reflection at the water-air interface at 55 degrees.",
        ):
            with self.subTest(line=line):
                self.assertIsNone(direct_process(line, "Reflection"))

    def test_refraction_phrasing_and_distinct_optics_cuts(self):
        lines = [
            "Light rays bend when they cross from air to water.",
            "As light passes from air into water, it bends.",
            "As light rays travel from water to air, they refract.",
            "Light undergoes total internal reflection at the water-air boundary.",
            "A convex lens brings parallel rays to a focus.",
            "A concave lens spreads parallel rays apart.",
        ]
        scenes = [{"narration": line, "motion": "flow", "label": "Light"} for line in lines]
        directions = direct_sequence(scenes, "Refraction", [{"blendMs": 170}] * len(scenes))
        self.assertEqual([row["blendMs"] for row in directions], [170, 170, 0, 0, 0, 0])
        self.assertEqual([row["process"]["cue"] for row in directions], [
            "bend", "bends", "refract", "total", "brings", "spreads",
        ])
        self.assertEqual(directions[0]["process"]["rays"], directions[1]["process"]["rays"])
        for line in (
            "When light travels from air to water, it does not bend.",
            "When light travels from water to air, the pipe bends.",
            "Light travels straight through from air to water without bending.",
            "Light bends as it passes from air to water at twenty degrees.",
            "When light passes from water to air, it bends at 20°.",
        ):
            with self.subTest(line=line):
                self.assertIsNone(direct_process(line, "Refraction"))

    def test_fiber_traps_a_ray_through_three_equal_angle_reflections(self):
        line = "Light travels down an optical fiber by total internal reflection."
        direction = direct_process(line, "Optical fiber")
        process = direction["process"]
        self.assertEqual(process["target"]["material"], "optical-fiber")
        ray = process["rays"][0]
        for i, (a, b) in enumerate(zip(ray, ray[1:])):
            self.assertAlmostEqual((b[1] - a[1]) / (b[0] - a[0]), (-1) ** (i + 1) * .1)
        bound = bind_process_cues(direction, {"startMs": 0, "endMs": 6000, "words": [
            {"text": "total", "startMs": 2400},
        ]})["process"]
        start, end = bound["timing"]
        fraction = .8 * (ray[1][0] - ray[0][0]) / (ray[-1][0] - ray[0][0])
        self.assertAlmostEqual(start + fraction * (end - start), .4)
        with self.assertRaisesRegex(ValueError, "equal angles"):
            validate_process({**process, "rays": [[*ray[:-1], [.93, ray[-1][1]]]]})
        for unsupported in (
            line.replace("travels", "never travels"),
            line.replace("total internal", "diffuse"),
            line.replace("optical fiber", "pool of water"),
        ):
            self.assertIsNone(direct_process(unsupported, "Optical fiber"))

    def test_parallel_glass_refracts_twice_and_preserves_the_external_direction(self):
        line = "Light bends as it passes through a parallel-sided glass slab."
        animation = direct_process(line, "Glass refraction")
        process = animation["process"]
        self.assertEqual(process["target"]["material"], "glass-slab")
        origin, entry, departure, emerged = process["rays"][0]
        slopes = [(b[0] - a[0]) / (b[1] - a[1])
                  for a, b in zip(process["rays"][0], process["rays"][0][1:])]
        self.assertLess(slopes[1], slopes[0])
        self.assertAlmostEqual(slopes[2], slopes[0])
        self.assertLess(emerged[0], origin[0] + slopes[0] * (emerged[1] - origin[1]))
        with self.assertRaisesRegex(ValueError, "parallel external rays"):
            validate_process({**process, "rays": [[origin, entry, departure, [.98, emerged[1]]]]})
        bound = bind_process_cues(animation, {"startMs": 0, "endMs": 6000, "words": [
            {"text": "bends", "startMs": 2700},
        ]})["process"]
        start, end = bound["timing"]
        self.assertAlmostEqual(start + .36 * (end - start), .45)
        for unsupported in (line.replace("parallel-sided glass slab", "glass prism"),
                            line.replace(".", " at 45 degrees.")):
            self.assertIsNone(direct_process(unsupported, "Glass refraction"))

    def test_converging_lens_brings_parallel_rays_to_one_axial_focus(self):
        line = "A convex lens brings parallel light rays to a focus."
        animation = direct_process(line, "Lens")
        process = animation["process"]
        self.assertEqual(process["target"]["material"], "converging-lens")
        x, axis = process["target"]["position"]
        focus = process["rays"][0][2]
        self.assertGreater(focus[0], x)
        self.assertEqual(focus[1], axis)
        for origin, entry, exit_point in process["rays"]:
            self.assertEqual(origin[1], entry[1])
            self.assertEqual(entry[0], x)
            self.assertEqual(exit_point, focus)
        origin, entry, _ = process["rays"][-1]
        for bad_ray in (
            [origin, entry, [focus[0], axis + .02]],
            [[origin[0], origin[1] - .03], entry, focus],
        ):
            with self.assertRaisesRegex(ValueError, "parallel rays and an axial focus"):
                validate_process({**process, "rays": [*process["rays"][:2], bad_ray]})
        bound = bind_process_cues(animation, {"startMs": 0, "endMs": 6000, "words": [
            {"text": "brings", "startMs": 2400},
            {"text": "focus", "startMs": 3720},
        ]})["process"]
        start, end = bound["timing"]
        self.assertAlmostEqual(start + .36 * (end - start), .4)
        self.assertAlmostEqual(start + (.36 + .44 * bound["focusTravel"]) * (end - start), .62)
        self.assertIsNotNone(direct_process(
            "A converging lens focuses parallel rays of light.", "Lens",
        ))
        for unsupported in (
            "A convex lens focuses rays from a nearby candle.",
            "A concave lens brings parallel light rays to a focus.",
            "A convex lens brings parallel light rays to a focus 20 centimetres away.",
            "A convex lens brings parallel light rays to a focus underwater.",
            "A convex lens cannot bring parallel light rays to a focus.",
        ):
            with self.subTest(line=unsupported):
                self.assertIsNone(direct_process(unsupported, "Lens"))

    def test_diverging_lens_extends_parallel_rays_back_to_a_virtual_focus(self):
        animation = direct_process("A concave lens spreads parallel light rays apart.", "Lens")
        process = animation["process"]
        self.assertEqual(process["target"]["material"], "diverging-lens")
        x, axis = process["target"]["position"]
        focus_x = process["target"]["virtualFocusX"]
        self.assertLess(focus_x, x)
        for origin, entry, exit_point in process["rays"]:
            self.assertEqual(origin[1], entry[1])
            self.assertEqual(entry[0], x)
            outgoing_slope = (exit_point[1] - entry[1]) / (exit_point[0] - x)
            self.assertAlmostEqual(entry[1] + outgoing_slope * (focus_x - x), axis)
        bound = bind_process_cues(animation, {"startMs": 0, "endMs": 6000, "words": [
            {"text": "spreads", "startMs": 2400},
        ]})["process"]
        start, end = bound["timing"]
        self.assertAlmostEqual(start + .36 * (end - start), .4)
        origin, entry, exit_point = process["rays"][0]
        bad_ray = [origin, entry, [exit_point[0], axis]]
        with self.assertRaisesRegex(ValueError, "backward axial focus"):
            validate_process({**process, "rays": [bad_ray, *process["rays"][1:]]})
        for unsupported in (
            "A concave lens spreads light from a nearby lamp apart.",
            "A concave lens spreads parallel rays apart underwater.",
            "A concave lens cannot spread parallel rays apart.",
        ):
            with self.subTest(line=unsupported):
                self.assertIsNone(direct_process(unsupported, "Lens"))

    def test_cloud_scattering_can_return_to_a_wide_view_during_the_vapor_clause(self):
        animation = direct_process(
            "Droplets scatter light to make the cloud visible. Water vapor is still invisible.",
            "Visible cloud",
        )
        shot = {"startMs": 2000, "endMs": 9000, "words": [
            {"text": "scatter", "startMs": 4800}, {"text": "vapor", "startMs": 7040},
        ]}
        bound = bind_process_cues(animation, shot)["process"]
        self.assertAlmostEqual(bound["wideView"]["at"], .72)
        start, end = bound["timing"]
        self.assertGreaterEqual(bound["wideView"]["at"], start + .36 * (end - start) + .18)
        self.assertNotIn("wideView", direct_process(
            "Droplets in fog scatter light. Water vapor is still invisible.", "Fog"
        )["process"])
        with self.assertRaisesRegex(ValueError, "wide optics view"):
            validate_process({**bound, "wideView": {**bound["wideView"], "at": .3}})

    def test_optics_validation_rejects_invalid_paths_and_timing(self):
        process = direct_process("A flat mirror reflects light.", "Reflection")["process"]
        for field, value in (
            ("rays", []), ("rays", process["rays"] * 3),
            ("rays", [[[.1, .1], [.1, .1], [.4, .4]]]),
            ("rays", [[[.1, .1], [.2, .2], [1.1, .4]]]),
            ("timing", [.6, .9]), ("target", {"material": "prism", "position": [.5, .5]}),
            ("target", {**process["target"], "revealRadius": .15}),
            ("target", {"material": "droplets", "position": [.5, .5], "revealRadius": .9}),
        ):
            with self.subTest(field=field, value=value):
                with self.assertRaises(ValueError):
                    validate_process({**process, field: value})

    def test_first_light_impact_aligns_with_a_spoken_cue_when_space_allows(self):
        animation = direct_process("A flat mirror reflects light.", "Reflection")
        original = deepcopy(animation)
        shot = {
            "startMs": 2000, "endMs": 7000,
            "words": [{"text": "reflects", "startMs": 4600}],
        }
        process = bind_process_cues(animation, shot)["process"]
        start, end = process["timing"]
        self.assertAlmostEqual(start + (end - start) * .36, .52)
        self.assertAlmostEqual(process["labels"][1]["at"], .52)
        self.assertEqual(animation, original)
        self.assertEqual(bind_process_cues(animation, {**shot, "words": []}), animation)

    def test_an_air_parcel_rises_and_then_expands_on_its_own_cue(self):
        animation = direct_process(
            "As air rises, it expands and cools because of the lower pressure aloft.",
            "Rising air",
        )
        original = deepcopy(animation)
        shot = {
            "startMs": 1000, "endMs": 6000,
            "words": [
                {"text": "rises", "startMs": 2200},
                {"text": "expands", "startMs": 3500},
                {"text": "cools", "startMs": 4100},
            ],
        }
        process = bind_process_cues(animation, shot)["process"]
        parcel, = process["streams"]
        start, end = parcel["timing"]
        self.assertEqual(parcel["form"], "parcel")
        self.assertIs(parcel["pressureArrows"], True)
        self.assertGreater(parcel["path"][0][1], parcel["path"][-1][1])
        self.assertLess(*parcel["radii"])
        self.assertAlmostEqual(start, .08)
        self.assertAlmostEqual(start + (end - start) * parcel["transformAt"], .44)
        self.assertAlmostEqual(start + (end - start) * parcel["cooling"]["at"], .62)
        self.assertEqual(process["labels"][1]["at"], .5)
        self.assertEqual(process["labels"][2]["at"], .62)
        self.assertEqual(animation, original)
        self.assertEqual(bind_process_cues(animation, {**shot, "words": []}), animation)
        for changes in ({"repeat": True}, {"radii": [32, 110]}, {"colorEnd": ""},
                        {"pressureArrows": "yes"}, {"path": list(reversed(parcel["path"]))},
                        {"cooling": {"at": .12, "cue": "cools"}}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    validate_process({**process, "streams": [{**parcel, **changes}]})

    def test_rising_air_shots_share_a_bounded_light_position(self):
        lift = direct_process("Rising air carries water vapor.", "Rising air")["process"]
        parcel = direct_process(
            "As air rises, it expands and cools due to lower pressure.", "Expansion"
        )["process"]
        self.assertEqual(lift["terrainLight"], parcel["terrainLight"])
        airflow, = lift["streams"]
        self.assertEqual(airflow["form"], "airflow")
        self.assertEqual(airflow["cue"], "rising")
        self.assertNotIn("cloudBank", lift)
        validate_process({key: value for key, value in lift.items() if key != "terrainLight"})
        for change in ({"setting": "sky"}, {"terrainLight": None}, {"terrainLight": [1.01, .42]}):
            with self.subTest(change=change):
                with self.assertRaisesRegex(ValueError, "Terrain light"):
                    validate_process({**lift, **change})

    def test_rising_air_only_shows_nuclei_when_the_narration_mentions_them(self):
        lift = direct_process(
            "How does vapor turn into a cloud? As air rises, it carries tiny particles such as dust.",
            "Rising air",
        )["process"]
        airflow, particles = lift["streams"]
        self.assertEqual(airflow["path"], particles["path"])
        self.assertNotIn("form", particles)
        self.assertEqual(particles["cue"], "carries")
        self.assertEqual(lift["labels"][1]["text"], "Airborne particles")
        self.assertIn("cloudBank", lift)
        with self.assertRaisesRegex(ValueError, "cloud bank"):
            validate_process({**lift, "cloudBank": [.9, .238]})
        with self.assertRaisesRegex(ValueError, "stream geometry"):
            validate_process({**lift, "streams": [
                {**airflow, "path": list(reversed(airflow["path"]))}, particles,
            ]})

    def test_explicitly_negated_mechanism_uses_fallback(self):
        for line in (
            "Water does not evaporate from the surface of the lake.",
            "Water doesn't evaporate from this puddle.",
        ):
            self.assertIsNone(direct_process(line, "Evaporation"))

    def test_geometry_and_work_bounds(self):
        process = direct_process(
            "The air reaches its dew point and water vapor condenses.", "Cooling air"
        )["process"]
        for field, value in (
            ("path", [[0, 0]]), ("spread", [0, float("nan")]),
            ("count", 121), ("radii", [0, 3]), ("timing", [.4, .4]),
            ("color", "#xyxyxy"), ("transformAt", 1)
        ):
            with self.subTest(field=field):
                invalid = deepcopy(process)
                invalid["streams"][0][field] = value
                with self.assertRaises(ValueError):
                    validate_process(invalid)

    def test_label_target_must_be_on_screen(self):
        animation = direct_process(
            "Water vapor condenses into droplets around airborne particles.",
            "Droplet formation",
        )
        process = animation["process"]
        self.assertEqual(len(process["labels"]), 2)
        process["labels"][0]["target"] = [0, 1.2]
        with self.assertRaises(ValueError):
            validate_process(process)

    def test_cues_use_the_first_spoken_occurrence_and_keep_the_plan_immutable(self):
        animation = direct_process(
            "The air reaches its dew point and water vapor condenses.", "Cooling air"
        )
        original = deepcopy(animation)
        shot = {
            "startMs": 2000, "endMs": 7000,
            "words": [{"text": "Dew,", "startMs": 3000}, {"text": "dew", "startMs": 5000}],
        }
        bound = bind_process_cues(animation, shot)
        self.assertEqual(bound["process"]["labels"][0]["at"], .2)
        self.assertEqual(bound["process"]["cooling"]["at"], .2)
        self.assertEqual(animation, original)
        self.assertEqual(bind_process_cues(animation, {**shot, "words": []}), animation)

    def test_dew_point_uses_air_temperature_and_distinct_droplet_growth(self):
        process = direct_process(
            "At the dew point, water vapor can condense into droplets.", "Cooling test"
        )["process"]
        self.assertEqual(process["setting"], "cooling")
        self.assertNotIn("boundary", process)
        for stream in process["streams"]:
            self.assertEqual(stream["form"], "droplet")
            self.assertEqual(stream["cue"], "condense")
            self.assertLess(*stream["radii"])
        with self.assertRaisesRegex(ValueError, "bounded threshold"):
            validate_process({**process, "cooling": {"at": 0, "cue": "dew"}})

    def test_cooling_droplets_wait_for_both_the_threshold_and_condensation(self):
        animation = direct_process(
            "At the dew point, water vapor can condense into droplets.", "Cooling test"
        )
        for condense, expected in [(2700, .36), (4250, .65)]:
            with self.subTest(condense=condense):
                shot = {
                    "startMs": 1000, "endMs": 6000,
                    "words": [{"text": "dew", "startMs": 2800},
                              {"text": "condense", "startMs": condense}],
                }
                bound = bind_process_cues(animation, shot)["process"]
                self.assertTrue(all(s["timing"][0] == expected for s in bound["streams"]))

    def test_liquid_level_cue_keeps_time_for_result(self):
        animation = direct_process(
            "Water evaporates from the surface of a puddle.", "Puddle drying"
        )
        shot = {
            "startMs": 2000, "endMs": 7000,
            "words": [{"text": "evaporates", "startMs": 6950}],
        }
        planned = animation["process"]["level"]
        bound = bind_process_cues(animation, shot)["process"]["level"]
        self.assertGreater(bound["timing"][0], planned["timing"][0])
        self.assertAlmostEqual(bound["timing"][1] - bound["timing"][0], .34)

    def test_legacy_animation_passes_through(self):
        animation = {"layers": [{"type": "feature", "kind": "flow"}]}
        self.assertIs(bind_process_cues(animation, {}), animation)
        self.assertIsNone(bind_process_cues(None, {}))
