"""Render the Escape the Rings V14 engine locally with NumPy, Pillow, a tiny C shader and FFmpeg."""
import argparse
import ctypes
import colorsys
import hashlib
from dataclasses import asdict
import json
import os
from math import cos, exp, hypot, pi, sin
from pathlib import Path
import subprocess
import tempfile
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from physics import Settings
from music import MusicSettings, decode_music, write_music
from search import assess, select
from cache import simulation

ROOT = Path(__file__).resolve().parent
SR = 48000


def mix(events, duration, path, seed, completed=False, gain=4.3):
    rng = np.random.default_rng(seed+3)
    mixdown = np.zeros((round(duration*SR), 2), np.float32)
    clock = np.arange(len(mixdown), dtype=np.float32)/SR
    swell = .5+.5*np.sin(2*pi*.19*clock)
    pad = (.004*np.sin(2*pi*110*clock)+.007*np.sin(2*pi*247.0*clock)
           +.008*np.sin(2*pi*329.63*clock+np.sin(2*pi*.23*clock)))*swell
    for ch in range(2):
        mixdown[:, ch] = pad+.005*np.sin(2*pi*(220+ch*.42)*clock)*swell

    def add(start, signal, pan):
        begin = round(start*SR)
        size = min(len(signal), len(mixdown)-begin)
        if size > 0:
            pan = np.clip(pan, -.9, .9)
            mixdown[begin:begin+size] += signal[:size,None]*np.sqrt([(1-pan)/2, (1+pan)/2])

    last_pass = -5
    last_accent = -5
    final_pass = next((i for i in range(len(events)-1, -1, -1)
                       if events[i].kind == "pass"), -1) if completed else -1
    for index, event in enumerate(events):
        is_pass = event.kind == "pass"
        if not is_pass and event.strength < 14:
            continue
        finale = index == final_pass
        accent = is_pass and (event.time-last_pass > .16 or event.time-last_accent > .34)
        length = 1.4 if finale else .32 if accent else .105
        t = np.arange(round(length*SR))/SR
        noise = rng.standard_normal(len(t))
        bright = np.diff(noise, prepend=0)
        pitch = rng.uniform(.91, 1.10)
        energy = min(1., event.strength/620)
        if finale or accent:
            last_accent = event.time
            sig = (.26*np.sin(2*pi*(61*t+3.5*(1-np.exp(-t*20))))*np.exp(-t*(5 if finale else 12))
                   + .064*noise*np.exp(-t*32)
                   + .23*np.sin(2*pi*340*pitch*t)*np.exp(-t*15)
                   + .105*np.sin(2*pi*570*pitch*t)*np.exp(-t*22))
            if finale:
                for j, hz in enumerate((196, 293.67, 392, 587.33, 783.99)):
                    sig += .065*np.sin(2*pi*hz*t+.22*j)*np.exp(-t*(3+j*.7))
                sig += .06*bright*np.exp(-t*10)
        elif is_pass:
            sig = (.025*np.sin(2*pi*(78*t+1.1*(1-np.exp(-t*46))))*np.exp(-t*34)
                   + .055*np.sin(2*pi*630*pitch*t)*np.exp(-t*55)
                   + .009*bright*np.exp(-t*99))*(.55+.45*energy)
        else:
            sig = (.15*np.sin(2*pi*235*pitch*t)*np.exp(-t*39)
                   + .077*np.sin(2*pi*1220*pitch*t)*np.exp(-t*62)
                   + .012*bright*np.exp(-t*115))*(.16+.84*energy)
        sig *= np.minimum(t/.0013, 1)
        pan = event.x/315
        add(event.time, sig, pan)
        add(event.time+.026, sig*.24, -.32-pan*.56)
        if is_pass:
            last_pass = event.time
    edge = min(round(.17*SR), len(mixdown)//2)
    mixdown[-edge:] *= np.linspace(1, 0, edge)[:,None]
    mixdown = np.tanh(gain*mixdown)*.81
    with wave.open(str(path), "wb") as out:
        out.setparams((2, 2, SR, 0, "NONE", ""))
        out.writeframes((mixdown*32767).astype("<i2").tobytes())


class Painter:
    def __init__(self, settings, world, height, native, *, camera_scale=1.):
        self.c, self.world = settings, world
        self.width = height*9//16
        self.height = height
        if not np.isfinite(camera_scale) or camera_scale <= 0:
            raise ValueError("Camera scale must be positive and finite.")
        viewport_scale = self.width/1080
        self.scale = viewport_scale*camera_scale
        self.center = self.width/2, height*.518
        y, x = np.ogrid[:height, :self.width]
        x = ((x-self.center[0])/self.scale).astype(np.float32)
        y = ((y-self.center[1])/self.scale).astype(np.float32)
        self.r = np.hypot(x, y)
        safe_r = np.maximum(self.r, .001)
        self.cx, self.sy = x/safe_r, y/safe_r
        rng = np.random.default_rng(settings.seed+1)
        texture = (.96 + .028*np.sin(x*.019+2*np.cos(y*.014))
                   + .017*np.cos(y*.037+x*.028)
                   + .033*rng.standard_normal(self.r.shape, dtype=np.float32))
        self.grain = np.ascontiguousarray(texture*(1-.24*np.minimum(self.r/1000, 1)), dtype=np.float32)
        self.phase = np.array(world.phase)
        self.spin = np.array(world.spin)
        self.gap = np.cos(world.half).astype(np.float32)
        self.gap_sin = np.sin(world.half).astype(np.float32)
        self.background = np.array(settings.background_color, np.float32)
        self.alive = np.ones(settings.rings, np.uint8)
        self.event_index = 0
        self.power = 0.
        self.sparks = []
        self.rng = rng
        self.blast = None
        self.image = np.empty((height, self.width, 3), np.uint8)
        self.color = np.array(settings.arc_color, np.float32)
        self.shade = ctypes.CDLL(str(native)).shade
        pointer = ctypes.c_void_p
        number = ctypes.c_float
        self.shade.argtypes = [ctypes.c_int, *([pointer]*6), ctypes.c_int,
                               number, number, number, number, *([pointer]*5),
                               number, number, pointer, pointer, pointer]
        self.shade.restype = None
        self.font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                                      max(10, round(125*viewport_scale)))
        self.last_t = 0.

    def screen(self, x, y):
        return self.center[0]+self.scale*x, self.center[1]+self.scale*y

    def render(self, t, state, trail):
        feed, remaining, n, balls = state
        self.power *= exp(-5.2*(t-self.last_t))
        self.last_t = t
        for event in self.world.events[self.event_index:n]:
            is_pass = event.kind == "pass"
            if is_pass:
                self.alive[event.ring] = 0
                self.power = min(1., self.power+.055)
            else:
                self.power = min(1., self.power+.036*min(1., event.strength/400))
            for _ in range(0 if is_pass else 2):
                angle = self.rng.uniform(0, 2*pi)
                speed = self.rng.uniform(25, 150)
                self.sparks.append((event.time, event.x, event.y, speed*cos(angle),
                                    speed*sin(angle), self.rng.uniform(.15, .38)))
            if is_pass:
                radius = hypot(event.x, event.y)
                end = self.world.phase[event.ring] + self.world.spin[event.ring]*event.time + self.world.half[event.ring]
                if hasattr(self.world, "control_angle"):
                    end = self.world.control_angle(event.ring,event.time,end-self.world.half[event.ring])+self.world.half[event.ring]
                sweep = 2*pi-2*self.world.half[event.ring]
                for _ in range(1):
                    phi = end+self.rng.uniform(0, sweep)
                    ux, uy = cos(phi), sin(phi)
                    speed = self.rng.uniform(28, 115)
                    self.sparks.append((event.time, radius*ux, radius*uy, speed*ux,
                                        speed*uy, self.rng.uniform(.18, .48)))
            if is_pass and not np.any(self.alive) and self.blast is None:
                radius = max(1., hypot(event.x, event.y)-self.c.pellet-self.c.stroke/2)
                self.blast = event.time, radius
        self.event_index = n
        remaining_id = int(np.argmax(self.alive)) if remaining else self.c.rings-1
        inner = self.c.inner+remaining_id*self.c.pitch-feed
        angle = self.phase+self.spin*t
        if hasattr(self.world, "paint_angles"):
            self.world.paint_angles(angle, t)
        phase_x, phase_y = np.cos(angle).astype(np.float32), np.sin(angle).astype(np.float32)
        distance = self.r-inner
        light = (1. if remaining else exp(-max(0, t-(self.blast or (t,))[0])*6))
        rim = np.ascontiguousarray(np.exp(-(distance/2.9)**2)*light, dtype=np.float32)
        halo = np.ascontiguousarray(np.exp(-(distance/64.)**2)*light, dtype=np.float32)
        self.shade(self.r.size, self.r.ctypes.data, self.cx.ctypes.data, self.sy.ctypes.data,
                   self.grain.ctypes.data, rim.ctypes.data, halo.ctypes.data,
                   self.c.rings, self.c.inner-feed, self.c.pitch, self.c.stroke, inner,
                   phase_x.ctypes.data, phase_y.ctypes.data, self.gap.ctypes.data, self.gap_sin.ctypes.data,
                   self.alive.ctypes.data, self.power*light*self.c.glow, 1/self.scale,
                   self.color.ctypes.data, self.background.ctypes.data, self.image.ctypes.data)
        image = Image.fromarray(self.image)
        draw = ImageDraw.Draw(image, "RGBA")
        self.sparks = [spark for spark in self.sparks if t-spark[0] < spark[-1]]
        for birth, sx, sy, vx, vy, life in self.sparks:
            age = t-birth
            px, py = self.screen(sx+vx*age, sy+vy*age+95*age*age)
            dot(draw, px, py, 1.25*self.scale, (255, 178, 214, round(170*(1-age/life))))
        if remaining and self.c.chamber and self.c.guide_visible:
            cx, cy = self.center
            radius = self.c.chamber*self.scale
            draw.ellipse((cx-radius, cy-radius, cx+radius, cy+radius),
                         outline=(178, 90, 131, 73), width=max(1, round(1.15*self.scale)))
        if self.blast:
            birth, ring_radius = self.blast
            age = max(0, t-birth)
            if age < .23:
                flash = Image.new("RGB", image.size, (255, 214, 236))
                image = Image.blend(image, flash, .68*exp(-age*21))
                draw = ImageDraw.Draw(image, "RGBA")
            for j in range(3):
                r = (ring_radius+(138+j*79)*age-j*26)*self.scale
                if r > 0:
                    alpha = int(239*exp(-2.8*age)/(1+j*.42))
                    cx, cy = self.center
                    draw.ellipse((cx-r, cy-r, cx+r, cy+r), outline=(255, 131+j*48, 206, alpha),
                                 width=max(1, round((4.0-j*.6)*self.scale)))
            for j, phi, speed, spread, size in self.debris:
                r = ring_radius+spread+speed*age
                px, py = self.screen(r*cos(phi),r*sin(phi))
                dot(draw, px, py, size*self.scale, (255, 151+j%85, 199+j%56,
                    round((166+j%85)*exp(-age*(1.4+(j%12)/8)))))
        for idx, (x, y) in enumerate(balls):
            base = self.c.pellet_colors[idx%len(self.c.pellet_colors)]
            hue, sat, mag = colorsys.rgb_to_hsv(*(channel/255 for channel in base))
            rgb = tuple(round(channel*255) for channel in
                        colorsys.hsv_to_rgb((hue+t*.23)%1, sat, mag))
            for j, prev in enumerate(trail[::-1]):
                px, py = self.screen(*prev[idx])
                dot(draw, px, py, max(.6, (self.c.pellet*.60-j*.35)*self.scale), (*rgb, max(0, 27-j*8)))
            px, py = self.screen(x, y)
            for radius, alpha in ((self.c.pellet*2.8, 8), (self.c.pellet*1.8, 27), (self.c.pellet*1.25, 90), (self.c.pellet, 255)):
                dot(draw, px, py, radius*self.scale, (*rgb, alpha))
            dot(draw, px, py, max(.7, 1.35*self.scale), (255, 251, 245, 255))
        draw.text(self.center, str(remaining), anchor="mm", font=self.font,
                  fill=(255, 251, 250, round(255*light)), stroke_width=0)
        return image

    def prepare_finale(self):
        self.debris = [(j, self.rng.uniform(0, 2*pi), self.rng.uniform(20, 460),
                        self.rng.normal(0, 21), self.rng.uniform(.7, 2.75)) for j in range(1100)]


