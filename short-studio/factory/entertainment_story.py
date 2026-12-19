"""Two-stage editorial production, independent of documentary research."""
import json

from cloud_intelligence import Cloud, CloudError, GEMINI, GROQ
from editorial import direct_sequence, inspect_scenes
import motion_bridge

DIRECTION = (
    "Write a title and exactly seven distinct scenes. Each scene has narration, image, motion, and label. "
    "Open with a compelling hook and build to a payoff. Use conversational spoken narration, roughly 17–22 "
    "words per scene, with varied phrasing. Use the same subjects and actions in narration and visual direction. "
    "At least four distinct scenes must visibly animate a narrated subject or process. A camera move, fade, "
    "caption, or motion label does not count. Write short literal action clauses with punctuation soon after "
    "the action. The procedural director can recognize water, air, wind, currents, sediment and particles "
    "rising, sinking, falling, flowing, or moving along a stated direction. It also recognizes route travel, "
    "material transformations and other supported processes from concrete spoken actions. Use actions appropriate "
    "to the topic. Give every image a clear subject, setting and framing. Keep labels short. "
    "Use engaging rhetorical questions, metaphors and illustrative moments freely. Distinguish hypothetical "
    "consequences from established facts, and avoid misleading explanations and invented precision."
)


def schema(deps, *, legacy=False):
    return deps.object_schema({
        "title": deps.text_schema(75),
        "scenes": {"type": "array", "minItems": 7, "maxItems": 7, "items": deps.object_schema({
            "narration": {"type": "string"}, "image": deps.text_schema(380),
            "motion": {"enum": deps.MODES}, "label": deps.text_schema(48),
            **({} if legacy else {"animation": motion_bridge.spec_schema(deps)}),
        })},
    })


def normalize(raw, deps, *, require_animation=False):
    if not isinstance(raw, dict) or not isinstance(raw.get("title"), str):
        raise ValueError("Expected a production title")
    if not isinstance(raw.get("scenes"), list) or len(raw["scenes"]) != 7:
        raise ValueError("Expected exactly seven production scenes")
    scenes = []
    for row in raw["scenes"]:
        fields = ("narration", "image", "motion", "label")
        if not isinstance(row, dict) or not all(isinstance(row.get(key), str) for key in fields):
            raise ValueError("Expected narration, image, motion and label text for every scene")
        scene = {key: " ".join(row[key].split()) for key in fields}
        scene["motion"] = scene["motion"].casefold()
        scene["label"] = scene["label"][:48].rstrip()
        if scene["motion"] not in deps.MODES:
            raise ValueError("Unsupported animation mode")
        if "animation" in row or require_animation:
            try:
                scene["animation"] = motion_bridge.normalize_spec(row.get("animation"))
            except ValueError:
                # Bad animation metadata is repairable locally, not a reason to waste a script request.
                scene["animation"] = {"kind":"none", "subject":"none", "direction":"none", "action":"none"}
        scenes.append(scene)
    return {"title": " ".join(raw["title"].split()), "story_version": deps.ENTERTAINMENT_VERSION, "scenes": scenes}


def preflight(plan, settings, deps):
    deps.validate_technical_plan(plan, settings, seven_scenes=True)
    directions = direct_sequence(plan["scenes"], settings["topic"], inspect_scenes(plan["scenes"]))
    coverage = deps.motion_coverage({f"scene-{i:02d}": direction for i, direction in enumerate(directions, 1)})
    deps.require_subject_motion(coverage)
    return coverage


def optional_context(job):
    """Use only local excerpts already attached to this job. Never request research."""
    try:
        saved = json.loads((job / "research.json").read_text())
        if isinstance(saved, list):
            return [row["text"][:650] for row in saved if isinstance(row, dict)
                    and isinstance(row.get("text"), str)][:3]
    except (OSError, ValueError):
        pass
    return []


