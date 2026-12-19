import unittest

from .music_sync import best_offset
from .sections import transitions
from .target_sync import compare


class TargetTests(unittest.TestCase):
    def test_final_clearance_is_only_outward_when_state_changes(self):
        target = dict(kind="outward",time=5.,priority=1,tolerance=.15)
        final = dict(kind="final",time=5.,frame_time=5.0166667,enclosure=False)
        self.assertIsNone(best_offset([target],[final],0,0,60)["markers"][0]["actual"])
        result = best_offset([target],[{**final,"enclosure":True}],0,0,60)
        self.assertEqual(result["within_frame"],1)
        self.assertEqual(result["markers"][0]["frame_time"],final["frame_time"])

    def test_denominator_includes_missing_footage(self):
        project = dict(start=0.,fps=60,sections=[
            dict(end=2,effect="muffled"),dict(end=10,effect="spacious")])
        events = [dict(kind="final",time=2.,enclosure=True)]
        targets = transitions(project)
        truncated = compare(project,targets,events,10.,5.,0.)
        whole = compare(project,targets,events,10.,10.,0.)
        self.assertEqual(truncated["state_agreement"],.5)
        self.assertEqual(whole["state_agreement"],1.)
        self.assertEqual(whole["longest_spacious"],8.)
        self.assertEqual(whole["unexpected"],[])

    def test_search_continues_without_repeating_trials(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from . import storage
        from .engines import REGISTRY
        from .target_sync import search

        p = dict(storage.defaults(), start=1., end=11., sections=[
            dict(end=2,effect="muffled"),dict(end=10,effect="spacious")])
        engine = REGISTRY[p["engine"]]
        frames = [(0,1,0,())]*300+[(0,0,0,())]*240
        events = [dict(kind="final",time=4.999,frame_time=5.,enclosure=True)]
        metrics = dict(final_escape=4.999, reference_count_mae=10.)
        with (TemporaryDirectory() as tmp,
              patch.object(storage,"DATA",Path(tmp)),
              patch.object(engine,"simulate",return_value=(object(),frames,metrics)) as simulate,
              patch("factory.physics_studio.target_sync.event_clock",return_value=events)):
            for expected in (4,8):
                choices,diagnostics = search(p,engine,transitions(p),11.,4,
                                             Path(tmp)/"world",lambda *_:None,lambda:None)
                self.assertEqual(diagnostics["attempts"],expected)
                self.assertEqual(diagnostics["new_attempts"],4)
                self.assertEqual(simulate.call_count,expected)
                self.assertTrue(all(c["seed"]==277 for c in choices))
                self.assertTrue(all(c["export_ready"] and not c["exact"] for c in choices))

    def test_section_envelope_uses_local_transition_and_keeps_final_open(self):
        from .acoustic_state import Crossing
        from .audio import SR
        from .section_audio import physical_blend
        parts = [dict(end=1,effect="muffled",reverb=None),
                 dict(end=3,effect="spacious",reverb=dict(attack=.65,release=.65,curve="linear",persistence=0))]
        fade = physical_blend([Crossing(0,1.,True,None,"clearance")],3.,parts)
        self.assertEqual(fade[SR],0.)
        self.assertAlmostEqual(fade[SR+round(.325*SR)],.5)
        self.assertEqual(fade[-1],1.)
