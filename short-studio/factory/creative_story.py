"""Creativity-first planning with a separately verified spoken-clause ledger."""
import hashlib
import json
import re

import research_engine as research
from research_nli import THRESHOLD

VERSION = "cf2"
TYPES = ("FACT", "DEDUCTION", "POSSIBILITY", "CREATIVE")
CONDITIONAL = re.compile(r"\b(?:if|could|might|may|would|suppose|assuming)\b", re.I)
CREATIVE_OPEN = re.compile(r"^(?:imagine|picture|look|listen|zoom in|meet|what if|what would|would you)\b", re.I)
AUDIENCE_QUESTION = re.compile(
    r"^(?:(?:have|had|did|do|would|could|can|will|are|were) you\b|what if\b)", re.I)
FACTIVE = re.compile(r"\b(?:know|realiz\w*|realis\w*|remember|notice|aware|proof|prove\w*|reveals?|"
                      r"(?:wonder\w*|ask\w*) (?:why|how))\b", re.I)
EMBEDDED = re.compile(r"\b(?:because|since|which|therefore|so that|in fact|known to|as a result|where|while|and|but)\b", re.I)


def load(path):
    return json.loads(path.read_text())


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:18]


def choose_angles(settings, directory, deps, package):
    context = grounded_context(settings, package)
    identity = digest(context)
    path = directory / f"selected-angles-{identity}.json"
    if path.is_file():
        saved = load(path)
        if saved["request"] != settings:
            raise ValueError("Creative selection belongs to a different request")
        return saved["angles"]
    model = deps.ROOT / "models/Qwen3.5-4B-Q4_K_M.gguf"
    if not model.is_file():
        raise ValueError("Installed Qwen3.5 creative planner is unavailable")
    ideas = directory / f"brainstorm-{identity}.txt"
    if ideas.is_file():
        raw = ideas.read_text()
    else:
        raw = deps.qwen_json(directory, "creative-brainstorm",
            "Brainstorm three to five distinct complete directions for an entertaining educational short. "
            "Use only the supplied verified principles as real-world mechanisms. Combine them with the "
            "stated change for conditional possibilities. Keep ambiguities open. Give each direction an "
            "immediate curiosity gap, a visible subject action, a developing explanation and a payoff. "
            "Do not invent catastrophic outcomes, new facts or a mechanism which causes the premise.",
            context, None, 700, ".64", model=model)
        if len(raw.split()) < 35:
            raise ValueError("Creative brainstorm was incomplete")
        ideas.write_text(raw + "\n")
    angle = deps.object_schema({key: {"type": "string"} for key in ("hook", "arc", "visual", "payoff")})
    grammar = deps.object_schema({"angles": {
        "type": "array", "items": angle, "minItems": 1, "maxItems": 2,
    }})
    for attempt in (1, 2):
        try:
            result = deps.qwen_json(directory, f"angle-selection-{attempt}",
                "Choose the strongest dramatic arc and, if truly distinct, one alternate. Prefer a sharp "
                "curiosity gap, plausible progression, satisfying payoff and visible subject action. "
                "Use complete sentences in each field. Reject any angle requiring an invented mechanism "
                "or unverified dependency. Prefer a progression that teaches the verified principles, "
                "surprises without exaggeration, and remains conditional where the premise is ambiguous.",
                {**context, "brainstorm": raw}, grammar, 900, ".3")
            angles = result["angles"]
            if not 1 <= len(angles) <= 2 or any(
                set(row) != {"hook", "arc", "visual", "payoff"}
                or not all(isinstance(value, str) and 3 <= len(value.split()) <= 65
                           and value.rstrip().rstrip("\"”’").endswith((".", "?", "!"))
                           for value in row.values())
                for row in angles
            ) or len({research.norm(a["arc"]) for a in angles}) != len(angles):
                raise ValueError("Invalid creative arc selection")
            deps.write(path, {"request": settings, "angles": angles})
            return angles
        except (ValueError, KeyError, TypeError) as error:
            if attempt == 2:
                raise ValueError(f"Creative selection failed after two attempts: {error}") from error



def grounded_context(settings, package):
    scenario = package["scenario"]
    return {"title": settings["topic"], "stated_assumptions": scenario["assumptions"],
            "open_ambiguities": scenario.get("ambiguities", []),
            "changed_condition": scenario.get("changed_condition", ""),
            "verified_facts": {row["claim_id"]: row["claim"] for row in package["facts"]}}


