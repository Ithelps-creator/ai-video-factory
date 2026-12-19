"""Dedicated local storage with atomic writes and opaque identifiers."""
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
import time
import uuid

from .audio import PROFILES, profile
from .reverb import validate as validate_reverb
from .music_sync import markers
from .engines import BASE, CAMERAS, REGISTRY, ROOT, STYLE, number

DATA = Path(os.environ.get("PHYSICS_STUDIO_DATA", ROOT/"factory/physics-data")).resolve()


def read(path):
    return json.loads(path.read_bytes())


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp.write(json.dumps(data, allow_nan=False).encode())
    Path(temp.name).replace(path)


def uid():
    return uuid.uuid4().hex


def folder(kind, ident):
    if not re.fullmatch(r"[a-f0-9]{32}", ident):
        raise ValueError("Unknown local item.")
    return DATA/kind/ident


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def defaults():
    return dict(schema=1, name="Untitled physics project", engine="balls-rings",
                physics={}, style={k: BASE[k] for k in STYLE}, camera=CAMERAS["reference-matched"],
                asset=None, start=0, end=None, climax=None, sync="natural", tail=4,
                profile="Approved Smooth Hall", audio={}, reverb=None, markers=[], sections=[], sync_receipt=None, marker_offset=None, effects=0, height=1920, fps=60,
                filename="", collection="history", seed_locked=True)


def prepare(raw):
    p = {**defaults(), **raw}
    if p["schema"] != 1 or p["engine"] not in REGISTRY:
        raise ValueError("Unsupported project version or simulation.")
    engine = REGISTRY[p["engine"]]
    settings = engine.settings(p["physics"], p["style"])
    p["camera"] = number(p["camera"], .7, 1.45)
    p["tail"] = number(p["tail"], .75, 12)
    p["start"] = number(p["start"], 0, 7200)
    p["effects"] = number(p["effects"], 0, .6)
    p["name"] = str(p["name"]).strip()[:80] or "Untitled physics project"
    if p["height"] not in (480, 960, 1920) or p["fps"] not in (30, 60):
        raise ValueError("Unsupported export dimensions or frame rate.")
    if p["sync"] not in {"natural", "align", "search", "markers"} or p["profile"] not in PROFILES:
        raise ValueError("Unknown timing or acoustic preset.")
    if p["climax"] is not None:
        p["climax"] = number(p["climax"], 0, 7200)
    if p["end"] is not None:
        p["end"] = number(p["end"], p["start"]+.01, 7200)
    if p["asset"]:
        folder("assets", p["asset"])
    if p["collection"] not in {"history", "project"}:
        raise ValueError("Unsupported export collection.")
    if p.get("id"):
        folder("projects", p["id"])
    if p["filename"] and not re.fullmatch(r"[\w -]{1,70}", p["filename"]):
        raise ValueError("Use a short filename without an extension or directory.")
    p["reverb"] = validate_reverb(p["reverb"])
    from .sections import validate_sections
    p["sections"] = validate_sections(p["sections"])
    if p["sections"] and (p["end"] is None or abs(p["sections"][-1]["end"]-(p["end"]-p["start"])) > .002):
        raise ValueError("The acoustic arrangement must cover the selected music segment.")
    p["markers"] = markers(p["markers"])
    if "allow_offset_search" in p and type(p["allow_offset_search"]) is not bool:
        raise ValueError("Invalid music offset permission.")
    if p["marker_offset"] is not None:
        p["marker_offset"] = number(p["marker_offset"],p["start"],7200)
    audio = profile(p["profile"], p["audio"])
    p["engine_version"] = engine.version
    return p, engine, settings, audio


def save_project(raw, ident=None):
    p, *_ = prepare(raw)
    ident = ident or uid()
    file = folder("projects", ident)/"project.json"
    old = read(file) if file.exists() else {}
    if old.get("locked"):
        raise ValueError("Duplicate the baseline to edit it.")
    p.pop("locked", None)
    p.update(id=ident, created=old.get("created", time.time()), modified=time.time())
    write(file, p)
    return p


def physical(config):
    return {k: v for k, v in asdict(config).items() if k not in STYLE}
