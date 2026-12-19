"""Run local narration backends and verify words against the actual waveform."""
import hashlib
import json
import math
import os
import platform
from pathlib import Path
import shutil
import subprocess
import time
import unicodedata
import wave

import numpy as np

from factory.emotion import NARRATION_VERSION, direct, instructions, validate_direction
from factory.narration_guard import StageRunner

ROOT = Path(__file__).resolve().parent
TTS_PYTHON = Path(__import__("os").environ.get("AVF_TTS_PYTHON", __import__("sys").executable))
RATE = 24000
RECOVERABLE = (OSError, EOFError, ValueError, KeyError, TypeError, wave.Error, subprocess.SubprocessError)


def compact(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return "".join(c for c in text if c.isalnum())


def verified_words(script, runs, seconds):
    """Map recognized words onto original caption spelling without guessing times."""
    if not isinstance(runs, list):
        raise ValueError("Invalid speech recognition result")
    recognized = [(compact(run["text"]), float(run["start"]), float(run["end"]))
                  for run in runs if compact(run["text"])]
    cursor = 0
    aligned = []
    for index, word in enumerate(script.split(), 1):
        target = compact(word)
        spoken = ""
        start = None
        end = 0.0
        while target.startswith(spoken) and spoken != target and cursor < len(recognized):
            token, left, right = recognized[cursor]
            if not (math.isfinite(left) and math.isfinite(right) and 0 <= left < right <= seconds + .02):
                raise ValueError(f"Invalid acoustic time at word {index}")
            if start is not None and (left < end - .025 or left - end > .25):
                raise ValueError(f"Invalid split-word time at word {index}")
            start = left if start is None else start
            end = min(right, seconds)
            spoken += token
            cursor += 1
        if spoken != target or start is None or end - start < .012:
            raise ValueError(f"Spoken text differs from the script at word {index}")
        if aligned and aligned[-1][2] > start:
            prior, previous_start, previous_end = aligned[-1]
            if previous_end - start > .025 or start - previous_start < .012:
                raise ValueError(f"Overlapping acoustic word times at word {index}")
            aligned[-1] = (prior, previous_start, start)
        aligned.append((word, start, end))
    if cursor != len(recognized):
        raise ValueError("Unexpected additional spoken words")
    return aligned


class TranscriberUnavailable(ValueError):
    pass


def load_json(path):
    return json.loads(path.read_text())


def save_json(path, data):
    temp = path.with_suffix(f".{os.getpid()}.tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False) + "\n")
    temp.replace(path)


def file_digest(path):
    with path.open("rb") as artifact:
        return hashlib.file_digest(artifact, "sha256").hexdigest()


def script_text(episode):
    return "\n".join(shot["line"] for shot in episode["shots"])


def cache_dir(episode, work_dir):
    inputs = [NARRATION_VERSION, episode.get("topic"), episode["title"],
              episode.get("language"), script_text(episode), os.environ.get("FACTORY_MODEL")]
    identity = hashlib.sha256(json.dumps(inputs).encode()).hexdigest()
    folder = work_dir / "narration-cache" / identity
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def transcriber(runner):
    source = ROOT / "transcribe.swift"
    compiler = shutil.which("swiftc")
    if compiler is None:
        raise ValueError("Swift compiler is unavailable")
    stat = Path(compiler).stat()
    identity = hashlib.sha256(source.read_bytes() + repr(
        (platform.mac_ver(), platform.machine(), compiler, stat.st_mtime_ns,
         os.environ.get("SDKROOT"), os.environ.get("DEVELOPER_DIR"))
    ).encode()).hexdigest()
    folder = ROOT / "cache" / "transcriber" / identity
    folder.mkdir(parents=True, exist_ok=True)
    executable = folder / "transcribe"
    manifest = folder / "binary.json"
    try:
        if os.access(executable, os.X_OK) and load_json(manifest)["sha256"] == file_digest(executable):
            return executable
    except RECOVERABLE:
        pass
    pending = folder / f"transcribe-{os.getpid()}"
    runner.run("compile-transcriber", [compiler, "-parse-as-library", "-module-cache-path",
               folder / "swift-cache", source, "-o", pending], 90)
    digest = file_digest(pending)
    pending.replace(executable)
    save_json(manifest, {"sha256": digest})
    return executable


def read_wave(output):
    with wave.open(str(output), "rb") as wav:
        if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, RATE):
            raise ValueError("Unexpected narration WAV format")
        if not 29 <= wav.getnframes() / RATE <= 89:
            raise ValueError("Unexpected duration in narration WAV")
        data = wav.readframes(wav.getnframes())
        if len(data) != wav.getnframes() * 2:
            raise ValueError("Truncated narration WAV")
    speech = np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768
    if np.max(np.abs(speech), initial=0) < .005:
        raise ValueError("Unexpected level in narration WAV")
    return speech


def generate(engine, request_path, folder, runner, language):
    output = folder / f"{engine}.wav"
    metadata = output.with_suffix(".json")
    request_digest = file_digest(request_path)
    try:
        metrics = load_json(metadata)
        if (metrics["engine"] != engine or metrics["wavSha256"] != file_digest(output)
                or metrics["requestSha256"] != request_digest):
            raise ValueError("Narration waveform identity changed")
        speech = read_wave(output)
        print(f"Reusing guarded narration: {output}", flush=True)
    except RECOVERABLE:
        pending = folder / f"{engine}-pending.wav"
        pending.unlink(missing_ok=True)
        pending.with_suffix(".json").unlink(missing_ok=True)
        runner.run(engine, [TTS_PYTHON, ROOT / "tts_mlx.py", engine, request_path, pending], 360)
        speech = read_wave(pending)
        metrics = load_json(pending.with_suffix(".json"))
        if metrics["engine"] != engine:
            raise ValueError("Unexpected narration engine")
        metrics.update(wavSha256=file_digest(pending), requestSha256=request_digest)
        pending.replace(output)
        save_json(metadata, metrics)
        pending.with_suffix(".json").unlink(missing_ok=True)
    transcript_path = folder / f"{engine}-transcript.json"
    try:
        transcript = load_json(transcript_path)
        if transcript["wavSha256"] != metrics["wavSha256"]:
            raise ValueError("Transcript belongs to a different WAV")
        return speech, verified_words(load_json(request_path)["text"], transcript["runs"], len(speech) / RATE), metrics
    except RECOVERABLE:
        try:
            executable = transcriber(runner)
            runner.run("transcriber-locale", [executable, language], 20)
        except RECOVERABLE as error:
            raise TranscriberUnavailable(str(error)) from error
        runs = json.loads(runner.run(f"{engine}-transcription", [executable, language, output], 90))
    words = verified_words(load_json(request_path)["text"], runs, len(speech) / RATE)
    save_json(transcript_path, {"wavSha256": metrics["wavSha256"], "runs": runs})
    return speech, words, metrics


def replay(episode, report, paths):
    request, wav, metadata, transcript = paths
    saved = load_json(request)
    if saved["text"] != script_text(episode) or not isinstance(saved["instructions"], str):
        raise ValueError("Saved narration request differs from the episode script")
    metrics = load_json(metadata)
    if metrics["engine"] != "qwen" or ("wavSha256" in metrics and metrics["wavSha256"] != file_digest(wav)):
        raise ValueError("Saved metadata does not identify this Qwen take")
    speech = read_wave(wav)
    runs = load_json(transcript)
    if isinstance(runs, dict):
        if runs["wavSha256"] != file_digest(wav):
            raise ValueError("Saved transcript belongs to a different WAV")
        runs = runs["runs"]
    words = verified_words(saved["text"], runs, len(speech) / RATE)
    report.update(replayed=True, voiceInstructions=saved["instructions"], sourceWav=str(wav.resolve()))
    return prepare_take(episode, report, speech, words, metrics)


def playback_speed(preferred, speech_seconds, target_seconds):
    capped = min(1.12, max(.95, preferred))
    if abs(speech_seconds / capped - target_seconds) <= 2:
        return capped
    return round(min(1.12, max(.95, speech_seconds / target_seconds)), 4)


def prepare_take(episode, report, speech, words, metrics):
    preferred = episode["narrationPlaybackSpeed"]
    target_seconds = episode["duration"] / preferred
    speech_end = min(len(speech), round((words[-1][2] + .17) * RATE))
    duration = round(speech_end / RATE + .79, 3)
    pace = playback_speed(preferred, duration, target_seconds)
    if not 30 <= duration / pace <= 79.9:
        raise ValueError("Natural speech would fall outside the supported edit duration")
    report.update(metrics, playbackSpeed=pace, alignment="on-device speech recognition",
                  verifiedWords=len(words))
    episode["duration"] = duration
    return speech[:speech_end], words


def synthesize(episode, report, work_dir, runner=None):
    folder = cache_dir(episode, work_dir)
    runner = runner or StageRunner(folder)
    direction_path = folder / "direction.json"
    request_path = folder / "request.json"
    try:
        if direction_path.is_file():
            saved = load_json(direction_path)
            direction = validate_direction(saved["direction"], episode["shots"])
        else:
            started = time.monotonic()
            direction = direct(episode, runner.run)
            saved = {"direction": direction, "directionSeconds": round(time.monotonic() - started, 2)}
            save_json(direction_path, saved)
        report.update(saved)
    except RECOVERABLE as error:
        report["fallbacks"].append({"stage": "emotion director", "reason": str(error)})
        return None
    if os.getenv("FACTORY_NARRATION_ENGINE") == "kokoro":
        report["fallbacks"].append({"stage": "engine selection", "reason": "Kokoro selected for this worker run"})
        return None
    if not TTS_PYTHON.is_file():
        report["fallbacks"].append({"stage": "setup", "reason": "Installed TTS environment unavailable"})
        return None
    request = {"text": script_text(episode), "instructions": instructions(episode, direction)}
    if request_path.is_file() and load_json(request_path) != request:
        raise ValueError("Cached narration request is inconsistent with its direction")
    save_json(request_path, request)
    report["voiceInstructions"] = request["instructions"]
    language = episode.get("language", "en-us")
    # Chatterbox Turbo's bundled voice has no selected UK accent.
    engines = ("chatterbox",) if os.getenv("FACTORY_TEST_CHATTERBOX") == "1" and language == "en-us" else ("qwen",) if language == "en-gb" else ("qwen", "chatterbox")
    for engine in engines:
        try:
            speech, words, metrics = generate(engine, request_path, folder, runner, language)
            return prepare_take(episode, report, speech, words, metrics)
        except TranscriberUnavailable as error:
            report["fallbacks"].append({"stage": "acoustic timing", "reason": str(error)})
            break
        except RECOVERABLE as error:
            print(f"Narration {engine} unavailable: {error}", flush=True)
            report["fallbacks"].append({"stage": engine, "reason": str(error)})
    return None