def narrative_context(package):
    facts = {row["claim_id"]: row for row in package["facts"]}
    links = {f"I{i}": item for i, item in enumerate(package["conditional_inferences"], 1)}
    assumptions = {f"A{i}": text for i, text in enumerate(package["scenario"]["assumptions"], 1)}
    return facts, links, assumptions


def clause_error(clause, facts, links, assumptions, deps):
    text, kind, refs = (clause[key] for key in ("text", "kind", "refs"))
    if (kind not in TYPES or not isinstance(text, str) or not isinstance(refs, list)
            or any(not isinstance(ref, str) for ref in refs) or not 2 <= len(text.split()) <= 33
            or ";" in text or len(re.split(r"(?<=[.!?])\s+", text.strip())) != 1):
        return "Each narrated record must be a single complete sentence or spoken clause"
    if kind == "CREATIVE":
        framing = CREATIVE_OPEN.match(text) or (
            text.endswith("?") and AUDIENCE_QUESTION.match(text))
        if (refs or deps.evidence_numbers(text) or not framing
                or EMBEDDED.search(text) or FACTIVE.search(text) or ";" in text):
            return "Separate any implied fact from the rhetorical question, metaphor, or imaginary framing"
    elif kind == "FACT":
        if len(refs) != 1 or refs[0] not in facts:
            return "A real-world claim requires a verified fact ID"
    else:
        if len(refs) != 1 or refs[0] not in links:
            return "A conditional consequence needs a grounded inference ID"
        link = links[refs[0]]
        if (not link["fact_ids"] or not set(link["fact_ids"]) <= facts.keys()
                or not link["assumption_ids"] or not set(link["assumption_ids"]) <= assumptions.keys()
                or not link["uncertainty"].strip()):
            return "Inference lacks verified facts, stated assumptions or a limit"
        if not CONDITIONAL.search(text) or deps.evidence_numbers(text):
            return "Narrate a bounded conditional consequence without new precision"
    return None


def compile_and_check(plan, package, deps, verifier=research.nli, *, clause_failures=None):
    """Construct the exact spoken text from records and check each independently."""
    facts, links, assumptions = narrative_context(package)
    source_ids = {fact_id: index for index, fact_id in enumerate(facts, 1)}
    scenes = []
    failures = {}
    pairs = []
    pending = []
    used = set()
    factual = False
    inferred = False
    def rejected(scene, index, reason):
        failures.setdefault(scene, reason)
        if clause_failures is not None:
            clause_failures[(scene, index)] = reason

    for index, draft in enumerate(plan["scenes"], 1):
        key = str(index)
        records = []
        for ordinal, raw in enumerate(draft["clauses"]):
            clause = {**raw, "text": " ".join(deps.normalize_grouped_numbers(raw["text"]).split())}
            records.append(clause)
            if error := clause_error(clause, facts, links, assumptions, deps):
                rejected(key, ordinal, error)
                continue
            text, kind, refs = clause["text"], clause["kind"], clause["refs"]
            clause.update(source_ids=[], fact_ids=[], assumption_ids=[])
            if kind == "CREATIVE":
                continue
            if kind == "FACT":
                fact = facts[refs[0]]
                if (fact.get("accepted") is not True
                        or fact.get("nli", {}).get("entailment", 0) < THRESHOLD):
                    rejected(key, ordinal, "Fact lacks pinned research entailment")
                    continue
                clause["fact_ids"] = refs
                clause["source_ids"] = [source_ids[refs[0]]]
                used.add(refs[0])
                factual = True
                if text == " ".join(fact["claim"].split()):
                    clause["nli"] = fact["nli"]
                else:
                    reason = research.verify_shape(fact["concept"], fact["source"], text)
                    if reason:
                        rejected(key, ordinal, reason)
                        continue
                    # A paraphrase may not silently expand the scope of its verified atomic fact.
                    pairs.extend([{"passage": research.supporting_source(fact["source"], text)["text"], "claim": text},
                                  {"passage": fact["claim"], "claim": text}])
                    pending.append((key, ordinal, clause, 2))
            else:
                link = links[refs[0]]
                inferred = True
                clause.update(fact_ids=link["fact_ids"], assumption_ids=link["assumption_ids"],
                              source_ids=[source_ids[f] for f in link["fact_ids"]],
                              uncertainty=link["uncertainty"])
                used.update(link["fact_ids"])
                if text != " ".join(link["inference"].split()):
                    pairs.append({"passage": link["inference"], "claim": text})
                    pending.append((key, ordinal, clause, 1))
        citations = [source for row in records for source in row.get("source_ids", [])]
        scenes.append({k: v for k, v in draft.items() if k != "clauses"} | {
            "narration": " ".join(c["text"] for c in records),
            "source": citations[0] if citations else 0, "statements": records,
        })
    if pairs:
        scores = iter(verifier(pairs)["scores"])
        for key, ordinal, clause, count in pending:
            results = [next(scores) for _ in range(count)]
            clause["nli"] = results
            if any(result.get("entailment", 0) < THRESHOLD for result in results):
                rejected(key, ordinal, "Final wording is not entailed by its recorded support")
    central = {f"C{i}" for i, c in enumerate(package["scenario"]["concepts"], 1) if c["essential"]}
    covered = {facts[key]["concept_id"] for key in used}
    if not factual or not central <= covered:
        failures.setdefault("1", "Narrate the central verified explanation and use each essential foundation")
    if package["scenario"].get("hypothetical") and not inferred:
        failures.setdefault("1", "A hypothetical story needs a grounded conditional consequence")
    return {"title": plan["title"], "scenes": scenes, "story_version": VERSION}, failures


