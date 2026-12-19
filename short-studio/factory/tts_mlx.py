"""Isolated MLX Audio subprocess. All models must already be cached."""
import ctypes
import json
import os
from pathlib import Path
import resource
import sys
import time
import wave

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

MLX_CACHE_LIMIT = 256 * 1024**2

MODELS = {
    "qwen": "mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-4bit",
    "chatterbox": "mlx-community/chatterbox-turbo-4bit",
}


def peak_footprint():
    # Darwin rusage_info_v4 has a UUID followed by uint64 fields.
    # The lifetime maximum physical footprint follows the 28 preceding counters.
    fields = (ctypes.c_uint64 * 64)()
    usage = ctypes.CDLL("/usr/lib/libproc.dylib").proc_pid_rusage
    usage.argtypes = (ctypes.c_int, ctypes.c_int, ctypes.c_void_p)
    usage.restype = ctypes.c_int
    return int(fields[30]) if usage(os.getpid(), 4, ctypes.byref(fields)) == 0 else None


def main():
    import mlx.core as mx
    import numpy as np
    from huggingface_hub import snapshot_download
    from mlx_audio.tts.utils import load_model

    engine, request_path, output = sys.argv[1:]
    request = json.loads(Path(request_path).read_text())
    started = time.monotonic()
    mx.set_cache_limit(MLX_CACHE_LIMIT)
    print(f"{engine}: loading model, cache limit {MLX_CACHE_LIMIT} bytes", file=sys.stderr, flush=True)
    model = load_model(Path(snapshot_download(MODELS[engine], local_files_only=True)))
    print(f"{engine}: model loaded after {time.monotonic()-started:.2f}s; starting synthesis", file=sys.stderr, flush=True)
    mx.random.seed(41)
    if engine == "qwen":
        results = model.generate_voice_design(
            text=request["text"], instruct=request["instructions"], language="english",
            max_tokens=1200, temperature=.7,
        )
    else:
        results = model.generate(text=request["text"], max_tokens=1000)
    parts = []
    for result in results:
        if result.sample_rate != 24000:
            raise ValueError("Unexpected MLX narration sample rate")
        parts.append(np.asarray(result.audio, dtype=np.float32).reshape(-1))
    print(f"{engine}: synthesis returned after {time.monotonic()-started:.2f}s", file=sys.stderr, flush=True)
    audio = np.concatenate(parts)
    if not np.isfinite(audio).all() or np.max(np.abs(audio), initial=0) < .005:
        raise ValueError("Invalid MLX narration waveform")
    with wave.open(output, "wb") as wav:
        wav.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
        wav.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
    metrics = {
        "engine": engine, "model": MODELS[engine], "seconds": round(time.monotonic() - started, 2),
        "cacheLimitBytes": MLX_CACHE_LIMIT,
        "maxRssBytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "peakMlxBytes": mx.get_peak_memory(), "peakFootprintBytes": peak_footprint(),
    }
    Path(output).with_suffix(".json").write_text(json.dumps(metrics))


if __name__ == "__main__":
    main()
