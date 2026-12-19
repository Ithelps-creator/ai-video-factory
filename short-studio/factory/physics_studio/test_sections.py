import tempfile
import unittest
import wave
from pathlib import Path

from .audio import PROFILES, SR, process
from .section_audio import arrangement_audio
from .sections import sync_revision, transitions, validate_sections
from .storage import defaults, prepare


class SectionTests(unittest.TestCase):
    def project(self):
        return dict(defaults(), start=35., end=55., sections=[
            dict(end=10, effect="muffled", reverb=None),
            dict(end=20, effect="spacious", reverb={"preset":"Soft Hall"}),
        ])

    def test_revision_distinguishes_crossings_from_preset_changes(self):
        p = self.project()
        original = sync_revision(prepare(p)[0])
        p["sections"][1]["reverb"] = {"preset":"Dreamy Hall"}
        self.assertEqual(original, sync_revision(prepare(p)[0]))
        p["sections"][0]["end"] = 11.
        self.assertNotEqual(original, sync_revision(prepare(p)[0]))
        self.assertEqual(transitions(p)[0]["time"], 46.)

    def test_invalid_geometry(self):
        p = self.project()
        p["sections"][1]["end"] = p["sections"][0]["end"]
        with self.assertRaises(ValueError):
            validate_sections(p["sections"])

    def test_muffled_pcm_matches_approved_path(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            source = folder/"source.wav"
            with wave.open(str(source), "wb") as writer:
                writer.setparams((1,2,SR,0,"NONE",""))
                writer.writeframes((b"\x10\x12\xf0\xed" * (SR//2)))
            settings = PROFILES["Approved Smooth Hall"]
            process(source, folder/"reference.wav", offset=0, duration=1, settings=settings, mode="muffled")
            arrangement_audio(source, folder/"design.wav", 0, 1, settings,
                              [dict(end=1,effect="muffled",reverb=None)], folder)
            with wave.open(str(folder/"reference.wav")) as reference, wave.open(str(folder/"design.wav")) as design:
                self.assertEqual(reference.getnframes(), design.getnframes())
                expected = reference.readframes(SR)
                output = design.readframes(SR)
                self.assertEqual(expected, b"".join(output[i+1:i+4] for i in range(0,len(output),4)))
