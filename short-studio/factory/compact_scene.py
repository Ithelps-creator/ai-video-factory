"""Shallow provider contract and deterministic expansion to the strict V2 compiler."""
import json

GUIDE = """Choreograph seven portrait scenes on a 540x960 canvas. Keep focal action above y=720. Narrated subjects must visibly move or transform, with distinctive silhouettes, layered light/dark shapes and coherent cuts. Use 4–10 painted shapes or rig parts per scene. Each commands row is whitespace separated.
Use typed background, subjects and tracks fields. List the actual moving focal subject IDs in subjects.
Place all geometry in the typed nodes array, never in commands. A node has id, kind, x, y, paint and geometry. Optional parent must precede its child. Kind g group (empty geometry, paint '-'), r rectangle [width,height], e ellipse [radiusX,radiusY], p polygon or l line (flat coordinate pairs). Use paintMode stroke with width for outlines, moving links and thread-like subjects. A loop passing around a part must be an outline that leaves the part visible. All geometry is explicit. Use hex or @palette paint.
P name #color defines reusable solid paint. G name x1 y1 x2 y2 #color1 #color2 defines reusable linear gradient. Put definitions before use. Refer to name with @name.
Tracks have id, property and values, with optional times. Omit times for evenly spaced keys. Properties x y a sx sy o. First and last times are 0 and 1.
L fromId toId #color width links anchors. R sliderId driverId axis rail length side constrains a root slider by a fixed-length rod. Use cue only for a short exact phrase spoken in this scene. Use carry only for a true matched cut.
The focal motion in every scene, including the payoff, must change a clearly visible subject. Use large focal subjects and show contact with both subjects visible. Small markers alone fail. Only declare M for a truly identical boundary, otherwise omit it. Avoid absolute claims such as unbreakable or guaranteed. Return exactly seven complete indexed scenes. Keep narration natural and technically accurate. Avoid decorative-only or camera-only action, invented mechanisms and unverified precision."""


def schema(count=7, combined=False):
    text = {"type": "string"}
    scene = {"index": {"type": "integer"}, "commands": {"type": "array", "items": text},
             "background": text, "subjects": {"type":"array","items":text},
             "cue": text, "carry": {"type":"array","items":text}}
    number = {"type": "number"}
    node = {"id": text, "kind": {"type": "string", "enum": ["g","r","e","p","l"]},
            "parent": text, "x": number, "y": number, "paint": text, "width": number,
            "geometry": {"type": "array", "items": number},
            "paintMode": {"type":"string","enum":["fill","stroke"]}}
    track = {"id":text, "property":{"type":"string","enum":["x","y","a","sx","sy","o"]},
             "values":{"type":"array","items":number}, "times":{"type":"array","items":number}}
    scene["tracks"] = {"type":"array","items":{"type":"object","properties":track,
                            "required":["id","property","values"]}}
    scene["nodes"] = {"type":"array", "items":{"type":"object","properties":node,
                      "required":["id","kind","x","y","paint","geometry"]}}
    if combined:
        scene["line"] = text
    fields = {"scenes": {"type": "array", "items": {"type": "object", "properties": scene,
               "required": [key for key in scene if key not in {"cue","carry"}]}, "minItems": count, "maxItems": count}}
    if combined:
        fields["title"] = text
    return {"type": "object", "properties": fields, "required": list(fields)}


