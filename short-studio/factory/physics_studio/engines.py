"""Simulation registry. Studio jobs dispatch through the registered adapter."""
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
V14 = ROOT/"simulations/ring-v14"
sys.path.append(str(V14))
from physics import Settings, World
from cache import simulation
from search import assess
from render import Painter, mix

CAMERAS = json.loads((V14/"framing-presets.json").read_text())
BASE = json.loads((V14/"default.json").read_text())
GENERATION = BASE.pop("generation")
BASE.pop("audio")
STYLE = {"arc_color", "background_color", "pellet_colors"}
FIELDS = dict(rings=(1, 2500), pellet=(.5, 12), pitch=(.5, 8), stroke=(.1, 5),
              gravity=(0, 2800), orientation=(-2*math.pi, 2*math.pi), spin=(-1.2, 1.2), gap=(.14, 2), feed_limit=(0, 850),
              feed_response=(0, 100), restitution=(.8, 1), seed=(0, 2**32-1),
              vx=(-2500, 2500), vy=(-2500, 2500))
VERSION = hashlib.sha256(b"".join((V14/name).read_bytes() for name in
                         ("physics.py", "search.py", "render.py", "shade.c", "cache.py"))
                         + Path(__file__).read_bytes()).hexdigest()[:16]


def number(value, lo, hi):
    val = float(value)
    if not math.isfinite(val) or not lo <= val <= hi:
        raise ValueError(f"Enter a number between {lo} and {hi}.")
    return val


class Rings:
    id = "balls-rings"
    version = VERSION
    title = "Balls & Rings"
    description = "A ball escapes rotating concentric rings through their openings."
    triggers = ["final_escape"]

    def settings(self, options, style):
        if set(options)-set(FIELDS)-{"gap_distribution"} or set(style)-STYLE:
            raise ValueError("Unknown simulation control.")
        changes = {k: number(v, *FIELDS[k]) for k, v in options.items() if k in FIELDS}
        for k in ("seed", "rings"):
            if k in changes:
                if not changes[k].is_integer():
                    raise ValueError(f"{k} requires a whole number.")
                changes[k] = int(changes[k])
        if "gap_distribution" in options:
            changes["gap_distribution"] = options["gap_distribution"]
        x, y, vx, vy = BASE["balls"][0]
        changes["balls"] = ((x, y, changes.pop("vx", vx), changes.pop("vy", vy)),)
        for k, value in style.items():
            colors = value if k == "pellet_colors" else [value]
            if not 1 <= len(colors) <= 4 or any(len(rgb) != 3 or any(
                    type(channel) is not int or not 0 <= channel <= 255 for channel in rgb) for rgb in colors):
                raise ValueError("Choose a valid RGB color.")
        config = Settings(**{**BASE, **changes, **style})
        World(config)
        return config

    def simulate(self, config, tail, cache):
        # Render at either 30 or 60 by sampling this same 60 fps clock.
        world, frames = simulation(config, 60, GENERATION["duration"], tail, cache)
        return world, frames, assess(world, frames, 60)

    def still(self, config, scale, native, output):
        w = World(config)
        painter = Painter(config, w, 480, native, camera_scale=scale)
        painter.prepare_finale()
        state = (0, config.rings, 0, tuple((b.x, b.y) for b in w.balls))
        painter.render(0, state, []).save(output, "JPEG", quality=94)

    def video(self, config, world, frames, scale, height, fps, start, stop, output, native, progress):
        painter = Painter(config, world, height, native, camera_scale=scale)
        painter.prepare_finale()
        if start:
            prime = max(0, start-36)
            for event in world.events[:frames[prime][2]]:
                if event.kind == "pass":
                    painter.alive[event.ring] = 0
            painter.event_index = frames[prime][2]
            painter.last_t = prime/60
        command = ["ffmpeg", "-nostdin", "-v", "error", "-n", "-f", "rawvideo",
                   "-pixel_format", "rgb24", "-video_size", f"{painter.width}x{height}",
                   "-framerate", str(fps), "-i", "-", "-an", "-c:v", "libx264",
                   "-preset", "veryfast", "-crf", "17", "-threads", "2",
                   "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output)]
        with subprocess.Popen(command, stdin=subprocess.PIPE) as proc:
            try:
                for i in range(start, stop, 60//fps):
                    trail = [s[3] for s in frames[max(0, i-7):i:2]]
                    proc.stdin.write(painter.render(i/60, frames[i], trail).tobytes())
                    if (i-start)%120 == 0:
                        progress(i-start, stop-start)
            finally:
                proc.stdin.close()
            if proc.wait():
                raise ValueError("Video encoder failed.")

    def shader(self, output):
        subprocess.run(["cc", "-O3", "-dynamiclib", str(V14/"shade.c"), "-o", str(output)], check=True)

    effects = staticmethod(mix)


REGISTRY = {Rings.id: Rings()}
