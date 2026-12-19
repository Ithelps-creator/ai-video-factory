"""Rasterize validated scene graphs into H.264 plates using installed Cairo."""
import argparse
from ctypes import CDLL, Structure, byref, c_char_p, c_double, c_int, c_void_p, string_at
from ctypes.util import find_library
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parent


def node(payload):
    result = subprocess.run(["node", str(ROOT / "scene_compile.js")], input=json.dumps(payload),
                            capture_output=True, text=True, timeout=25)
    if result.returncode:
        raise ValueError(f"Scene compilation failed: {result.stderr.strip()[:500]}")
    return json.loads(result.stdout)


class Matrix(Structure):
    _fields_ = [(key, c_double) for key in ("xx", "yx", "xy", "yy", "x0", "y0")]


def api():
    path = find_library("cairo") or "libcairo.2.dylib"
    lib = CDLL(path)
    p, d, i = c_void_p, c_double, c_int
    declarations = {
        "image_surface_create": (p, i, i, i), "image_surface_get_data": (p, p),
        "image_surface_get_stride": (i, p), "surface_status": (i, p), "surface_flush": (None, p),
        "surface_destroy": (None, p), "create": (p, p), "destroy": (None, p),
        "set_source_rgba": (None, p, d, d, d, d), "set_source": (None, p, p),
        "pattern_create_linear": (p, d, d, d, d), "pattern_create_radial": (p, d, d, d, d, d, d),
        "pattern_add_color_stop_rgba": (None, p, d, d, d, d, d), "pattern_destroy": (None, p),
        "set_antialias": (None, p, i), "set_line_join": (None, p, i), "set_line_cap": (None, p, i),
        "set_line_width": (None, p, d), "paint": (None, p), "scale": (None, p, d, d),
        "save": (None, p), "restore": (None, p), "new_path": (None, p),
        "translate": (None, p, d, d), "arc": (None, p, d, d, d, d, d),
        "rectangle": (None, p, d, d, d, d), "move_to": (None, p, d, d),
        "line_to": (None, p, d, d), "close_path": (None, p), "fill": (None, p),
        "fill_preserve": (None, p), "stroke": (None, p), "transform": (None, p, c_void_p),
        "select_font_face": (None, p, c_char_p, i, i), "set_font_size": (None, p, d),
        "text_path": (None, p, c_char_p),
    }
    for name, (result, *arguments) in declarations.items():
        function = getattr(lib, "cairo_" + name)
        function.restype, function.argtypes = result, arguments
        setattr(lib, name, function)
    return lib


def rgba(color, opacity=1.0):
    digits = color.removeprefix("#")
    rgb = [int(digits[i:i+2], 16) / 255 for i in (0, 2, 4)]
    return (*rgb, opacity * (int(digits[6:8], 16) / 255 if len(digits) == 8 else 1))


def source(c, ctx, paint, opacity=1.0):
    if isinstance(paint, str):
        c.set_source_rgba(ctx, *rgba(paint, opacity))
        return
    if paint["kind"] == "radial":
        pattern = c.pattern_create_radial(*paint["from"], 0, *paint["to"], paint["radius"])
    else:
        pattern = c.pattern_create_linear(*paint["from"], *paint["to"])
    for at, color in paint["stops"]:
        c.pattern_add_color_stop_rgba(pattern, at, *rgba(color, opacity))
    c.set_source(ctx, pattern)
    c.pattern_destroy(pattern)


