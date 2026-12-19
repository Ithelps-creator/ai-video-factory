from dataclasses import asdict
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import wave

import numpy as np

from . import storage
from .acoustic_state import blend_for, observe
from .audio import SR, ffmpeg, process, profile, visible_escape
from .engines import CAMERAS, REGISTRY, World
from .storage import defaults, folder, physical, prepare, save_project


class StudioTests(unittest.TestCase):
    def test_camera_and_audio_are_outside_physics(self):
        p = defaults()
        _, engine, first, _ = prepare(p)
        _, _, other, _ = prepare({**p, "camera": CAMERAS["30-percent-closer"],
                                  "audio":{"hall":.2}, "height":480, "fps":30,
                                  "style":{"background_color":[1,2,3]}})
        self.assertEqual(physical(first), physical(other))
        self.assertEqual(engine.triggers, ["final_escape"])
        self.assertEqual(CAMERAS["30-percent-closer"], 1.3211675152492817)
        for changes in ({"camera":float("nan")},{"physics":{"pitch":.5,"stroke":1}},{"end":-1}):
            with self.assertRaises(ValueError):
                prepare({**p,**changes})

    def test_storage_duplicate_and_traversal(self):
        with TemporaryDirectory() as d, patch.object(storage,"DATA",Path(d)):
            project = save_project(defaults())
            duplicate = save_project(project)
            self.assertNotEqual(project["id"],duplicate["id"])
            renamed = save_project({**project,"name":"Renamed"},project["id"])
            self.assertEqual(renamed["created"],project["created"])
            path=folder("projects",project["id"])/"project.json"
            self.assertEqual(json.loads(path.read_text())["name"],"Renamed")
            with self.assertRaises(ValueError):
                folder("assets","../private")

    def test_visible_clock_is_first_clear_output_frame(self):
        frames = [(0, remaining) for remaining in (4, 3, 2, 1, 1, 0, 0)]
        self.assertEqual(visible_escape(frames, 60), 5/60)
        self.assertEqual(visible_escape(frames, 30), 6/60)
        self.assertIsNone(visible_escape(frames[:5], 60))

    def test_diffuse_direct_path_has_no_extra_delay(self):
        with TemporaryDirectory() as d:
            source = Path(d)/"pulse.wav"
            out = Path(d)/"diffuse.wav"
            signal = np.zeros(2*SR, dtype="<i2")
            sample = SR//2
            signal[sample] = 6553
            with wave.open(str(source), "wb") as stream:
                stream.setparams((1, 2, SR, 0, "NONE", ""))
                stream.writeframes(signal.tobytes())
            process(source, out, offset=0, duration=2, settings=profile("Diffuse Hall (Review)", {}),
                    mode="revealed")
            pcm = np.frombuffer(ffmpeg("-i", out, "-f", "f32le", "-", capture=True), "<f4").reshape(-1, 2)
            self.assertEqual(int(np.argmax(np.abs(pcm[:, 0]))), sample)
            self.assertGreater(float(np.linalg.norm(pcm[sample+800:sample+24000])), .001)
            self.assertLess(float(np.max(np.abs(pcm[sample+800:]))), .02)

    def test_v14_observes_reversible_crossings_without_ring_removal(self):
        _, _, config, _ = prepare(defaults())
        rows, events, world = observe(config, 58, World)
        # Same surviving ring: this opening and return cannot be a countdown trigger.
        on = next(i for i,e in enumerate(events) if 47.91 < e.time < 47.93 and e.outside)
        self.assertEqual(events[on].ring, events[on+1].ring)
        self.assertFalse(events[on+1].outside)
        self.assertEqual(events[on+1].reason, "inward crossing")
        self.assertTrue(all(rows[e.tick,7] for e in events if e.reason == "outward gap crossing"))
        self.assertEqual(world.remaining, 0)
        self.assertTrue(np.all(rows[round(56*config.step_hz):,5] == 1))
        blend = blend_for(events,58)
        self.assertEqual(len(blend),58*SR)
        self.assertLess(np.abs(np.diff(blend)).max(), .003)
        self.assertEqual(float(blend[-1]),1.)
        self.assertGreater(np.count_nonzero(np.diff(blend)>0),0)
        self.assertGreater(np.count_nonzero(np.diff(blend)<0),0)

    def test_continuous_sample_clock_and_hf_contrast(self):
        with TemporaryDirectory() as d:
            source=Path(d)/"source.wav"
            t=np.arange(6*SR)/SR
            signal=.24*np.sin(2*np.pi*125*t)+.21*np.sin(2*np.pi*2000*t)
            with wave.open(str(source),"wb") as stream:
                stream.setparams((1,2,SR,0,"NONE",""))
                stream.writeframes(np.round(signal*32768).astype("<i2").tobytes())
            settings=profile("Approved Smooth Hall",{})
            self.assertEqual(settings["transition"],.65)
            result=Path(d)/"result.wav"
            timing=process(source,result,offset=.5,duration=4,escape=1.27,settings=settings)
            raw=np.frombuffer(ffmpeg("-i",result,"-f","f32le","-",capture=True),"<f4").reshape(-1,2)
            self.assertEqual(timing["start_sample"],60960)
            self.assertEqual(timing["end_sample"],92160)
            self.assertEqual(len(raw),4*SR)
            self.assertLessEqual(np.abs(raw).max(),.85)
            def high(segment):
                vector=raw[segment,0]
                power=np.abs(np.fft.rfft(vector*np.hanning(len(vector))))**2
                return power[int(1200*len(vector)/SR):].sum()/power.sum()
            self.assertGreater(high(slice(2*SR,3*SR)),1000*high(slice(SR//2,SR)))
            trapped=Path(d)/"trapped.wav"
            process(source,trapped,offset=.5,duration=4,escape=None)
            muffled=np.frombuffer(ffmpeg("-i",trapped,"-f","f32le","-",capture=True),"<f4").reshape(-1,2)
            np.testing.assert_allclose(muffled[:timing["start_sample"]],raw[:timing["start_sample"]],atol=2e-6)
            with self.assertRaises(ValueError):
                process(source,Path(d)/"short.wav",offset=5,duration=4)
