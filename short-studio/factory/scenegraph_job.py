"""Direct a completed script or generate one combined draft and scene book."""
import json
import hashlib
import re
import os
from pathlib import Path
import sys
import time

from cloud_intelligence import Cloud, answer
import compact_scene
from intelligence import ENTERTAINMENT_VERSION, validate_technical_plan, write
from scene_director import compile_book, design, visual_model, MAXIMUM

COMBINED_STAGE = "compact scenegraph combined production"
COMBINED_GUIDE = ("Write a compelling and accurate educational Short with a strong opening and payoff. "
                  "Write seven distinct 16–24 word spoken lines, one per scene. Keep claims appropriately "
                  "qualified. Return a human-readable full title. " + compact_scene.GUIDE)


def combined_inputs(settings):
    return {"topic": settings["topic"], "duration": settings["duration"],
            "direction": settings.get("instructions", "")}, compact_scene.schema(combined=True)


def combined_maximum(model):
    # Leave room for seven typed scene records and Hydrogen's low thinking.
    return 5600 if model == "gemini-4-hydrogen" else MAXIMUM


def combined_result(raw, settings, *, repairs=None):
    if not isinstance(raw, dict) or not isinstance(raw.get("scenes"), list) or any(
            not isinstance(row, dict) or not isinstance(row.get("line"), str) for row in raw["scenes"]):
        raise ValueError("Incomplete combined title, narration or scene records")
    for row in raw["scenes"]:
        if re.search(r"\b(?:unbreakable|indestructible|infallible)\b", row["line"], re.I):
            raise ValueError(f"Scene {row.get('index')}: unsupported absolute claim needs editorial correction")
    scenes = compile_book(compact_scene.expand(raw, repairs=repairs), 7)
    plan = compact_scene.plan(raw, ENTERTAINMENT_VERSION)
    validate_technical_plan(plan, settings, seven_scenes=True)
    return plan, scenes


def check_pixels(job, scenes):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "animation"))
    from scene_raster import visual_check
    reports = [visual_check(scene) for scene in scenes]
    write(job / "scenegraph-pixel-preflight.json", reports)
    failed = [str(i) for i, result in enumerate(reports, 1) if not result["passed"]]
    if failed:
        raise ValueError("Rendered subject movement failed in scene(s): " + ", ".join(failed))


def diagnose_saved(job, path):
    raw = answer("gemini", json.loads(path.read_text()))
    repairs = []
    expanded = compact_scene.expand(raw, historical=True, repairs=repairs)
    continuity = []
    try:
        scenes = compile_book(expanded, 7)
    except ValueError as error:
        if "Discontinuous geometry, position, or paint" not in str(error):
            raise
        continuity.append(str(error))
        # Analyze individual scenes without claiming the declared cut matches.
        scenes = []
        for row in expanded["scenes"]:
            scene = compile_book({"scenes": [{**row, "index": 1, "carry": []}]}, 1)[0]
            scenes.append(scene)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "animation"))
    from scene_raster import visual_check
    return {"raw_response": path.name, "raw_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "normalization": repairs, "exact_match_cut_failures": continuity,
            "scene_motion": [visual_check(scene) for scene in scenes],
            "published_or_approved": False}


def main(job, combined=False):
    settings = json.loads((job / "request.json").read_text())
    if combined:
        work = job / "scenegraph"
        work.mkdir(mode=0o700, exist_ok=True)
        data, schema = combined_inputs(settings)
        model = visual_model()
        response = Cloud(write).generate(model, COMBINED_STAGE, COMBINED_GUIDE, data, schema, combined_maximum(model),
                                        lambda raw: combined_result(raw, settings), attempts=1, native_schema=True,
                                        capture=work / f"combined-{time.time_ns()}.json")
        repairs = []
        plan, scenes = combined_result(response, settings, repairs=repairs)
        write(job / "scenegraph/compiled-candidate.json", {"plan": plan, "scenes": scenes,
                                                          "wire_format": "structured-v3", "normalization": repairs})
        check_pixels(job, scenes)
        write(job / "scenegraph-approved.json", scenes)
        write(job / "plan.json", plan)
        return
    plan = json.loads((job / "plan.json").read_text())
    validate_technical_plan(plan, settings, seven_scenes=True)
    scenes = design(settings["topic"], plan["scenes"], job / "scenegraph", write)
    write(job / "scenegraph-approved.json", scenes)


if __name__ == "__main__":
    main(Path(sys.argv[1]), "--combined" in sys.argv[2:])