class Raster:
    def __init__(self, width, height):
        self.c = api()
        self.width, self.height = width, height
        self.surface = self.c.image_surface_create(0, width, height)
        if self.c.surface_status(self.surface):
            self.c.surface_destroy(self.surface)
            raise RuntimeError("Cairo could not allocate the animation surface")
        self.context = self.c.create(self.surface)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.c.destroy(self.context)
        self.c.surface_destroy(self.surface)

    def shape(self, n):
        c, ctx = self.c, self.context
        if n["kind"] == "ellipse":
            c.save(ctx)
            c.scale(ctx, n["rx"], n["ry"])
            c.arc(ctx, 0, 0, 1, 0, math.tau)
            c.restore(ctx)
        elif n["kind"] == "rect":
            x, y = n["w"]/2, n["h"]/2
            radius = n.get("r", 0)
            if radius:
                for cx, cy, start in ((x-radius, -y+radius, -.5), (x-radius, y-radius, 0),
                                      (-x+radius, y-radius, .5), (-x+radius, -y+radius, 1)):
                    c.arc(ctx, cx, cy, radius, start*math.pi, (start+.5)*math.pi)
                c.close_path(ctx)
            else:
                c.rectangle(ctx, -x, -y, 2*x, 2*y)
        elif n["kind"] == "text":
            c.select_font_face(ctx, b"Sans", 0, 1)
            c.set_font_size(ctx, n["size"])
            c.move_to(ctx, -len(n["text"])*n["size"]*.29, n["size"]*.35)
            c.text_path(ctx, n["text"].encode())
        else:
            c.move_to(ctx, *n["points"][0])
            for point in n["points"][1:]:
                c.line_to(ctx, *point)
            if n["kind"] == "polygon" or n.get("closed"):
                c.close_path(ctx)

    def draw(self, scene, state, mask=False):
        c, ctx = self.c, self.context
        colors = {owner: f"#{32+i*16:02x}0000" for i, owner in enumerate(scene["active"])}
        c.save(ctx)
        c.scale(ctx, self.width/540, self.height/960)
        c.set_antialias(ctx, 1 if mask else 0)
        source(c, ctx, "#000000")
        c.paint(ctx)
        if not mask:
            source(c, ctx, scene["background"])
            c.paint(ctx)
        c.set_line_join(ctx, 1)
        c.set_line_cap(ctx, 1)

        def links(layer):
            def anchor(anchor):
                a,b,d,e,x,y = state[anchor["id"]]["m"]
                u,v = anchor["point"]
                return (a*u+d*v+x, b*u+e*v+y)

            for link in scene["links"]:
                if link["layer"] != layer:
                    continue
                source(c, ctx, "#000000" if mask else link["color"])
                c.set_line_width(ctx, link["width"])
                c.new_path(ctx)
                c.move_to(ctx, *anchor(link["from"]))
                c.line_to(ctx, *anchor(link["to"]))
                c.stroke(ctx)

        links("behind")
        for obj in scene["nodes"]:
            if obj["kind"] == "group" or (not obj.get("fill") and not obj.get("stroke")):
                continue
            matrix = state[obj["id"]]
            opacity = matrix["opacity"]
            if opacity <= (.15 if mask else 0):
                continue
            color = colors.get(scene["owners"][obj["id"]], "#000000") if obj["kind"] != "text" else "#000000"
            c.save(ctx)
            c.transform(ctx, byref(Matrix(*matrix["m"])))
            c.new_path(ctx)
            self.shape(obj)
            if obj.get("fill"):
                source(c, ctx, color if mask else obj["fill"], 1 if mask else opacity)
                (c.fill_preserve if obj.get("stroke") else c.fill)(ctx)
            if obj.get("stroke"):
                source(c, ctx, color if mask else obj["stroke"], 1 if mask else opacity)
                c.set_line_width(ctx, obj.get("width", 1))
                c.stroke(ctx)
            c.restore(ctx)
        links("front")
        c.restore(ctx)
        c.surface_flush(self.surface)
        stride = c.image_surface_get_stride(self.surface)
        pixels = string_at(c.image_surface_get_data(self.surface), stride * self.height)
        if stride != self.width*4:
            raise RuntimeError("Unexpected Cairo image stride")
        return pixels


def visual_check(scene):
    width, height = 270, 480
    frames = node({"scene": scene, "clocks": [i/12 for i in range(13)]})
    with Raster(width, height) as raster:
        def pixels(frame, mask):
            return np.frombuffer(raster.draw(scene, frame, mask), dtype=np.uint8).reshape(height, width, 4)
        masks = [pixels(frame, True)[:, :, 2] for frame in frames]
        final = [pixels(frame, False)[:, :, :3].astype(np.int16) for frame in frames]
    measurements = []
    comparison_floor = round(width*height*.001)
    for i, owner in enumerate(scene["active"]):
        identity = 32+i*16
        visible = [mask == identity for mask in masks]
        areas = [int(mask.sum()) for mask in visible]
        eligible = [i for i, area in enumerate(areas) if area >= comparison_floor]
        best = 0.
        for a,b in itertools.combinations(eligible, 2):
            region = visible[a] | visible[b]
            delta = np.max(np.abs(final[a] - final[b]), axis=2) >= 22
            difference = int((delta & region).sum())
            if difference >= comparison_floor:
                best = max(best, difference / int(region.sum()))
        edge_samples = sum(bool(mask[0].any() or mask[-1].any() or mask[:,0].any() or mask[:,-1].any())
                           for mask in visible)
        measurements.append({"subject": owner, "max_visible_pixels": max(areas),
                             "visible_samples": len(eligible), "edge_touching_samples": edge_samples,
                             "peak_changed_fraction": round(best, 4)})
    passed = any(m["visible_samples"] >= 3 and m["peak_changed_fraction"] >= .1 for m in measurements)
    return {"passed": passed, "samples": len(frames), "probe_resolution": [width, height], "subjects": measurements}