def story_schema(deps):
    clause = deps.object_schema({"text": deps.text_schema(235), "kind": {"enum": list(TYPES)},
                                 "refs": {"type": "array", "items": deps.text_schema(12), "maxItems": 1}})
    scene = deps.object_schema({
        "clauses": {"type": "array", "items": clause, "minItems": 1, "maxItems": 3},
        "image": deps.text_schema(240), "motion": {"enum": deps.MODES}, "label": deps.text_schema(48),
    })
    return deps.object_schema({"title": deps.text_schema(75),
                               "scenes": {"type": "array", "items": scene, "minItems": 7, "maxItems": 7}})


def valid_scene(scene):
    return (isinstance(scene, dict) and set(scene) == {"clauses", "image", "motion", "label"}
            and all(isinstance(scene[key], str) for key in ("image", "motion", "label"))
            and isinstance(scene["clauses"], list) and 1 <= len(scene["clauses"]) <= 3
            and all(isinstance(row, dict) and set(row) == {"text", "kind", "refs"}
                    and isinstance(row["text"], str) and isinstance(row["kind"], str)
                    and isinstance(row["refs"], list) for row in scene["clauses"]))


def draft_story(settings, package, angle, directory, deps):
    facts, links, assumptions = narrative_context(package)
    sources = research.downstream_sources(package)
    data = {"title": settings["topic"], "angle": angle, "facts": {k: v["claim"] for k, v in facts.items()},
            "conditional_inferences": links, "assumptions": assumptions}
    instruction = (
        "Write seven compelling spoken scenes, roughly 18–21 words each. Immediate hook, progressive "
        "cause-and-effect discoveries and a satisfying payoff. Reuse the selected angle only where grounded. "
        "Every scene needs a concrete visual brief and an identifiable subject doing something supported "
        "by its narration. Favor distinct actions already supported by the director: material flow, freezing "
        "fronts, walks, vessels, light, interactions and transformations. Camera moves cannot supply subject motion. "
        "Use a separate sentence or standalone spoken clause for each assertion. FACT references one F ID. "
        "DEDUCTION and POSSIBILITY reference one I ID and stay conditional, retaining its limits. "
        "CREATIVE is an imaginary invitation or rhetorical question without real-world claims, refs empty. "
        "Never hide a fact inside another statement type. Remove unsupported details and assumptions. "
        "Ground all essential concepts in the final narrative."
    )
    grammar = story_schema(deps)
    identity = digest([data, package["version"]])
    draft_path = directory / f"draft-{identity}.json"
    repair_path = directory / f"repair-{identity}.json"
    if repair_path.is_file():
        draft = load(repair_path)
    elif draft_path.is_file():
        draft = load(draft_path)
    else:
        for attempt in (1, 2):
            try:
                draft = deps.qwen_json(directory, f"creative-draft-{attempt}", instruction, data,
                                      grammar, 2350, ".45")
                if (not isinstance(draft["title"], str) or len(draft["scenes"]) != 7
                        or not all(valid_scene(scene) for scene in draft["scenes"])):
                    raise ValueError("A story needs seven well-formed scenes")
                break
            except (ValueError, KeyError, TypeError) as error:
                if attempt == 2:
                    raise ValueError(f"Creative draft remained malformed: {error}") from error
        deps.write(draft_path, draft)

    for attempt in ((2,) if repair_path.is_file() else (1, 2)):
        plan, failures = compile_and_check(draft, package, deps)
        try:
            deps.validate(plan, settings, sources)
        except ValueError as error:
            for index in range(1, 8):
                failures.setdefault(str(index), str(error))
        coverage = deps.motion_coverage({f"scene-{index:02d}": deps.visual_layers(row, settings["topic"])
                                         for index, row in enumerate(plan["scenes"], 1)})
        deps.write(directory / "creative-motion-review.json", coverage)
        for scene_id in coverage["stills"]:
            key = str(int(scene_id.split("-")[-1]))
            row = plan["scenes"][int(key)-1]
            if not (deps.visual_terms(row["image"]) & deps.visual_terms(row["narration"])):
                failures.setdefault(key, "Still must identify a subject from the narration")
            if not settings.get("instructions") and len(coverage["animated"]) < coverage["minimum"]:
                failures.setdefault(key, "Needs an executable subject action from the narrated scene")
        if not failures:
            spoken = {str(i): {"line": s["narration"], "statements": s["statements"]}
                      for i, s in enumerate(plan["scenes"], 1)}
            checks = deps.qwen_json(directory, f"creative-spoken-review-{attempt}",
                "Independently inspect the final spoken words. Reject any embedded factual assertion that "
                "is not independently supported, even if labeled creative or conditional. For each hypothetical "
                "check that the cited facts and assumptions genuinely justify the consequence and its uncertainty. "
                "Reject unjustified causal jumps, invented assumptions, hypothetical certainty and misleading "
                "factual implications in questions. Also reject redundant or disconnected story beats.",
                {**data, "spoken": spoken}, deps.object_schema(dict.fromkeys(spoken, deps.object_schema({
                    "pass": {"type": "boolean"}, "reason": {"type": "string", "maxLength": 165},
                }))), 850)
            failures = {key: item["reason"] or "Independent review rejected the spoken wording"
                        for key, item in checks.items() if item["pass"] is not True}
            if set(checks) != set(spoken):
                raise ValueError("Independent narration review omitted a scene")
        deps.write(directory / f"creative-audit-{attempt}.json", {"plan": plan, "failures": failures})
        if not failures:
            if not settings.get("instructions"):
                deps.require_subject_motion(coverage)
            return plan
        if attempt == 2:
            break
        scene = grammar["properties"]["scenes"]["items"]
        fixes = deps.qwen_json(directory, "creative-repair", instruction +
            " Replace only the listed scenes. Remove optional unsupported details, simplify a weak "
            "inference, and preserve the grounded progression.",
            {**data, "issues": failures, "draft": draft},
            deps.object_schema(dict.fromkeys(failures, scene)), 2150)
        if set(fixes) != set(failures) or not all(valid_scene(scene) for scene in fixes.values()):
            raise ValueError("Creative repair returned invalid scenes or unexpected IDs")
        for key, replacement in fixes.items():
            draft["scenes"][int(key)-1] = replacement
        deps.write(repair_path, draft)
    raise ValueError(f"Creative narration or motion failed validation: {failures}")


