"""Create two deterministic, original stereo music fixtures locally."""
import argparse
from pathlib import Path
import subprocess
import wave

import numpy as np

from music import SR


def demo(path, variant):
    bpm = (108, 126)[variant]
    step = 30/bpm
    count = round(81*SR)
    output = np.zeros((count, 2), np.float32)
    chords = ((45, 48, 52, 55), (41, 45, 48, 52), (48, 52, 55, 59), (43, 47, 50, 53))
    rng = np.random.default_rng(61+variant)

    def note(start, duration, voice):
        at = round(start*SR)
        time = np.arange(min(count-at, round(duration*SR)))/SR
        if not len(time):
            return
        output[at:at+len(time)] += voice(time)

    def tone(t, midi, decay, level, pan):
        hz = 440*2**((midi-69)/12)
        phi = 2*np.pi*hz*t
        sound = (np.sin(phi)+.31*np.sin(2*phi)+.16*np.sin(3*phi)) * level
        sound *= np.minimum(1, t/.007)*np.exp(-decay*t)
        return sound[:, None]*np.sqrt([1-pan, 1+pan])[None, :]

    for beat in range(int(81/step)+1):
        start = beat*step
        chord = chords[(beat//8+variant)%4]
        midi = chord[(beat*(1+variant)+beat//8)%4]+(12 if beat%3 else 24)
        note(start, 1.8, lambda t: tone(t, midi, 5.3, .115, .55*(-1)**beat))
        if beat%2 == 0:
            note(start, .55, lambda t: tone(t, chord[0]-12, 8., .23, 0))
            note(start, .25, lambda t: (.29*np.sin(2*np.pi*(53*t+2*(1-np.exp(-23*t))))
                                       *np.exp(-20*t)*np.minimum(1, t/.003))[:, None])
        if beat%2 == 1 or variant:
            note(start+.035, .135, lambda t: (.031*rng.standard_normal(len(t))
                                               *np.exp(-58*t)*np.minimum(1, t/.003))[:, None])
    fade = round(.1*SR)
    output[-fade:] *= np.linspace(1, 0, fade)[:, None]
    with path.open("xb") as target, wave.open(target, "wb") as stream:
        stream.setparams((2, 2, SR, 0, "NONE", ""))
        stream.writeframes(np.rint(output*32767).astype("<i2").tobytes())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    first, second = (args.directory/name for name in ("demo-a.wav", "demo-b.wav"))
    demo(first, 0)
    demo(second, 1)
    subprocess.run(["ffmpeg", "-v", "error", "-n", "-i", str(second),
                    "-c:a", "aac", "-b:a", "192k", str(second.with_suffix(".m4a"))], check=True)


if __name__ == "__main__":
    main()
