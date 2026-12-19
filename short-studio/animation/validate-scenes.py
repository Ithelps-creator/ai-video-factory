"""Validate authored scene plans and, optionally, timed render inputs."""
import argparse
import json
import math
from pathlib import Path
import re

LAYER_FIELDS = {
    "map": ("paths",), "curve": ("points",), "chart": ("points",),
    "timeline": ("markers",), "label": ("position", "text"),
    "orbit": ("center", "radius", "period"), "particles": (),
    "object3d": ("vertices", "edges"),
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def point(value, size=2):
    return isinstance(value, list) and len(value) == size and all(
        isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in value
    )


def validate_layer(layer):
    kind = layer.get("type")
    require(kind in LAYER_FIELDS, f"Unknown layer type {kind}")
    require(all(key in layer for key in LAYER_FIELDS[kind]), f"Missing fields for {kind}")
    if kind in {"chart", "curve"}:
        require(len(layer["points"]) >= 2 and all(point(p) for p in layer["points"]), "Invalid curve")
    elif kind == "map":
        require(layer["paths"] and all(len(path) >= 2 and all(point(p) for p in path)
                for path in layer["paths"]), "Invalid map paths")
    elif kind == "timeline":
        require(all(0 <= m["at"] <= 1 and isinstance(m["label"], str) for m in layer["markers"]),
                "Invalid timeline marker")
    elif kind == "label":
        require(point(layer["position"]) and layer["text"], "Invalid label")
    elif kind == "orbit":
        require(point(layer["center"]) and point(layer["radius"]) and layer["period"] > 0, "Invalid orbit")
    elif kind == "object3d":
        n = len(layer["vertices"])
        require(n and all(point(p, 3) for p in layer["vertices"]), "Invalid vertices")
        require(all(len(e) == 2 and all(type(i) is int and 0 <= i < n for i in e)
                    for e in layer["edges"]), "Invalid edge")


def main():
    arg = argparse.ArgumentParser()
    arg.add_argument("episode", type=Path)
    arg.add_argument("motion", type=Path)
    arg.add_argument("--timeline", type=Path)
    args = arg.parse_args()
    episode = json.loads(args.episode.read_text())
    motion = json.loads(args.motion.read_text())["shots"]
    code = Path(__file__).resolve().parents[2]/"remotion-project/src/motion"
    aviation = (code/"aviation.ts").read_text()
    headings = aviation.split("const headings", 1)[1].split("const field", 1)[0]
    registry = set(re.findall(r'^\s*"(aviation-[\w-]+)"\s*:', aviation, re.M))
    registry.update("aviation-"+k for k in re.findall(r"^\s*(\w+)\s*:\s*\[", headings, re.M))
    ids = [s["id"] for s in episode["shots"]]
    require(re.fullmatch(r"[a-z0-9-]+", episode["slug"]), "Invalid slug")
    require(episode["duration"] > 0 and episode["fps"] > 0 and episode["width"] > 0
            and episode["height"] > 0, "Invalid format")
    require(len(ids) == len(set(ids)) and set(ids) == motion.keys(), "Shot ID mismatch")
    require(all(s["line"].strip() for s in episode["shots"]), "Empty narration")
    chapters = episode["chapters"]
    require(chapters == sorted(set(chapters)) and chapters[0] == 0 and chapters[-1] < len(ids),
            "Invalid chapter starts")
    for shot in episode["shots"]:
        config = motion[shot["id"]]
        if effect := config.get("effect"):
            require(effect in registry, f"Unregistered milestone effect {effect}")
        require(0 <= config.get("blendMs", 0) <= 600, "Transition exceeds configured limit")
        if config.get("background") == "procedural":
            require(config.get("effect") or config.get("layers"), "Empty procedural scene")
        for layer in config.get("layers", []):
            validate_layer(layer)
    if args.timeline:
        timed = json.loads(args.timeline.read_text())
        require([s["id"] for s in timed["shots"]] == ids, "Timed shot order differs")
        previous_shot = previous_word = 0
        for shot in timed["shots"]:
            require(previous_shot == shot["startMs"] < shot["endMs"], "Timing gap or overlap")
            for word in shot["words"]:
                require(previous_word <= word["startMs"] < word["endMs"] <= timed["duration"]*1000,
                        "Invalid word timing")
                previous_word = word["endMs"]
            previous_shot = shot["endMs"]
        require(abs(previous_shot-timed["duration"]*1000) <= 1, "Timeline duration mismatch")
        audio = Path(__file__).resolve().parents[2]/"remotion-project/public"/episode["slug"]/timed["audio"]
        require(audio.is_file(), "Missing timed mix")
    print(f"Validated {len(ids)} shot configurations for {episode['slug']}")


if __name__ == "__main__":
    main()
