"""Produce the matched frame sheet and measure the decoded deliverable."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from physics import Event
from render import SR, mix

ROOT = Path(__file__).resolve().parent.parent.parent
V8 = Path(__file__).resolve().parent
REFERENCE = ROOT/"references/simulations/WhatsApp Video 2026-12-06 at 14.20.29.mp4"


def still(video, time):
    seek = max(0., time-.00025)
    data = subprocess.check_output(["ffmpeg", "-v", "error", "-threads", "2", "-ss", f"{seek:.8f}",
                                    "-i", str(video), "-frames:v", "1", "-vf", "scale=240:426",
                                    "-f", "image2pipe", "-vcodec", "png", "-threads", "1", "-"])
    return Image.open(io.BytesIO(data)).convert("RGB")


def pcm(video, samplerate):
    data = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(video), "-vn",
                                    "-ar", str(samplerate), "-ac", "2", "-f", "s16le", "-"])
    return np.frombuffer(data, "<i2").reshape(-1, 2).astype(np.float32)/32768


def summarize(sound, sr):
    width = sr//20
    windows = sound[:len(sound)//width*width,0].reshape(-1,width)
    spectrum = (np.abs(np.fft.rfft(windows*np.hanning(width)))**2).sum(0)
    hz = np.fft.rfftfreq(width, 1/sr)
    return dict(rms=float(np.mean(sound*sound)**.5), peak=float(abs(sound).max()),
                correlation=float(np.corrcoef(sound.T)[0, 1]),
                below_200_hz_fraction=float(spectrum[hz<200].sum()/spectrum.sum()))


def compare(video, trace, output):
    passes = [e for e in trace["events"] if e["kind"] == "pass"]
    hz = trace["fps"]
    def at_count(count):
        return next(i/hz for i, frame in enumerate(trace["frames"]) if frame[1] <= count)
    times = [("Opening", 0, 0.),
             ("First passage", 89/30, at_count(1999)),
             ("About 1,500 arcs", 622/30, at_count(1485)),
             ("About 500 arcs", 1463/30, at_count(489)),
             ("About 78 arcs", 1706/30, at_count(78)),
             ("First zero", 1745/30, at_count(0)),
             ("Circular burst", 58.50, round((passes[-1]["time"]+.37)*hz)/hz)]
    image = Image.new("RGB", (240*len(times), 950), "#100b10")
    d = ImageDraw.Draw(image)
    font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 15)
    title = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 18)
    for col, (stage, ref, v6) in enumerate(times):
        x = col*240
        d.text((x+8, 6), stage, font=title, fill="#faeaef")
        for row, (path,time,label) in enumerate(((REFERENCE,ref,"Reference"),(video,v6,"V8"))):
            y = 32+row*455
            image.paste(still(path,time), (x,y))
            d.text((x+8,y+428), f"{label}  {time:.3f} s", font=font, fill="#fff6f7")
    image.save(output, quality=92)
    return times


def validate(video, trace):
    metadata = json.loads(subprocess.check_output(["ffprobe", "-v", "error",
                         "-show_streams", "-show_format", "-of", "json", str(video)]))
    v, a = metadata["streams"]
    assert (v["width"],v["height"],v["avg_frame_rate"]) == (1080,1920,"60/1")
    assert v["codec_name"] == "h264" and a["codec_name"] == "aac" and a["channels"] == 2
    assert int(v["nb_frames"]) == len(trace["frames"])
    assert abs(float(v["duration"])-float(a["duration"])) <= 1/60
    assert float(a["start_time"]) == float(v["start_time"]) == 0
    events = [Event(**event) for event in trace["events"]]
    count = trace["settings"]["rings"]
    live = set(range(count))
    index = 0
    for frame in trace["frames"]:
        for event in events[index:frame[2]]:
            if event.kind == "pass":
                live.remove(event.ring)
        index = frame[2]
        assert len(live) == frame[1]
    assert not live
    print(f"Frame-by-frame count audit passed for {len(trace['frames'])} frames.")
    output = pcm(video, SR)
    with tempfile.TemporaryDirectory(prefix="ring-review-") as scratch:
        wav_path = Path(scratch)/"synth.wav"
        mix(events, len(trace["frames"])/trace["fps"], wav_path, trace["settings"]["seed"], True, trace["settings"]["audio_gain"])
        with wave.open(str(wav_path)) as wav:
            expected = np.frombuffer(wav.readframes(wav.getnframes()), "<i2").reshape(-1, 2)
    max_lag = 0
    for event in (next(e for e in events if e.kind=="pass"),
                  events[len(events)//2], next(e for e in reversed(events) if e.kind=="pass")):
        # Cross-correlate the synth transient with decoded AAC within ±5 ms.
        begin = round(event.time*SR)
        segment = output[begin-240:begin+2640,0]
        kernel = expected[begin:begin+2400,0].astype(np.float32)
        match = np.correlate(segment, kernel, "valid")
        lag = int(np.argmax(match))-240
        max_lag = max(max_lag, abs(lag))
        print(f"{event.kind} at {event.time:.6f}s: decoded audio lag {lag} samples.")
    assert max_lag <= SR*.005
    print("Video", v["width"], v["height"], v["avg_frame_rate"], v["nb_frames"], v["duration"])
    print("Audio", a["sample_rate"], a["channels"], a["duration"])
    print("Reference audio", summarize(pcm(REFERENCE, 24000), 24000))
    print("V8 audio", summarize(output, SR))
    with video.open("rb") as file:
        print("SHA-256", hashlib.file_digest(file, "sha256").hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", type=Path, default=V8/"ring-v8-1080x1920-60fps.mp4")
    parser.add_argument("--trace", type=Path, default=V8/"trace.json")
    parser.add_argument("--sheet", type=Path, default=V8/"comparison.jpg")
    args = parser.parse_args()
    trace = json.loads(args.trace.read_text())
    validate(args.video, trace)
    print("Matched stages", compare(args.video, trace, args.sheet))
