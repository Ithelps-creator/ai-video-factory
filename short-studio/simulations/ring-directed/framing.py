"""Compare fixed V14 camera scales using one cached simulation and bounded stills."""
import argparse
import json
from math import ceil
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw

from cache import simulation
from compare import decoded
from physics import Settings
from render import Painter, ROOT

FPS = 60


def sample_frames(painter, world, frames, indexes):
    for index in indexes:
        begin = max(0, index-FPS//2)
        if painter.event_index < frames[begin][2]:
            for event in world.events[painter.event_index:frames[begin][2]]:
                if event.kind == "pass":
                    painter.alive[event.ring] = 0
            painter.event_index = frames[begin][2]
        # Paint only the requested frame. Process recent events for its optical effects.
        if index and painter.last_t == 0:
            painter.last_t = begin/FPS
        trail = [state[3] for state in frames[max(0, index-7):index:2]]
        yield painter.render(index/FPS, frames[index], trail)


def framing_metrics(world, frames, scale):
    balls = [(i, x, y) for i, (_, remaining, _, positions) in enumerate(frames)
             if remaining for x, y in positions]
    crop = [(i, x, y) for i, x, y in balls if abs(x)*scale+world.c.pellet*scale > 540
            or not -1920*.518+world.c.pellet*scale <= y*scale <= 1920*.482-world.c.pellet*scale]
    return {"camera_scale": scale, "initial_inner_diameter_pct_width": 200*world.c.inner*scale/1080,
            "ball_diameter_pct_width": 200*world.c.pellet*scale/1080,
            "physical_pitch_pct_width": 100*world.c.pitch*scale/1080,
            "trapped_ball_frames_checked": len(balls), "trapped_ball_frames_cropped": len(crop),
            "first_crop_seconds": crop[0][0]/FPS if crop else None}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    repo = ROOT.parent.parent
    ref = repo/"references/simulations/WhatsApp Video 2026-12-06 at 14.20.29.mp4"
    config = json.loads((ROOT/"default.json").read_text())
    generation = config.pop("generation")
    config.pop("audio")
    world, frames = simulation(Settings(**config), FPS, generation["duration"],
                               generation["post_escape"], repo/".scratch/ring-v14-cache")
    scales = json.loads((ROOT/"framing-presets.json").read_text())
    passes = [e for e in world.events if e.kind == "pass"]
    times = [0, 3.067, 14, 28, 42, 56, 58.417]
    indexes = [0, round(3.067*FPS), 14*FPS, 28*FPS, 42*FPS,
               ceil(passes[1869].time*FPS), ceil((passes[-1].time+.25)*FPS)]
    captions = ["Opening", "First burst", "Early", "Middle", "Late", "About 130 left", "Finale"]
    args.directory.mkdir(parents=True, exist_ok=True)
    sheet = Image.new("RGB", (180*len(times), 23+340*4), (18, 15, 19))
    detail = Image.new("RGB", (320*len(scales), 190), (18, 15, 19))
    labels = ImageDraw.Draw(sheet)
    detail_labels = ImageDraw.Draw(detail)
    for column, (caption, time) in enumerate(zip(captions, times)):
        x = column*180
        labels.text((x+4, 4), caption, fill="white")
        labels.text((x+4, 26), f"Pink reference   {time:.2f}s", fill="white")
        sheet.paste(decoded(ref, time), (x, 43))
    with TemporaryDirectory() as scratch:
        native = Path(scratch)/"shade.dylib"
        subprocess.run(["cc", "-O3", "-dynamiclib", str(ROOT/"shade.c"), "-o", str(native)], check=True)
        for row, (name, scale) in enumerate(scales.items(), 1):
            painter = Painter(world.c, world, 1920, native, camera_scale=scale)
            painter.prepare_finale()
            detail_labels.text(((row-1)*320+4, 4), f"{name}  |  native 1080-wide crop", fill="white")
            for column, (index, image) in enumerate(zip(indexes, sample_frames(painter, world, frames, indexes))):
                if column == 0:
                    detail.paste(image.crop((380, 535, 700, 705)), ((row-1)*320, 20))
                x, y = column*180, 23+row*340
                labels.text((x+4, y+3), f"{name}  {index/FPS:.2f}s", fill="white")
                sheet.paste(image.resize((180, 320), Image.Resampling.LANCZOS), (x, y+20))
    sheet.save(args.directory/"camera-comparison.jpg", quality=94)
    detail.save(args.directory/"ring-spacing-detail.png")
    report = {name: framing_metrics(world, frames, scale) for name, scale in scales.items()}
    (args.directory/"camera-metrics.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
