"""Check the delivered video, sample clock, and encoded soundtrack."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import re
import subprocess

import numpy as np

from music import MusicSettings, SR, decode_music, process_music


def checked(condition, explanation):
    if not condition:
        raise ValueError(explanation)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("video", type=Path)
    args = parser.parse_args()
    path = args.video
    metadata = json.loads(path.with_suffix(".json").read_text())
    streams = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-count_frames", "-show_streams", "-of", "json", str(path),
    ]))["streams"]
    video = next(item for item in streams if item["codec_type"] == "video")
    audio = next(item for item in streams if item["codec_type"] == "audio")
    fps = metadata["fps"]
    checked(Fraction(video["avg_frame_rate"]) == fps, "Incorrect encoded frame rate")
    checked([video["width"], video["height"]] == metadata["dimensions"], "Incorrect video dimensions")
    count = metadata["end_frame_exclusive"]-metadata["first_frame"]
    checked(int(video["nb_read_frames"]) == count, "Incorrect encoded frame count")
    checked(audio["channels"] == 2 and int(audio["sample_rate"]) == SR, "Audio is not 48 kHz stereo")
    checked(abs(float(audio["duration"])-count/fps) <= 1/fps, "Audio duration drifts from video")
    subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-threads", "2", "-i", str(path),
                    "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-"], check=True)
    if metadata["music"] and metadata["audio"]["reveal_sample"] is not None and metadata["playback_slowdown"] == 1:
        at = metadata["audio"]["reveal_sample"]
        exit_frame = metadata["visible_escape_frame"]
        checked(-.5/SR <= exit_frame/fps-at/SR <= 1/fps + .5/SR, "Video and audio disagree on escape time")
        original = decode_music(Path(metadata["music"]),
                                round(metadata["simulation_frame_count"]/fps*SR),
                                metadata["generation"]["music_offset"])
        expected = process_music(original, at/SR, MusicSettings(**metadata["music_settings"]))
        actual = decode_music(path, round(count/fps*SR), 0)
        first_sample = round(metadata["first_frame"]/fps*SR)
        for delta in (-.45, .075, metadata["audio"]["reveal_seconds"]+.05, .85):
            sample = at+round(delta*SR)
            clip_index = sample-first_sample
            window = SR//10
            if 0 <= clip_index and clip_index+window <= len(actual):
                correlation = np.corrcoef(actual[clip_index:clip_index+window].ravel(),
                                          expected[sample:sample+window].ravel())[0, 1]
                checked(correlation > .9, f"Encoded soundtrack differs at escape {delta:+.3f}s")
    log = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-vn", "-af",
                          "ebur128=peak=true", "-f", "null", "-"],
                         capture_output=True, text=True, check=True).stderr.rsplit("Summary:", 1)[-1]
    measured = re.search(r"Peak:\s+([-\d.]+) dBFS", log)
    checked(measured is not None and float(measured[1]) < -.2, "Missing peak result or insufficient headroom")
    print(path, f"{video['width']}x{video['height']} {fps} fps ({count} frames)")
    print(log.strip())


if __name__ == "__main__":
    main()