def dot(draw, x, y, r, fill):
    draw.ellipse((x-r, y-r, x+r, y+r), fill=fill)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--config", type=Path, default=ROOT/"default.json")
    parser.add_argument("--start", type=float, default=0)
    parser.add_argument("--duration", type=float)
    parser.add_argument("--limit", type=float, help="Maximum simulation duration in seconds")
    parser.add_argument("--music", type=Path, help="Local MP3, WAV or M4A")
    parser.add_argument("--music-offset", type=float)
    parser.add_argument("--post-escape", type=float)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--search", type=int, default=1, help="Number of consecutive seeds to test")
    parser.add_argument("--take", type=int, default=1)
    parser.add_argument("--select-only", type=Path, help="Save chosen configurations without rendering")
    parser.add_argument("--height", type=int, choices=[480, 960, 1920], default=1920)
    parser.add_argument("--camera-scale", type=float, help="Fixed world magnification around the ring center")
    parser.add_argument("--fps", type=int, choices=[30, 60], default=60)
    parser.add_argument("--trace", type=Path)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--slow-motion", type=int, choices=(1, 2, 4), default=1)
    args = parser.parse_args()
    config = json.loads(args.config.read_text())
    generation = config.pop("generation", {})
    camera_scale = args.camera_scale if args.camera_scale is not None else generation.get("camera_scale", 1.)
    if not np.isfinite(camera_scale) or camera_scale <= 0:
        parser.error("Camera scale must be positive and finite.")
    audio_config = MusicSettings(**config.pop("audio", {}))
    if args.seed is not None:
        config["seed"] = args.seed
    settings = Settings(**config)
    limit = args.limit if args.limit is not None else generation.get("duration", 77)
    tail = args.post_escape if args.post_escape is not None else generation.get("post_escape", 3.2)
    offset = args.music_offset if args.music_offset is not None else generation.get("music_offset", 0.)
    if args.music and tail < audio_config.reveal_seconds+.25 and args.duration is None:
        parser.error("Post-escape hold must cover the reveal and at least .25 s of clear music.")
    if args.search < 1 or args.take < 1 or offset < 0:
        parser.error("Use positive search counts and a nonnegative music offset.")
    if args.camera_scale is not None:
        generation["camera_scale"] = camera_scale
    if args.search > 1 or args.select_only:
        selected = select(settings, args.fps, limit, tail, args.search, args.take,
                          generation.get("target_escape", 58.167))
        if args.select_only:
            args.select_only.mkdir(parents=True, exist_ok=True)
            for chosen, metrics in selected:
                path = args.select_only/f"seed-{chosen.seed}.json"
                with path.open("x") as output:
                    json.dump({**asdict(chosen), "generation": generation, "audio": asdict(audio_config)}, output, indent=2)
                print(path, metrics, flush=True)
            return
        settings = selected[0][0]
    metadata_path = args.output.with_suffix(".json")
    if args.output.exists() or metadata_path.exists():
        parser.error(f"Output or metadata already exists for {args.output}.")
    world, frames = simulation(settings, args.fps, limit, tail, args.cache)
    fps = args.fps
    first = round(args.start*fps)
    end = len(frames) if args.duration is None else min(len(frames), first+round(args.duration*fps))
    if not 0 <= first < end:
        parser.error("the requested preview range is empty")
    if args.duration is None and frames[-1][1]:
        raise SystemExit(f"Full render requires a physical finale. {frames[-1][1]} arcs still alive.")
    if args.slow_motion != 1 and args.duration is None:
        parser.error("Slow motion is for bounded excerpts.")
    events = world.events[:frames[-1][2]]
    metrics = assess(world, frames, fps) if frames[-1][1] == 0 else None
    escape = metrics["final_escape"] if metrics else None
    if args.duration is None and escape is not None and len(frames)/fps-escape < tail-2/fps:
        parser.error("Duration leaves too little music after the final escape.")
    if args.trace:
        trace = dict(settings=asdict(settings), fps=fps, frames=frames,
                     events=[asdict(event) for event in events], max_speed=world.max_speed,
                     max_step_displacement=world.max_step_displacement,
                     max_solver_iterations=world.collision_iterations)
        args.trace.write_text(json.dumps(trace, separators=(",",":")))
    print(f"{len(events)} events, {frames[-1][1]} remaining, rendering {first}:{end}", flush=True)
    with tempfile.TemporaryDirectory(prefix=".ring-v14-", dir=args.output.parent) as scratch:
        scratch = Path(scratch)
        native = scratch/"shade.dylib"
        subprocess.run(["cc", "-O3", "-ffast-math", "-dynamiclib", str(ROOT/"shade.c"),
                        "-o", str(native)], check=True)
        soundtrack = scratch/"audio.wav"
        audio_metadata = {}
        if args.music:
            source = decode_music(args.music, round(len(frames)/fps*SR), offset)
            audio_metadata = write_music(soundtrack, source, escape, audio_config)
            with args.music.open("rb") as music_file:
                audio_metadata["source_sha256"] = hashlib.file_digest(music_file, "sha256").hexdigest()
        else:
            mix(events, len(frames)/fps, soundtrack, settings.seed, metrics is not None, settings.audio_gain)
        painter = Painter(settings, world, args.height, native, camera_scale=camera_scale)
        painter.prepare_finale()
        # Prime visual event state and trails before an excerpt, at the same render cadence.
        for i in range(max(0, first-round(.6*fps)), first):
            painter.render(i/fps, frames[i], [])
        slowdown = args.slow_motion
        filters = (["-vf", f"setpts={slowdown}*PTS", "-r", str(fps),
                    "-af", ",".join(["atempo=0.5"]*(slowdown.bit_length()-1))]
                   if slowdown != 1 else [])
        staged_video = scratch/"video.mp4"
        command = ["ffmpeg", "-v", "error", "-n", "-f", "rawvideo", "-pixel_format", "rgb24",
                   "-video_size", f"{painter.width}x{painter.height}", "-framerate", str(fps),
                   "-i", "-", "-ss", str(first/fps), "-i", str(soundtrack),
                   "-map", "0:v", "-map", "1:a", *filters, "-c:v", "libx264", "-preset", "veryfast",
                   "-crf", "17", "-threads", "2", "-pix_fmt", "yuv420p", "-c:a", "aac",
                   "-b:a", "192k", "-t", str((end-first)/fps*slowdown), "-movflags", "+faststart",
                   str(staged_video)]
        with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
            try:
                for i in range(first, end):
                    trail = [f[3] for f in frames[max(0,i-round(fps*.12)):i:max(1,fps//30)]]
                    encoder.stdin.write(painter.render(i/fps, frames[i], trail).tobytes())
            finally:
                encoder.stdin.close()
            if encoder.wait():
                raise RuntimeError("FFmpeg encode failed")

        staged_metadata = scratch/"metadata.json"
        with staged_metadata.open("x") as output:
            json.dump({
                "engine": "ring-v14", "settings": asdict(settings), "fps": fps,
                "dimensions": [painter.width, painter.height], "first_frame": first,
                "end_frame_exclusive": end, "simulation_frame_count": len(frames), "playback_slowdown": slowdown,
                "generation": {"duration": limit, "music_offset": offset, "post_escape": tail},
                "camera": {"scale": camera_scale, "center_fraction": [.5, .518]},
                "simulation": metrics, "events": [asdict(event) for event in events],
                "music": str(args.music.resolve()) if args.music else None,
                "audio": audio_metadata, "music_settings": asdict(audio_config),
                "visible_escape_frame": None if escape is None else next(
                    i for i, state in enumerate(frames) if not state[1]),
            }, output, indent=2)
        # Publish only complete files and fail on existing destinations.
        os.link(staged_metadata, metadata_path)
        try:
            os.link(staged_video, args.output)
        except OSError:
            metadata_path.unlink()
            raise


if __name__ == "__main__":
    main()
