"""Build a stage-matched review sheet using two decoded MP4s and native V14 stills."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw

from cache import simulation
from physics import Settings
from render import Painter, ROOT
from search import assess, REFERENCE_COUNTS


def decoded(path, time):
    result = subprocess.check_output([
        "ffmpeg", "-v", "error", "-ss", str(time), "-threads", "1", "-i", str(path),
        "-frames:v", "1", "-vf", "scale=180:320", "-threads", "1", "-f", "image2pipe",
        "-c:v", "png", "-",
    ])
    return Image.open(BytesIO(result)).convert("RGB")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--config", type=Path, default=ROOT/"default.json")
    parser.add_argument("--motion-still-sequence", action="store_true")
    args = parser.parse_args()
    repo = ROOT.parent.parent
    ref = repo/"references/simulations/WhatsApp Video 2026-12-06 at 14.20.29.mp4"
    v13 = ROOT.parent/"ring-v13/exports/seed-110-preview.mp4"
    prior = json.loads(v13.with_suffix(".json").read_text())
    ref_times = [0, 3.05, 14, 28, 56, 58.2, 59.05]
    old_pass = [e["time"] for e in prior["events"] if e["kind"] == "pass"]
    old_times = [0, old_pass[0]+.1, old_pass[356], old_pass[748], old_pass[1869],
                 old_pass[-1]+.05, old_pass[-1]+.88]
    config = json.loads(args.config.read_text())
    gen = config.pop("generation")
    config.pop("audio", None)
    fps = 60
    world, frames = simulation(Settings(**config), fps, gen["duration"], gen["post_escape"],
                               repo/".scratch/ring-v14-cache")
    metrics = assess(world, frames)
    passes = [e.time for e in world.events if e.kind == "pass"]
    new_times = [0, passes[0]+.1, passes[356], passes[748], passes[1869],
                 passes[-1]+.05, passes[-1]+.88]
    columns = ["Opening", "First passage", "1,643 left", "1,251 left", "130 left",
               "Finale", "After escape"]
    sheet = Image.new("RGB", (180*len(columns), (320+20)*3+23), (20, 14, 20))
    draw = ImageDraw.Draw(sheet)
    for x, label in enumerate(columns):
        draw.text((x*180+5, 4), label, fill="white")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp:
        native = Path(tmp)/"shade.dylib"
        subprocess.run(["cc", "-O3", "-dynamiclib", str(ROOT/"shade.c"), "-o", str(native)], check=True)
        painter = Painter(world.c, world, 960, native)
        painter.prepare_finale()
        for column, (t_ref, t_old, t_new) in enumerate(zip(ref_times, old_times, new_times)):
            index = min(len(frames)-1, round(t_new*fps))
            for step in range(max(0, index-9, round(painter.last_t*fps)+1), index):
                painter.render(step/fps, frames[step], [])
            image = painter.render(index/fps, frames[index], [])
            for row, label, time, frame in ((0, "Reference", t_ref, decoded(ref, t_ref)),
                                            (1, "V13", t_old, decoded(v13, t_old)),
                                            (2, "V14 diagnostic", index/fps, image.resize((180, 320)))):
                y = 23+row*340
                sheet.paste(frame, (column*180, y+20))
                draw.text((column*180+5, y+3), f"{label}  {time:.2f}s", fill="white")

        detailed = Painter(world.c, world, 1920, native)
        detailed.prepare_finale()
        still = detailed.render(0, frames[0], [])
        still.crop((240, 650, 840, 1030)).save(args.output.with_name("v14-ring-detail.png"))
        if args.motion_still_sequence:
            opening = Painter(world.c, world, 480, native)
            opening.prepare_finale()
            stop = min(len(frames), round((passes[0]+1.2)*fps))
            images = [opening.render(i/fps, frames[i], []).resize((180, 320)).quantize(colors=96)
                      for i in range(0, stop, 5)]
            images[0].save(args.output.with_name("v14-opening-diagnostic.gif"),
                           save_all=True, append_images=images[1:], duration=83, loop=0)
    sheet.save(args.output, quality=94)
    print(json.dumps({"metrics": metrics,
                      "counts": {t: frames[min(len(frames)-1, round(t*fps))][1]
                                 for t, count in REFERENCE_COUNTS},
                      "comparison": str(args.output)}, indent=2))


if __name__ == "__main__":
    main()
