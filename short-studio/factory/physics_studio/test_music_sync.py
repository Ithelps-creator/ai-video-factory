import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from . import storage
from .engines import REGISTRY
from .music_sync import best_offset, enclosure_agreement, markers, search


class MusicSyncTests(unittest.TestCase):
    def test_ordered_crossings_and_signed_errors(self):
        events=[dict(kind="outward",time=2),dict(kind="inward",time=3),dict(kind="final",time=5)]
        targets=markers([dict(kind="outward",time=12.01),dict(kind="inward",time=13.),
                         dict(kind="final",time=15.,priority=3)])
        result=best_offset(targets,events,0,12,60)
        self.assertEqual(result["within_frame"],3)
        self.assertEqual(result["offset"],10)
        self.assertEqual(result["markers"][0]["error_ms"],-10.)
        self.assertIsNone(best_offset(targets,events,5,4,60))
        with self.assertRaises(ValueError):
            markers([dict(kind="outward",time=float("nan"))])

    def test_extra_crossings_reduce_agreement(self):
        targets = markers([dict(time=12, kind="outward"), dict(time=18, kind="inward")])
        events = [dict(time=t, kind=k) for t, k in [
            (2, "outward"), (4, "inward"), (6, "outward"), (8, "inward")]]
        fitted = best_offset(targets, events, 10, 10, 60)
        self.assertEqual(fitted["within_frame"], 2)
        self.assertEqual(enclosure_agreement(targets, events, 10, 10, fitted["markers"]),
                         (.8, [4, 6]))

    def test_real_simulation_and_cache(self):
        with TemporaryDirectory() as directory, patch.object(storage,"DATA",Path(directory)):
            project=storage.defaults()
            project["end"]=120
            targets=markers([dict(kind="final",time=75.,priority=3)])
            engine=REGISTRY[project["engine"]]
            attempts=[]
            cache=Path(directory)/"world"
            candidate=search(project,engine,targets,150,8,cache,lambda i,n:attempts.append(i),lambda:None)[0]
            self.assertEqual(candidate["within_frame"],1)
            self.assertEqual(candidate["seed"],277)
            self.assertAlmostEqual(candidate["offset"]+candidate["markers"][0]["video_time"],75)
            self.assertEqual(attempts,[1])
            with patch.object(engine,"simulate",side_effect=AssertionError("replayed cached physics")):
                self.assertEqual(search(project,engine,targets,150,8,cache,lambda *_:None,lambda:None)[0],candidate)