def run(settings, job, directory, deps, *, offline=False, selection_only=False, educational=False):
    directory.mkdir(parents=True, exist_ok=True)
    foundation_dir = directory / "foundations"
    foundation_dir.mkdir(exist_ok=True)
    package = research.run(settings["topic"], foundation_dir, deps,
                           archive=job if offline else None,
                           cache_first=None if offline else job, foundations_only=True,
                           educational=educational)
    angles = choose_angles(settings, directory, deps, package)
    if selection_only:
        return None, []
    errors = []
    for ordinal, angle in enumerate(angles, 1):
        work = directory / f"angle-{ordinal}-{digest([angle, package])}"
        work.mkdir(exist_ok=True)
        path = work / "grounded-inferences.json"
        inferences = load(path) if path.is_file() else research.reason_about(
            package["scenario"], package["facts"], work, deps, angle=angle)
        if not path.is_file():
            deps.write(path, inferences)
        try:
            if package["scenario"]["hypothetical"] and not inferences:
                raise ValueError("Angle has no grounded conditional consequence")
            grounded = {**package, "conditional_inferences": inferences}
            plan = draft_story(settings, grounded, angle, work, deps)
        except ValueError as error:
            errors.append(str(error))
            continue
        deps.write(directory / "approved-story-angle.json", angle)
        return plan, research.downstream_sources(grounded)
    raise ValueError("Grounded directions did not pass story validation: " + " | ".join(errors))
