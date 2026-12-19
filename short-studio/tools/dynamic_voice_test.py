from pathlib import Path
import sys
import subprocess
import numpy as np
import onnxruntime as ort
from kokoro_onnx import Kokoro

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from audio import MODELS, align_words

OUT = ROOT / ".scratch/narration-auditions-2026-12-04/dynamic"
OUT.mkdir(parents=True, exist_ok=True)

options = ort.SessionOptions()
options.intra_op_num_threads = 2
options.inter_op_num_threads = 1

session = ort.InferenceSession(
    str(MODELS / "kokoro-v1.0.int8.onnx"),
    sess_options=options,
    providers=["CPUExecutionProvider"]
)

voice = Kokoro.from_session(
    session, str(MODELS / "voices-v1.0.bin")
)

takes = {
    "01-conversational": [
        ("At dawn, the harbor looks calm.", 1.08, .18),
        ("Then the water starts to rise.", 1.14, .20),
        ("The moon is pulling on the ocean,", 1.10, .09),
        ("and the shape of the coast can turn that slow rise into a surprisingly fast current.", 1.16, .10),
    ],
    "02-suspense": [
        ("At dawn, the harbor looks calm.", 1.12, .28),
        ("Then the water starts to rise.", 1.03, .30),
        ("The moon is pulling on the ocean,", 1.17, .10),
        ("and the shape of the coast can turn that slow rise into a surprisingly fast current.", 1.22, .10),
    ],
    "03-energetic": [
        ("At dawn, the harbor looks calm.", 1.20, .12),
        ("Then the water starts to rise!", 1.16, .18),
        ("The moon is pulling on the ocean,", 1.23, .08),
        ("and the shape of the coast can turn that slow rise into a surprisingly fast current.", 1.18, .10),
    ],
}

for name, phrases in takes.items():
    parts = []

    for phrase, speed, pause in phrases:
        speech, rate, timings = voice.create_timed(
            phrase,
            "af_heart",
            speed=speed,
            lang="en-us",
            continuous=True,
            sentence_pause=.15,
            clause_pause=.06
        )

        words = align_words(voice, phrase, timings)

        if words:
            speech = speech[:round((words[-1][2] + .06) * rate)]

        speech = speech.copy()
        edge = min(round(.008 * rate), len(speech)//2)

        if edge:
            speech[:edge] *= np.linspace(0, 1, edge)
            speech[-edge:] *= np.linspace(1, 0, edge)

        parts.append(speech)
        parts.append(np.zeros(round(pause * rate), dtype=np.float32))

    audio = np.concatenate(parts)

    subprocess.run([
        "ffmpeg", "-v", "error", "-y",
        "-f", "f32le", "-ar", str(rate),
        "-ac", "1", "-i", "pipe:0",
        "-af",
        "highpass=f=85,equalizer=f=180:t=q:w=1:g=-3,loudnorm=I=-16:TP=-1.5:LRA=7",
        "-ar", "24000",
        "-c:a", "pcm_s16le",
        str(OUT / f"{name}.wav")
    ], input=audio.astype("<f4").tobytes(), check=True)

    print(f"Created {name}: {len(audio)/rate:.2f}s", flush=True)

print("All samples ready.")
