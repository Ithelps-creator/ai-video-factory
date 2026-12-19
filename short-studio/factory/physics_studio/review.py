"""Remux the two approved V14 visuals with the approved acoustic profile."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .audio import audio_info, ffmpeg, mux, process, verify, video_digest


def main():
    p = argparse.ArgumentParser()
    p.add_argument("source", type=Path)
    p.add_argument("--offset", type=float, default=35)
    args = p.parse_args()
    exports = Path(__file__).resolve().parents[2]/"simulations/ring-v14/exports"
    originals = [exports/f"v14-{name}-1080p.mp4" for name in ("reference-matched", "zoom30")]
    sidecar = json.loads(originals[0].with_suffix(".json").read_text())
    meta = sidecar["simulation"]
    duration = sidecar["end_frame_exclusive"]/sidecar["fps"]
    escape = meta["final_escape"]
    info = audio_info(args.source)
    if args.offset+duration > info["duration"]:
        raise ValueError("Review song selection is too short.")
    with TemporaryDirectory(dir=exports) as directory:
        track = Path(directory)/"music.wav"
        timing = process(args.source, track, offset=args.offset, duration=duration, escape=escape)
        print(timing, flush=True)
        for original in originals:
            output = original.with_name(original.name.replace("1080p", "audio-v2"))
            mux(original, track, output)
            verify(output, duration)
            if video_digest(original) != video_digest(output):
                raise ValueError("Approved video stream changed.")
            print(output, flush=True)
        start = escape-4
        corrected = exports/"v14-reference-matched-audio-v2.mp4"
        ffmpeg("-n", "-ss", start, "-i", corrected, "-map", "0:v:0", "-map", "0:a:0",
               "-c", "copy", exports/"v14-audio-v2-transition.mp4")
        ffmpeg("-n", "-ss", start, "-i", track, "-c:a", "pcm_s24le", exports/"v14-audio-v2-ending.wav")


if __name__ == "__main__":
    main()
