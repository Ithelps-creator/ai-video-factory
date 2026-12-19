"""Sample consecutive rendered diagnostic stills at matched physical events."""
import json
from pathlib import Path
import subprocess
import tempfile

from PIL import Image, ImageDraw
from physics import Settings
from render import ROOT, Painter, simulate, mix
from review import REFERENCE, still


def main():
    output = ROOT.parents[1] / ".scratch/ring-v8"
    output.mkdir(parents=True, exist_ok=True)
    settings = Settings(**json.loads((ROOT/"default.json").read_text()))
    world, frames = simulate(settings, 60, 70)
    passes = [event for event in world.events if event.kind == "pass"]
    cases = [(89/30, passes[0].time, "First release"),
             (1745/30, passes[-1].time, "Last release")]
    tile = (162, 288)
    sheet = Image.new("RGB", (6*tile[0], 4*(tile[1]+18)), "#27131e")
    draw = ImageDraw.Draw(sheet)
    with tempfile.TemporaryDirectory() as scratch:
        native = Path(scratch)/"shade.dylib"
        subprocess.run(["cc", "-O3", "-dynamiclib", str(ROOT/"shade.c"), "-o", str(native)], check=True)
        for group, (reference, simulated, label) in enumerate(cases):
            painter = Painter(settings, world, tile[1]*2, native)
            painter.prepare_finale()
            base = round(simulated*60)
            painter.render((base-5)/60, frames[base-5], [])
            for column, offset in enumerate((-2, -1, 0, 1, 2, 3)):
                idx = base+offset*2
                ref_time = reference+offset/30
                render = painter.render(idx/60, frames[idx], [record[3] for record in frames[idx-6:idx:2]])
                for row, (image, caption) in enumerate(((still(REFERENCE,ref_time),
                    f"Ref {label} {ref_time:.3f}"), (render, f"V8 {label} {idx/60:.3f}"))):
                    y = (group*2+row)*(tile[1]+18)
                    x = column*tile[0]
                    sheet.paste(image.resize(tile, Image.Resampling.LANCZOS), (x, y))
                    draw.text((x+3, y+tile[1]+2), caption, fill="white")
    sheet.save(output/"matched-consecutive.jpg",quality=93)
    mix(world.events, len(frames)/60, output/"v8-synth.wav", settings.seed, not world.remaining, settings.audio_gain)


if __name__ == "__main__":
    main()
