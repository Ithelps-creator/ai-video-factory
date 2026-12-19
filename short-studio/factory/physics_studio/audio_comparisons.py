"""Stream-copy one visual excerpt and vary only its synchronized soundtrack."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from .audio import PROFILES, SR, ffmpeg, process, probe, verify, video_digest
from .audit_audio import aligned, loudness, metrics, samples


def transient_peaks(source, start, length):
    signal = np.frombuffer(ffmpeg("-ss", start, "-i", source, "-t", length,
                                  "-ac", 1, "-ar", 48000, "-f", "f32le", "-", capture=True), "<f4")
    size, stride = 1920, 480
    windows = np.lib.stride_tricks.sliding_window_view(signal, size)[::stride]
    spectrum = np.log1p(np.abs(np.fft.rfft(windows*np.hanning(size), axis=1)))
    flux = np.maximum(0, np.diff(spectrum, axis=0)).mean(axis=1)
    ranked = []
    for index in np.argsort(flux)[::-1]:
        time = start+(index+2.5)*stride/SR
        if all(abs(time-other["source_seconds"])>.18 for other in ranked):
            ranked.append(dict(source_seconds=round(time,3), flux=round(float(flux[index]),5)))
        if len(ranked)==5:
            break
    return ranked


def build(source, original, destination, climax, original_offset):
    meta = json.loads(original.with_suffix(".json").read_text())
    visual_frame = meta["visible_escape_frame"]
    fps = meta["fps"]
    visual_cue = visual_frame/fps
    total = meta["end_frame_exclusive"]/fps
    keys = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-skip_frame",
                                    "nokey", "-show_entries", "frame=best_effort_timestamp_time",
                                    "-of", "csv=p=0", str(original)], text=True)
    keyframes = [round(float(line.split(",")[0])*fps) for line in keys.splitlines() if line.strip()]
    first = max(frame for frame in keyframes if frame/fps <= visual_cue-2.75)
    cut = first/fps
    clip_duration = total-cut
    clip_cue = (visual_frame-first)/fps
    destination.mkdir(parents=True, exist_ok=False)
    report = dict(original_frame=visual_frame, original_visible_escape=visual_cue,
                  physical_clearance=meta["simulation"]["final_escape"],
                  original_start_frame=first, clip_first_empty_frame=visual_frame-first,
                  clip_reveal_seconds=clip_cue, candidates={},
                  old_passage_onsets=transient_peaks(source, original_offset+visual_cue-1.5, 3),
                  aligned_passage_onsets=transient_peaks(source, climax-1.5, 3))
    with TemporaryDirectory(dir=destination) as tmp:
        visual = Path(tmp)/"visual.mp4"
        ffmpeg("-n", "-ss", cut, "-i", original, "-map", "0:v:0", "-c:v", "copy", visual)
        stream = probe(visual)["streams"][0]
        if abs(float(stream["start_time"])) > 1e-7 or int(stream["nb_frames"]) != meta["end_frame_exclusive"]-first:
            raise ValueError("The copied excerpt does not start on the expected keyframe.")
        digest = video_digest(visual)
        for name, profile, aligned_music in (
            ("A-approved-profile", "Approved Smooth Hall", False),
            ("B-cleaner-enclosure", "Cleaner Enclosure", False),
            ("C-diffuse-hall", "Diffuse Hall (Review)", False),
            ("D-climax-aligned", "Diffuse Hall (Review)", True),
        ):
            settings = PROFILES[profile]
            # Render identical prior filter history for A–C. D uses one second of
            # preroll because the approved 45s moment cannot align to a 55s full clip.
            offset = climax-clip_cue-1 if aligned_music else original_offset
            excerpt_start = 1 if aligned_music else cut
            pcm = Path(tmp)/f"{name}.wav"
            process(source, pcm, offset=offset, duration=excerpt_start+clip_duration,
                    escape=excerpt_start+clip_cue, settings=settings)
            wav = destination/f"{name}.wav"
            at = round(excerpt_start*SR)
            ffmpeg("-n", "-i", pcm, "-af", f"atrim=start_sample={at},asetpts=PTS-STARTPTS",
                   "-c:a", "pcm_s24le", wav)
            video = destination/f"{name}.mp4"
            ffmpeg("-n", "-i", visual, "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                   "-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart", video)
            verify(video, clip_duration)
            if video_digest(video)!=digest:
                raise ValueError("Encoded candidate changed the copied visual packets.")
            encoded, expected = samples(video), samples(wav)
            sample = round(clip_cue*SR)
            fade = round(settings["transition"]*SR)
            comparison = {key: aligned(encoded, expected, window) for key, window in {
                "trapped":slice(SR, sample-SR//4),
                "opening":slice(sample, sample+fade),
                "hall":slice(sample+fade+SR//4, sample+2*SR)}.items()}
            report["candidates"][name] = dict(
                source_climax=offset+excerpt_start+clip_cue,
                source_first_sample=round((offset+excerpt_start)*SR),
                reveal_sample=sample, full_hall_sample=sample+fade,
                encoded_alignment=comparison, trapped=metrics(encoded[SR:sample-SR//4]),
                hall=metrics(encoded[sample+fade+SR//4:sample+2*SR]), **loudness(video))
            print(video, flush=True)
    (destination/"verification.json").write_text(json.dumps(report, indent=2)+"\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("original", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--climax", type=float, default=45.)
    parser.add_argument("--original-offset", type=float, default=35.)
    args = parser.parse_args()
    build(args.source, args.original, args.destination, args.climax, args.original_offset)


if __name__ == "__main__":
    main()
