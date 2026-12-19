"""Produce one declarative scene book from approved spoken lines."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time

from cloud_intelligence import Cloud, GEMINI
import compact_scene

ROOT = Path(__file__).resolve().parents[1]
VERSION = "scenegraph-1"
GUIDE = (
    "Direct a polished vertical animated short from the exact approved narration. Do not rewrite it. "
    "Use consistent colors, lighting gradients, layered compositions, readable silhouettes and purposeful cuts. "
    "Choreograph the named focal subjects, not cameras or decorative particles. Show the cause and response "
    "as distinct timed actions. Reserve y>720 for existing captions. The coordinate space is 540x960. "
    "Use vectors, short paths, filled shapes and grouped articulated parts. Reuse definitions in objects when "
    "appropriate. Each shot has index, name, background, subjects (the moving object IDs), and nodes. "
    "Nodes: id, kind g(group)/r(rectangle)/e(ellipse)/p(polygon)/l(line), geom [width,height] for r, "
    "[radiusX,radiusY] for e or flat coordinate pairs for p/l. At is [x,y,angle,sx,sy] with last values optional. "
    "Parent must precede child. Use nesting for pivots and anchors. Color and edge take hex or a gradient "
    "{kind:linear/radial,from:[x,y],to:[x,y],radius:radial radius,stops:[{offset,color},...]}. "
    "Keys are tracks named x,y,a,sx,sy,o whose values are arrays [time,value] or [time,value,easingCode]. "
    "Key times are 0 to 1 with both endpoints. Easing codes 0=linear,1=smooth,2=hold. "
    "A cue may contain an exact short phrase spoken in this shot; it shifts the choreography to that word. "
    "Links join anchors by ID with an optional local point. To keep a connector length fixed while its end slides, "
    "use a constraint with target root id, driver anchor, rail axis x/y, fixed rail coordinate, rod length and side -1/1. "
    "For a matched cut, list reused subject IDs in carry "
    "and match their ending and starting geometry and transform. Use 4–10 nodes per shot where possible. "
    "Never write code, file paths, or external asset URLs."
)


def active():
    mode = os.getenv("FACTORY_ANIMATOR", "legacy")
    if mode not in {"legacy", "scenegraph"}:
        raise ValueError("FACTORY_ANIMATOR must be legacy or scenegraph")
    return mode == "scenegraph"


def schema(count):
    text = {"type": "string"}
    number = {"type": "number"}

    def array(items, minimum, maximum):
        return {"type": "array", "items": items, "minItems": minimum, "maxItems": maximum}

    def obj(properties, required):
        return {"type": "object", "properties": properties, "required": required}

    vector = array(number, 2, 2)
    gradient = obj({"kind": {"type": "string", "enum": ["linear", "radial"]}, "from": vector, "to": vector,
                    "radius": number, "stops": array(obj({"offset": number, "color": text}, ["offset", "color"]), 2, 8)},
                   ["kind", "from", "to", "stops"])
    paint = {"anyOf": [text, gradient]}
    geometry = {"kind": {"type": "string", "enum": ["g", "r", "e", "p", "l"]},
                "geom": array(number, 2, 100), "color": paint, "edge": paint, "sw": number}
    track = array(array(number, 2, 3), 2, 8)
    node = obj({"id": text, "parent": text, "use": text, "at": array(number, 2, 5),
                **geometry, "keys": obj(dict.fromkeys(("x", "y", "a", "sx", "sy", "o"), track), [])}, ["id"])
    anchor = obj({"id": text, "point": vector}, ["id"])
    link = obj({"from": anchor, "to": anchor, "color": text, "width": number,
                "layer": {"type": "string", "enum": ["behind", "front"]}}, ["from", "to", "color", "width", "layer"])
    rod = obj({"id": text, "driver": anchor, "axis": {"type": "string", "enum": ["x", "y"]},
               "rail": number, "length": number, "side": {"type": "integer", "enum": [-1, 1]}},
              ["id", "driver", "axis", "rail", "length", "side"])
    scene = obj({"index": {"type": "integer"}, "name": text, "background": paint,
                 "subjects": array(text, 1, 8), "nodes": array(node, 1, 20),
                 "cue": text, "carry": array(text, 1, 8), "links": array(link, 0, 15),
                 "constraints": array(rod, 0, 6)},
                ["index", "name", "background", "subjects", "nodes"])
    return obj({"scenes": array(scene, count, count),
                "objects": array(obj({"id": text, **geometry}, ["id", "kind"]), 0, 20)}, ["scenes"])


def compile_book(raw, count):
    if (not isinstance(raw, dict) or not isinstance(raw.get("scenes"), list)
            or len(raw["scenes"]) != count):
        raise ValueError(f"Expected exactly {count} complete scenes")
    if any(not isinstance(scene, dict) or type(scene.get("index")) is not int for scene in raw["scenes"]):
        raise ValueError("Scene indexes must be integers")
    ordered = sorted(raw["scenes"], key=lambda scene: scene["index"])
    if [scene["index"] for scene in ordered] != list(range(1, count+1)):
        raise ValueError("Missing or duplicate scene indexes")
    payload = {"scenes": [{**scene, "version": 2, "duration": 5, "objects": raw.get("objects", [])}
                          for scene in ordered]}
    result = subprocess.run(["node", str(ROOT / "animation/scene_compile.js")], input=json.dumps(payload),
                            text=True, capture_output=True, timeout=25)
    if result.returncode:
        raise ValueError(result.stderr.strip()[:500])
    return json.loads(result.stdout)


STAGE = "compact scenegraph visual direction"
GUIDE = compact_scene.GUIDE + " Preserve the supplied narration; output visual commands only."
MAXIMUM = 3700


def visual_model():
    from cloud_policy import select_model
    return select_model("visual", "FACTORY_VISUAL_MODEL", GEMINI)


def request_inputs(title, scenes):
    shots = [{"narration": scene["narration"], "visual_intent": scene.get("image", "")} for scene in scenes]
    fingerprint = hashlib.sha256(json.dumps(["structured-v3", visual_model(), title, shots], sort_keys=True).encode()).hexdigest()[:16]
    return fingerprint, {"title": title, "shots": shots}, compact_scene.schema(len(shots)), MAXIMUM


def design(title, scenes, work, write):
    work.mkdir(parents=True, exist_ok=True)
    fingerprint, data, grammar, maximum = request_inputs(title, scenes)
    saved = work / f"scene-book-{fingerprint}.json"
    if saved.is_file():
        return compile_book(compact_scene.expand(json.loads(saved.read_text())), len(scenes))
    once = work / "acceptance-live-attempt" if os.getenv("FACTORY_SCENEGRAPH_ONCE") == "1" else None
    old_shots = data["shots"]
    old_id = hashlib.sha256(json.dumps([VERSION, title, old_shots], sort_keys=True).encode()).hexdigest()[:16]
    legacy = work / f"scene-book-{old_id}.json"
    if legacy.is_file():
        return compile_book(json.loads(legacy.read_text()), len(scenes))
    response = Cloud(write).generate(
        visual_model(), STAGE, GUIDE, data, grammar, maximum, lambda value: compile_book(compact_scene.expand(value), len(scenes)),
        attempts=1, native_schema=True, capture=work / f"provider-{fingerprint}-{time.time_ns()}.json", once=once,
    )
    compiled = compile_book(compact_scene.expand(response), len(scenes))
    write(saved, response)
    return compiled