def expand(raw, *, historical=False, repairs=None):
    scenes = []
    palette = {}
    records = raw["scenes"]
    indices = [row.get("index") for row in records]
    zero_based = (all(type(i) is int for i in indices) and sorted(indices) == list(range(len(records))))
    if zero_based and repairs is not None:
        repairs.append("Converted zero-based scene numbering to one-based numbering")
    for row in records:
        index = row["index"] + 1 if zero_based else row["index"]
        commands = row["commands"]
        if not isinstance(commands, list) or len(commands) > 55:
            raise ValueError(f"Scene {index}: missing or oversized commands")
        output = {"index": index, "name": f"Scene {index}", "nodes": [], "links": [], "constraints": []}
        nodes = {}
        typed = row.get("nodes")
        if not historical and (not isinstance(typed, list) or not 1 <= len(typed) <= 20):
            raise ValueError(f"Scene {index}: expected typed nodes")

        def paint(token):
            return palette[token[1:]] if token.startswith("@") else token

        def add_node(name, kind, parent, x, y, color, geometry, width=None, mode=None):
            if name in nodes:
                raise ValueError("duplicate node")
            if mode not in (None, "fill", "stroke"):
                raise ValueError(f"object {name!r}: paintMode must be fill or stroke")
            if not isinstance(geometry, list):
                raise ValueError("geometry must be an array")
            item = {"id": name, "kind": kind, "at": [float(x), float(y)]}
            if parent not in (None, "-"):
                item["parent"] = parent
            if kind != "g":
                item["geom"] = list(map(float, geometry))
                item["edge" if kind == "l" or mode == "stroke" else "color"] = paint(color)
            if width is not None:
                item["sw"] = float(width)
            output["nodes"].append(item)
            nodes[name] = item

        def install_typed():
            if typed is None or nodes:
                return
            for n in typed:
                if not isinstance(n, dict):
                    raise ValueError("expected a typed node object")
                dims = n.get("geometry")
                numbers = [n.get("x"), n.get("y")] + (dims if isinstance(dims, list) else [None])
                if "width" in n:
                    numbers.append(n["width"])
                if any(type(value) not in (int, float) for value in numbers):
                    raise ValueError("typed coordinates, geometry and width must be numbers")
                add_node(n["id"], n["kind"], n.get("parent"), n["x"], n["y"], n["paint"],
                         n["geometry"], n.get("width"), n.get("paintMode"))

        for command in commands:
            if not isinstance(command, str) or len(command) > 650:
                raise ValueError(f"Scene {index}: invalid command")
            parts = command.split()
            if not parts:
                raise ValueError(f"Scene {index}: empty command")
            op, *fields = parts
            try:
                if op not in ("B", "G", "P"):
                    install_typed()
                if op == "B" and historical:
                    background, *names = fields
                    if not names:
                        raise ValueError("expected focal IDs")
                    focal = ",".join(names)
                    if len(names) > 1 and repairs is not None:
                        repairs.append(f"Scene {index}: normalized whitespace-separated focal IDs")
                    if "background" in output:
                        raise ValueError("duplicate background")
                    output.update(background=paint(background), subjects=focal.split(","))
                elif op == "N" and historical and typed is None:
                    if len(fields) >= 7 and fields[1] == "l" and fields[3].startswith(("@","#")):
                        name, kind, parent, color, width, *geometry = fields
                        add_node(name, kind, parent, 0, 0, color, geometry, width)
                    else:
                        name, kind, parent, x, y, color, *geometry = fields
                        add_node(name, kind, parent, x, y, color, geometry)
                elif op == "P":
                    name, color = fields
                    palette[name] = color
                elif op == "G":
                    name, x1, y1, x2, y2, a, b = fields
                    palette[name] = {"kind": "linear", "from": [float(x1), float(y1)], "to": [float(x2), float(y2)],
                                     "stops": [{"offset": 0, "color": a}, {"offset": 1, "color": b}]}
                elif op in ("K", "H") and historical:
                    name, prop, *values = fields
                    if not 2 <= len(values) <= 8:
                        raise ValueError("invalid key count")
                    frames = ([[i/(len(values)-1), float(value), 1] for i, value in enumerate(values)] if op == "K"
                              else [[*map(float, value.split(":")), 1] for value in values])
                    tracks = nodes[name].setdefault("keys", {})
                    if prop in tracks:
                        raise ValueError("duplicate track")
                    tracks[prop] = frames
                elif op == "L":
                    a, b, color, width = fields
                    output["links"].append({"from": {"id": a}, "to": {"id": b}, "color": paint(color),
                                            "width": float(width), "layer": "front"})
                elif op == "R":
                    name, driver, axis, rail, length, side = fields
                    output["constraints"].append({"id": name, "driver": {"id": driver}, "axis": axis,
                        "rail": float(rail), "length": float(length), "side": int(side)})
                elif op == "C" and historical:
                    output["cue"] = " ".join(fields)
                elif op == "M" and historical:
                    output["carry"] = " ".join(fields).replace(",", " ").split()
                else:
                    raise ValueError("unknown command")
            except (KeyError, ValueError, TypeError) as error:
                raise ValueError(f"Scene {index}: invalid {op} command: {error}") from error
        install_typed()
        if not historical:
            focal = row.get("subjects")
            if not isinstance(focal, list) or not focal or any(not isinstance(item, str) for item in focal):
                raise ValueError(f"Scene {index}: subjects must contain object IDs")
            try:
                output.update(background=paint(row["background"]), subjects=focal)
            except (KeyError, AttributeError, TypeError) as error:
                raise ValueError(f"Scene {index}: invalid background paint") from error
            for name in ("cue", "carry"):
                if name in row:
                    output[name] = row[name]
            tracks = row.get("tracks")
            if not isinstance(tracks, list):
                raise ValueError(f"Scene {index}: expected typed tracks")
            for track in tracks:
                if not isinstance(track, dict):
                    raise ValueError(f"Scene {index}: track must be an object")
                name, prop = track.get("id"), track.get("property")
                values = track.get("values")
                times = track.get("times")
                if (name not in nodes or prop not in {"x","y","a","sx","sy","o"}
                        or not isinstance(values, list) or not 2 <= len(values) <= 8
                        or any(type(v) not in (int,float) for v in values)):
                    raise ValueError(f"Scene {index}: object {name!r} has invalid {prop!r} track")
                if times is None:
                    times = [i/(len(values)-1) for i in range(len(values))]
                if not isinstance(times, list) or len(times) != len(values) or any(
                        type(t) not in (int,float) for t in times):
                    raise ValueError(f"Scene {index}: object {name!r} track {prop!r} has invalid timing")
                node_tracks = nodes[name].setdefault("keys", {})
                if prop in node_tracks:
                    raise ValueError(f"Scene {index}: object {name!r} duplicates track {prop!r}")
                node_tracks[prop] = [[t,v,1] for t,v in zip(times,values)]
        scenes.append(output)
    # JSON also rejects non-finite float spellings before invoking the Node compiler.
    json.dumps(scenes, allow_nan=False)
    return {"scenes": scenes}


def plan(raw, version):
    return {"title": raw["title"], "story_version": version,
            "editorial_review": {"status": "single_pass"},
            "scenes": [{"narration": row["line"], "image": f"Scene {row['index']}: {row['line']}",
                        "motion": "flow", "label": f"Scene {row['index']}"}
                       for row in sorted(raw["scenes"], key=lambda row: row["index"])]}
