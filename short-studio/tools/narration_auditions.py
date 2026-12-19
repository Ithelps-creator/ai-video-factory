"""Regenerate the December 4 audio-only narration comparison."""
from pathlib import Path
import subprocess
import sys

import numpy as np
import onnxruntime as ort
from kokoro_onnx import Kokoro

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from audio import MODELS, align_words

PASSAGE = (
    "At dawn, the harbor looks calm. Then the water starts to rise. "
    "The moon is pulling on the ocean, and the shape of the coast "
    "can turn that slow rise into a surprisingly fast current."
)
TAKES = (
    ("01-michael-direct", "am_michael", "en-us", 1.00, .20, .06),
    ("02-heart-storyteller", "af_heart", "en-us", .97, .34, .10),
    ("03-george-documentary", "bm_george", "en-gb", 1.02, .27, .08),
)


def main():
    destination = ROOT / ".scratch/narration-auditions-2026-12-04"
    destination.mkdir(parents=True, exist_ok=True)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(
        str(MODELS / "kokoro-v1.0.int8.onnx"),
        sess_options=options,
        providers=["CPUExecutionProvider"],
    )
    voice = Kokoro.from_session(session, str(MODELS / "voices-v1.0.bin"))
    for name, speaker, language, speed, sentence_pause, clause_pause in TAKES:
        speech, rate, timings = voice.create_timed(
            PASSAGE, speaker, speed=speed, lang=language, continuous=True,
            sentence_pause=sentence_pause, clause_pause=clause_pause,
        )
        words = align_words(voice, PASSAGE, timings)
        speech = speech[:round((words[-1][2] + .09) * rate)].copy()
        edge = round(.012 * rate)
        speech[-edge:] *= np.linspace(1, 0, edge)
        tempo = len(speech) / rate / 14.65
        print(f"{name}: {len(words)} aligned words, raw {len(speech)/rate:.2f}s, tempo {tempo:.3f}", flush=True)
        subprocess.run(
            ["ffmpeg", "-v", "error", "-n", "-f", "f32le", "-ar", str(rate),
             "-ac", "1", "-i", "pipe:0", "-af",
             f"atempo={tempo:.6f},adelay=100,apad,loudnorm=I=-18:TP=-2:LRA=7",
             "-ar", "24000", "-t", "15", "-c:a", "pcm_s16le",
             str(destination / f"{name}.wav")],
            input=speech.astype("<f4").tobytes(), check=True,
        )


if __name__ == "__main__":
    main()