def cue_start(scene, shot):
    cue = scene["cue"].casefold().split()
    words = shot.get("words", [])
    for i in range(len(words)-len(cue)+1):
        sliced = words[i:i+len(cue)]
        if cue and [w.get("word", w.get("text", "")).casefold().strip(".,!?;:") for w in sliced] == cue:
            return max(0., min(.65, (sliced[0]["startMs"] - shot["startMs"]) /
                                 max(1, shot["endMs"] - shot["startMs"])))
    return 0.


def render(scene, output, *, fps=30, width=540, duration=None, tail=0, phase=0):
    width = max(18, round(width/18)*18)
    height = width*16//9
    duration = duration or scene["duration"]
    count = max(2, round(duration*fps))
    frames = node({"scene": scene, "clocks": [
        max(0., min(1., (i/(count-1) - phase) / (1-phase))) for i in range(count)
    ]})
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".scene-plate-") as temp:
        target = Path(temp) / "render.mp4"
        command = ["ffmpeg", "-v", "error", "-threads", "2", "-f", "rawvideo", "-pix_fmt", "bgra",
                   "-s", f"{width}x{height}", "-r", str(fps), "-i", "-", "-an", "-c:v", "libx264",
                   "-threads", "2", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", str(target)]
        with Raster(width, height) as raster, subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
            for frame in frames:
                last = raster.draw(scene, frame)
                encoder.stdin.write(last)
            for _ in range(round(tail*fps)):
                encoder.stdin.write(last)
            encoder.stdin.close()
            if encoder.wait():
                raise RuntimeError("Animation plate video encoding failed")
        os.replace(target, output)


def attach(timeline, destination, output_timeline, report_path):
    plate_width = 1080
    reports = {}
    for shot in timeline["shots"]:
        animation = shot["animation"]
        scene = animation.pop("sceneGraph")
        report = visual_check(scene)
        reports[shot["id"]] = report
        if not report["passed"]:
            report_path.write_text(json.dumps(reports, indent=2)+"\n")
            raise ValueError(f"{shot['id']}: focal subject is static, clipped, hidden, or too small in rendered samples")
        phase = cue_start(scene, shot)
        duration = (shot["endMs"]-shot["startMs"])/1000
        identity = hashlib.sha256(json.dumps([scene, duration, phase, timeline["fps"], plate_width, "cairo-plate-v2"],
                                             sort_keys=True).encode()).hexdigest()[:16]
        filename = f"graph-{identity}.mp4"
        target = destination / filename
        if not target.is_file():
            render(scene, target, fps=timeline["fps"], width=plate_width, duration=duration, tail=.5, phase=phase)
        animation["plate"] = filename
        report.update(plate=filename, cue_progress=round(phase, 4))
    report_path.write_text(json.dumps(reports, indent=2)+"\n")
    output_timeline.write_text(json.dumps(timeline, indent=2)+"\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--plates", type=Path)
    parser.add_argument("--width", type=int, default=540)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    data = json.loads(args.input.read_text())
    if args.plates is not None:
        if args.report is None:
            parser.error("--report is required with --plates")
        attach(data, args.plates, args.output, args.report)
        return
    scene = node({"scenes": [data]})[0]
    report = visual_check(scene)
    if args.report:
        args.report.write_text(json.dumps(report, indent=2)+"\n")
    if not report["passed"]:
        parser.exit(2, "Rendered subject-motion check failed\n")
    render(scene, args.output, width=args.width)


if __name__ == "__main__":
    main()
