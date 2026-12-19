"""Render one continuous source through trapped and revealed acoustic paths."""
from dataclasses import dataclass
from pathlib import Path
import subprocess
import wave

import numpy as np

SR = 48000
REVEAL_SECONDS = .32


@dataclass(frozen=True)
class MusicSettings:
    cutoff_hz: float = 390
    trapped_width: float = .28
    trapped_gain: float = .68
    reveal_seconds: float = REVEAL_SECONDS
    reverb_intensity: float = 1.

    def __post_init__(self):
        if not (100 <= self.cutoff_hz <= 2400 and 0 <= self.trapped_width <= 1
                and .15 <= self.trapped_gain <= 1 and .03 <= self.reveal_seconds <= 2
                and 0 <= self.reverb_intensity <= 2):
            raise ValueError("Invalid cutoff, stereo width, trapped gain, transition or reverb.")


def filtered(audio, graph):
    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-threads", "1", "-filter_threads", "1",
         "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
         "-af", graph, "-f", "f32le", "-"],
        input=audio.astype("<f4", copy=False).tobytes(), stdout=subprocess.PIPE, check=True,
    )
    return np.frombuffer(result.stdout, "<f4").reshape(-1, 2)


def decode_music(path, count, offset):
    result = subprocess.check_output([
        "ffmpeg", "-v", "error", "-threads", "1", "-i", str(path),
        "-ss", str(offset), "-map", "0:a:0", "-t", f"{count/SR:.9f}",
        "-ar", str(SR), "-ac", "2", "-f", "f32le", "-",
    ])
    source = np.frombuffer(result, "<f4").reshape(-1, 2)
    if len(source) < count:
        raise ValueError(f"Music needs {count/SR:.2f} s after offset {offset:.2f} s. "
                         f"Decoded {len(source)/SR:.2f} s.")
    if not np.isfinite(source).all() or not np.any(source):
        raise ValueError("Music must contain finite, non-silent audio.")
    return source[:count]


def hall(source):
    """Short stereo early reflections followed by a damped diffuse hall tail."""
    length = round(1.55*SR)
    time = np.arange(length)/SR
    rng = np.random.default_rng(602)
    impulse = rng.standard_normal((length, 2))
    impulse[1:] += .65*impulse[:-1].copy()
    impulse *= (np.minimum(1, np.maximum(0, time-.027)/.13) * np.exp(-5*time))[:, None]
    impulse *= .13/np.sqrt(np.sum(impulse**2, axis=0))
    for channel, taps in enumerate((((.024, .10), (.047, -.067), (.063, .052)),
                                    ((.032, .09), (.041, .066), (.074, -.047)))):
        for delay, gain in taps:
            impulse[round(delay*SR), channel] += gain
    wet = np.zeros_like(source)
    block = 32768
    size = 1 << (block+length-2).bit_length()
    response = np.fft.rfft(impulse, n=size, axis=0)
    # Each ear receives the adjacent speaker and quieter cross reflections.
    crossfeed = .74*source + .26*source[:, ::-1]
    for start in range(0, len(source), block):
        section = crossfeed[start:start+block]
        count = min(len(source)-start, len(section)+length-1)
        spectrum = np.fft.rfft(section, n=size, axis=0)
        wet[start:start+count] += np.fft.irfft(spectrum*response, n=size, axis=0)[:count]
    return wet


def process_music(source, escape, config=MusicSettings()):
    trapped = filtered(source, f"lowpass=f={config.cutoff_hz}:p=2,"
                               f"lowpass=f={2.02564*config.cutoff_hz}:p=2,bass=g=3:f=115")
    mid = trapped.mean(axis=1, keepdims=True)
    trapped = config.trapped_gain*(mid + config.trapped_width*(trapped-mid))
    if escape is None:
        return trapped
    at = round(escape*SR)
    if not 0 <= at < len(source):
        raise ValueError("Final escape is outside the audio timeline.")
    output = trapped.copy()
    dry = source[at:]
    count = min(len(dry), round(config.reveal_seconds*SR))
    envelope = np.ones((len(dry), 1), np.float32)
    envelope[:count, 0] = (1-np.cos(np.pi*np.arange(count)/(config.reveal_seconds*SR)))/2
    difference = dry-output[at:]
    if config.reverb_intensity:
        difference += config.reverb_intensity*hall(dry)
    output[at:] += envelope*difference
    return output


def write_music(path: Path, source, escape, config=MusicSettings()):
    output = process_music(source, escape, config)
    edge = min(round(.035*SR), len(output)//2)
    if edge:
        ramp = np.linspace(0, 1, edge)
        output[:edge] *= ramp[:, None]
        output[-edge:] *= ramp[::-1, None]
    peak = float(np.max(np.abs(output)))
    # One gain for the entire track preserves the transition shape.
    gain = min(.78/max(peak, 1e-9), 1.6)
    output *= gain
    with wave.open(str(path), "wb") as stream:
        stream.setparams((2, 2, SR, 0, "NONE", ""))
        stream.writeframes(np.rint(output*32767).astype("<i2").tobytes())
    return {"mix_peak_dbfs": float(20*np.log10(max(peak*gain, 1e-9))),
            "gain_db": float(20*np.log10(gain)), "reveal_seconds": config.reveal_seconds,
            "reveal_sample": None if escape is None else round(escape*SR)}