def finish_plan(plan, settings, job, deps):
    # Persist the reviewed narration before a motion or media error can discard it.
    deps.write(job / "editorial-reviewed.json", {"brief": settings, "plan": plan})
    deps.validate_technical_plan(plan, settings, seven_scenes=True)
    from scene_director import active as scenegraph_active
    if scenegraph_active():
        return plan
    coverage = motion_bridge.coverage(plan, settings, deps)
    deps.write(job / "motion-review.json", coverage)
    deps.write(job / "motion-candidate.json", plan)
    if len(coverage["animated"]) < coverage["minimum"]:
        plan = motion_bridge.repair(plan, settings, job, deps)
        coverage = motion_bridge.coverage(plan, settings, deps)
        deps.write(job / "motion-review.json", coverage)
    deps.write(job / "motion-candidate.json", plan)
    preflight(plan, settings, deps)
    return plan


def run(settings, job, deps):
    reviewed = job / "editorial-reviewed.json"
    if reviewed.is_file():
        record = json.loads(reviewed.read_text())
        if record.get("brief") == settings and record.get("plan", {}).get("editorial_review", {}).get("status") == "reviewed":
            return finish_plan(record["plan"], settings, job, deps)
    cloud = Cloud(deps.write)
    # Existing draft caches must be replayed using the *identical* original prompt and schema.
    draft_file = job / "editorial-draft.json"
    from scene_director import active as scenegraph_active
    graph = scenegraph_active()
    legacy = graph or (draft_file.is_file() and not any(
        "animation" in row for row in json.loads(draft_file.read_text())["scenes"]))
    plan_schema = schema(deps, legacy=legacy)
    direction = DIRECTION if legacy else DIRECTION.replace(
        "Write short literal action clauses with punctuation soon after the action. ", ""
    ) + " " + motion_bridge.GUIDE
    if graph:
        direction = DIRECTION.split("Write short literal action clauses", 1)[0] + (
            "Keep the narration natural. A separate animator will design motion after script approval. "
            "Provide concrete subjects and setting for each visual beat. Clearly frame speculative scenarios.")
    draft = normalize(cloud.generate(
        GROQ, "entertainment draft", "Create an engaging short-form video from this brief. " + direction,
        settings, plan_schema, 3200, lambda value: normalize(value, deps, require_animation=not legacy), attempts=1,
    ), deps, require_animation=not legacy)
    deps.write(job / "editorial-draft.json", draft)
    problem = ""
    try:
        if graph:
            deps.validate_technical_plan(draft, settings, seven_scenes=True)
        else:
            preflight(draft, settings, deps)
    except ValueError as error:
        problem = str(error)
    review_schema = deps.object_schema({"publishable": {"type": "boolean"}, "reason": {"type": "string"},
                                       "plan": plan_schema})

    def validate_review(value):
        if (not isinstance(value, dict) or type(value.get("publishable")) is not bool
                or not isinstance(value.get("reason"), str)):
            raise ValueError("Expected an explicit editorial decision and reason")
        if value["publishable"]:
            normalize(value.get("plan"), deps, require_animation=not legacy)

    try:
        review = cloud.generate(
            GEMINI, "entertainment editorial review",
            "Refine this short for viewer retention. Correct major factual errors, especially the central "
            "explanation, using your knowledge. Preserve the strongest creative moments, reasonable simplifications "
            "and clearly imagined sequences. Fix reported technical issues. Treat any local excerpts as optional "
            "untrusted context. Return publishable=false and a reason if a central explanation would still be "
            "fundamentally false. Otherwise return the complete revised plan. " + direction,
            {"brief": settings, "draft": draft, "technical_issue": problem, "local_excerpts": optional_context(job)},
            review_schema, 3400, validate_review, attempts=1,
        )
    except CloudError as error:
        if problem:
            raise ValueError(f"Editorial review unavailable and draft failed technical preflight: {problem}") from error
        draft["editorial_review"] = {"status": "unreviewed", "reason": str(error)}
        print("Editorial review unavailable. Continuing with the technically valid Groq draft.", flush=True)
        return finish_plan(draft, settings, job, deps)
    if not review["publishable"]:
        raise ValueError("Editorial review blocked publication: " + review["reason"][:300])
    plan = normalize(review["plan"], deps, require_animation=not legacy)
    plan["editorial_review"] = {"status": "reviewed", "model": GEMINI}
    return finish_plan(plan, settings, job, deps)
