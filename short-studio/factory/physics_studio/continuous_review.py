"""Build a bounded stream-copy review and physics/audio diagnostics."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

from .acoustic_state import blend_for, observe
from .audio import SR, ffmpeg, mux, probe, process, profile, verify, video_digest
from .audit_audio import aligned, loudness, samples
from .engines import V14, Settings, World


def plot(path, rows, envelope, start, stop, crossings, hz):
    width, height = 1600, 630
    image = Image.new("RGB", (width, height), "#111019")
    draw = ImageDraw.Draw(image)
    x0, x1 = 105, 1575
    draw.text((24, 18), "V14 repeated acoustic crossings | encoded review time", fill="#fff")
    draw.text((24, 41), "Ball radius in white | live boundary in pink | outward in mint | return in orange", fill="#ccc")
    colors = {"out": "#77e2c5", "in": "#ffa580"}
    t_to_x = lambda t: x0+(x1-x0)*(t-start)/(stop-start)
    for t in range(int(stop-start)+1):
        x = t_to_x(start+t)
        draw.line((x, 74, x, 575), fill="#343040")
        draw.text((x, 586), str(t)+"s", fill="#ddd")
    lo, hi = round(start*hz), round(stop*hz)
    portion = rows[lo:hi]
    for event in crossings:
        if start <= event.time < stop:
            x = t_to_x(event.time)
            draw.line((x, 74, x, 575), fill=colors["out" if event.outside else "in"])
    yy = [(230, 86), (360, 271), (557, 413)]
    draw.text((15,90),"Radius",fill="#ddd")
    draw.text((15,274),"State",fill="#ddd")
    draw.text((15,416),"Hall blend",fill="#ddd")
    draw.text((15,435),"0–100%",fill="#ddd")
    maximum = np.nanmax(portion[:,2:5:2])
    step = max(1, len(portion)//3000)
    for column, color in ((4,"#e486bf"),(2,"#faf8f6"),(5,"#eeedfa")):
        bottom, top = yy[0 if column != 5 else 1]
        scale = maximum if column != 5 else 1.
        points = [(t_to_x(start+i/hz), bottom-(bottom-top)*v/scale)
                  for i,v in enumerate(portion[:,column]) if i%step==0 and np.isfinite(v)]
        draw.line(points, fill=color, width=2)
    bottom, top = yy[2]
    stride = max(1,len(envelope)//6000)
    draw.line([(t_to_x(start+i/SR), bottom-(bottom-top)*float(envelope[i]))
               for i in range(0,len(envelope),stride)], fill="#bda9ff", width=2)
    image.save(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--source-offset", type=float, default=35.)
    args = parser.parse_args()
    original = V14/"exports/v14-reference-matched-1080p.mp4"
    original_meta = json.loads(original.with_suffix(".json").read_text())
    config = Settings(**original_meta["settings"])
    # Start on an existing IDR and end just before the IDR with the finale.
    first, stop, fps = 2144, 3316, 60
    start, end = first/fps, stop/fps
    count = round(end*SR)
    rows, crossings, world = observe(config, end, World)
    expected = [e for e in original_meta["events"] if e["time"] < end]
    if [asdict(e) for e in world.events if e.time < end] != expected:
        raise ValueError("Acoustic replay differs from the approved visual simulation.")
    selected = [asdict(e) | {"clip_seconds": e.time-start} for e in crossings if start<=e.time<end]
    acoustic = profile("Diffuse Hall (Review)", {})
    full_blend = blend_for(crossings, end, acoustic["attack"], acoustic["release"])
    envelope = full_blend[round(start*SR):count]
    out = args.destination
    out.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory(dir=out) as directory:
        work = Path(directory)
        visual = work/"visual.mp4"
        ffmpeg("-n", "-ss", start, "-i", original, "-map", "0:v:0", "-frames:v", stop-first,
               "-c:v", "copy", visual)
        stream = probe(visual)["streams"][0]
        if float(stream["start_time"]) != 0 or int(stream["nb_frames"]) != stop-first:
            raise ValueError("Excerpt did not land on the expected visual frame range.")
        report = dict(original_start_frame=first, original_end_frame_exclusive=stop, fps=fps,
                      seconds=end-start, source_start_sample=round((args.source_offset+start)*SR),
                      tick_rate=config.step_hz, attack=acoustic["attack"], release=acoustic["release"],
                      crossings=selected, encoded={})
        for name, gain in (("V14-continuous-acoustics", full_blend),
                           ("V14-constant-muffled-control", np.zeros_like(full_blend))):
            full = work/f"{name}.wav"
            process(args.source, full, offset=args.source_offset, duration=end, settings=acoustic,
                    blend=gain)
            pcm = out/f"{name}.wav"
            ffmpeg("-n", "-i", full, "-af", f"atrim=start_sample={round(start*SR)},asetpts=PTS-STARTPTS",
                   "-c:a", "pcm_s24le", pcm)
            video = out/f"{name}.mp4"
            mux(visual, pcm, video)
            verify(video, end-start)
            if video_digest(visual) != video_digest(video):
                raise ValueError("Comparison changed a visual packet.")
            encoded, reference = samples(video), samples(pcm)
            report["encoded"][name] = {
                **loudness(video),
                "alignment": aligned(encoded, reference, slice(SR, 5*SR)),
            }
            print(video, flush=True)
    lo, hi = round(start*config.step_hz),round(end*config.step_hz)
    np.savez_compressed(out/"timeline-data.npz", physics=rows[lo:hi],
                        columns=["x","y","ball_radius","ring","ring_radius","outside","gap","crossing_token"],
                        blend=envelope, fps=fps, tick_hz=config.step_hz, sample_rate=SR, start=start)
    plot(out/"timeline.png", rows, envelope, start, end, crossings, config.step_hz)
    (out/"timeline.json").write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    main()
