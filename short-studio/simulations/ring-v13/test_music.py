from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from music import SR, decode_music, process_music, write_music


class MusicTests(unittest.TestCase):
    def test_decode_and_reveal_at_same_song_sample_in_three_formats(self):
        with TemporaryDirectory() as directory:
            directory = Path(directory)
            for extension in ("wav", "m4a", "mp3"):
                path = directory/f"song.{extension}"
                subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                                "aevalsrc=0.14*sin(2*PI*100*t)+0.11*sin(2*PI*2500*t)|"
                                "0.14*sin(2*PI*100*t)+0.12*sin(2*PI*3500*t):s=48000:d=5",
                                str(path)], check=True)
                with self.subTest(extension=extension):
                    source = decode_music(path, 4*SR, .4)
                    self.assertEqual(source.shape, (4*SR, 2))
                    escape = 1.625
                    at = round(escape*SR)
                    trapped = process_music(source, None)
                    mix = process_music(source, escape)
                    np.testing.assert_array_equal(mix[:at+1], trapped[:at+1])
                    self.assertLess(np.max(np.abs(np.diff((mix-trapped)[at:at+200], axis=0))), .001)
                    side = lambda audio: np.linalg.norm(audio[:, 0]-audio[:, 1])
                    self.assertGreater(side(mix[2*SR:3*SR]), 10*side(trapped[2*SR:3*SR]))
                    # The unshifted dry signal dominates after the transition.
                    tail = slice(2*SR, 3*SR)
                    self.assertGreater(np.corrcoef(source[tail, 0], mix[tail, 0])[0, 1], .95)
                    meta = write_music(directory/f"out-{extension}.wav", source, escape)
                    self.assertEqual(meta["reveal_sample"], at)
                    self.assertLess(meta["mix_peak_dbfs"], -2.)
