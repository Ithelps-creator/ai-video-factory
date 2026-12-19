import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import wave

import numpy as np

from . import api, storage
from .audio import SR, ffmpeg, process, profile
from .audit_audio import samples
from .reverb import PRESETS, impulse, render_ir, validate
from .soft_hall_review import HALLS, impulse as previous


class ReverbTests(unittest.TestCase):
    def test_each_effect_processes_audio_and_is_distinct(self):
        results=set()
        with TemporaryDirectory() as folder:
            tmp=Path(folder)
            source=tmp/"pulse.wav"
            signal=np.zeros(SR,dtype="<i2")
            signal[SR//10]=8000
            with wave.open(str(source),"wb") as out:
                out.setparams((1,2,SR,0,"NONE",""))
                out.writeframes(signal.tobytes())
            for name, entry in PRESETS.items():
                if not entry["supported"]:
                    with self.assertRaises(ValueError):
                        validate({"preset":name})
                    continue
                if entry["settings"] is None:
                    continue
                with self.subTest(preset=name):
                    config=validate(entry["settings"])
                    ir=tmp/"ir.wav"; out=tmp/"out.wav"
                    response=render_ir(config,ir)
                    self.assertTrue(response)
                    process(source,out,offset=0,duration=1,settings=profile("Diffuse Hall (Review)",{}),
                            mode="revealed",hall_ir=ir)
                    pcm=samples(out)
                    self.assertEqual(len(pcm),SR)
                    self.assertEqual(int(np.argmax(np.abs(pcm[:,0]))),SR//10)
                    self.assertLess(float(np.max(np.abs(pcm))),.85)
                    key=hashlib.sha256(pcm.tobytes()).hexdigest()
                    self.assertNotIn(key,results)
                    results.add(key)
                    ir.unlink();out.unlink()
        self.assertEqual(len(results),26)

    def test_v5_presets_and_default_are_preserved(self):
        self.assertIsNone(storage.defaults()["reverb"])
        for name, old in zip(("Soft Hall","Large Warm Hall","Dreamy Hall"),HALLS.values()):
            np.testing.assert_array_equal(impulse(validate({"preset":name})),previous(old))
        altered=validate(dict(preset="Soft Hall", decay=2., width=.25))
        self.assertNotEqual(impulse(altered).shape,impulse(validate({"preset":"Soft Hall"})).shape)
        with self.assertRaises(ValueError):
            validate(dict(preset="Soft Hall", decay=1000))

    def test_saved_project_and_custom_preset_round_trip(self):
        with TemporaryDirectory() as folder, patch.object(storage,"DATA",Path(folder)), patch.object(api,"DATA",Path(folder)):
            r=validate({"preset":"Wooden Room","size":1.2,"release":.20})
            saved=api.save_reverb({"name":"Wood test","settings":r})
            self.assertEqual(api.reverb_library()["custom"][0],saved)
            renamed=api.save_reverb(dict(saved,name="Warm room"))
            self.assertEqual(renamed["id"],saved["id"])
            project=storage.save_project({**storage.defaults(),"reverb":r})
            data=storage.read(storage.folder("projects",project["id"])/"project.json")
            self.assertEqual(data["reverb"],r)
