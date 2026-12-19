"""Draft before discovery, then independently check the finished spoken script."""
import json
import os
import re

from cloud_intelligence import Cloud, GEMINI, GROQ, LITE
import creative_story as story
import research_engine as research
from research_web import WebDiscovery


def array(items, maximum, minimum=0):
    return {"type": "array", "items": items, "minItems": minimum, "maxItems": maximum}


def draft_schema(deps):
    return deps.object_schema({
        "angle": deps.text_schema(250), "draft": array(deps.text_schema(300), 7, 7),
        "assumptions": array(deps.text_schema(130), 2),
        "dependencies": array(deps.object_schema({
            "question": deps.text_schema(160), "queries": array(deps.text_schema(80), 2, 1),
            "essential": {"type": "boolean"}, "domain": {"enum": list(research.DOMAINS)},
            "evidence_type": {"enum": ["mechanism", "measurement", "count", "proportion",
                                      "comparison", "dependency", "event"]},
            "geography": {"type": "string"}, "corroborate": {"type": "boolean"},
        }), 2, 1),
    })


def validate_schema(value, schema):
    if "enum" in schema:
        if value not in schema["enum"]:
            raise ValueError("Value is not in the requested enumeration")
    elif schema["type"] == "object":
        fields = schema.get("properties", {})
        if (not isinstance(value, dict) or not set(schema.get("required", [])) <= value.keys()
                or (schema.get("additionalProperties") is False and not value.keys() <= fields.keys())):
            raise ValueError("Unexpected JSON object fields")
        for key in fields.keys() & value.keys():
            validate_schema(value[key], fields[key])
    elif schema["type"] == "array":
        if not isinstance(value, list) or not schema.get("minItems", 0) <= len(value) <= schema.get("maxItems", float("inf")):
            raise ValueError("Unexpected JSON array length")
        for item in value:
            validate_schema(item, schema["items"])
    elif schema["type"] == "boolean":
        if type(value) is not bool:
            raise ValueError("Expected JSON boolean")
    elif not isinstance(value, str) or not schema.get("minLength", 0) <= len(value) <= schema.get("maxLength", 400):
        raise ValueError("Expected bounded JSON text")


def dependencies(draft):
    concepts = {}
    for index, row in enumerate(draft["dependencies"], 1):
        question = row["question"]
        if not question.endswith("?") or not research.factual_question(question):
            raise ValueError("Dependencies must be factual questions about the real world")
        terms = research.question_terms(question)
        if not terms or any(research.question_terms(c["question"]) == terms for c in concepts.values()):
            raise ValueError("Empty or repetitive factual dependency")
        queries = []
        for query in row["queries"]:
            if not research.factual_question(query) or not 2 <= len(research.norm(query).split()) <= 12:
                raise ValueError("Expected a short real-world search query")
            if research.novel_query(query, [set(research.norm(q).split()) for q in queries]):
                queries.append(query)
        concepts[f"C{index}"] = research.classify_concept({"question": question}, {**row, "queries": queries})
    if not any(row["essential"] for row in concepts.values()):
        raise ValueError("The central explanation must have an essential dependency")
    return concepts


def evidence(settings, job, work, concepts, deps, *, live=False):
    def report(event, **data):
        with (work / "research.log").open("a") as file:
            file.write(json.dumps({"event": event, **data}, ensure_ascii=False) + "\n")

    signature = story.digest(concepts)
    variant = "cached-additions" if live and offline_mode() else "expanded" if live else "initial"
    path = work / f"ranked-{signature}-{variant}.json"
    if path.is_file():
        return story.load(path)
    captured = []
    if not live:
        for sibling in sorted(job.parent.glob("job-*"), reverse=True):
            request = sibling / "request.json"
            try:
                if request.is_file() and research.norm(story.load(request)["topic"]) == research.norm(settings["topic"]):
                    captured.extend(research.archived_candidates(sibling))
            except (OSError, ValueError, KeyError, TypeError):
                report("archive_skipped", job=sibling.name, reason="incomplete or malformed archived research")
    web = WebDiscovery(work, report, deps.write) if not offline_mode() and (live or not captured) else None
    unavailable = set()
    pool = {}
    for cid, concept in concepts.items():
        saved = work / f"pool-{signature}-{cid}-{'expanded' if live else 'initial'}.json"
        if saved.is_file():
            pool[cid] = story.load(saved)
            continue
        rows = research.select_saved_evidence(concept, captured)
        if live:
            initial_pool = work / f"pool-{signature}-{cid}-initial.json"
            if initial_pool.is_file():
                rows.extend(story.load(initial_pool))
        if web is not None:
            queries = concept["queries"]
            if live:
                # A first pass with no archived candidates already searched the first alias.
                initial_pool = story.load(work / f"pool-{signature}-{cid}-initial.json")
                queries = queries if not initial_pool else queries[-1:]
            else:
                queries = queries[:1]
            for query in queries:
                marker = work / f"query-{story.digest([cid, query])}.json"
                if marker.is_file():
                    rows.extend(story.load(marker))
                    continue
                found = research.retrieve(concept, query, settings["topic"], None, web, deps, report, unavailable)
                deps.write(marker, found)
                rows.extend(found)
        pool[cid] = list({(r["url"], research.norm(r["text"])): r for r in rows}.values())
        deps.write(saved, pool[cid])
    if variant == "cached-additions":
        initial = story.load(work / f"ranked-{signature}-initial.json")
        urls = {(row["concept_id"], row["url"]) for row in initial.values()}
        pool = {cid: [row for row in rows if (cid, row["url"]) not in urls] for cid, rows in pool.items()}
    ranked = deps.research_rank(pool, research.concepts_with_queries(concepts), report, complete_passages=True)
    # Keep subordinate clauses and qualifications from the actual passage intact.
    output = {f"{cid}-S{i}": {**row, "concept_id": cid}
              for cid, rows in ranked.items() for i, row in enumerate(rows[:2 if variant == "cached-additions" else 4], 1)}
    deps.write(path, output)
    return output


def review_schema(deps, sources, assumptions):
    text = deps.text_schema
    structured = deps.object_schema
    return structured({
        "facts": array(structured({"source": {"enum": list(sources)}, "claim": text(250)}), 8, 1),
        "inferences": array(structured({
            "fact_ids": array({"enum": [f"F{i}" for i in range(1, 9)]}, 4, 1),
            "assumption_ids": array({"enum": list(assumptions)}, 2, 1),
            "inference": text(225), "uncertainty": text(145),
        }), 4 if assumptions else 0),
        "story": story.story_schema(deps),
    })


REVIEW = (
    "You are a creative science editor. Preserve the most engaging accurate part of the draft, correct material "
    "scientific errors, and remove optional claims that the real source material does not support. Facts are "
    "atomic and must answer their source's assigned question. Paraphrase, preserve qualifications including "
    "if/when conditions, avoid new numerical claims, and do not copy a citation or the entire passage. "
    "Number facts and inferences implicitly by array order, starting at F1 and I1. Inferences must follow "
    "from referenced verified facts plus the supplied assumptions, and state a real limit. Equality between "
    "imagined and actual conditions requires justification. Preserve ambiguity and avoid invented physical mechanisms. "
    "Write seven distinct scenes of natural spoken narration, around 18–22 words each, with a powerful hook and "
    "a payoff. For each clause use FACT with exactly one F reference, DEDUCTION or POSSIBILITY with one I "
    "reference and explicitly conditional phrasing, or CREATIVE without refs for a standalone imaginary invitation "
    "or rhetorical question with no factual assertion. Use short clauses. Never hide real facts inside creative "
    "or speculative text. Make the central verified explanation audible. Visuals should depict distinct narrated "
    "subjects moving, interacting, transforming or flowing. Name the material, object, direction and state "
    "change explicitly in narration where appropriate so the production director can recognize it. Choose flow "
    "for moving material, route for journeys, compare only for a comparison. At least four scenes need executable "
    "motion. The generic particle renderer recognizes literal narrated water, air, wind, currents, sediment or "
    "particles that rise, sink, fall, or flow, move, drift or travel upwards, downwards, sideways, across or toward "
    "something. Use those actions only if physically accurate. The procedural director also recognizes distinct "
    "supported processes such as freezing fronts and droplet formation. Camera motion alone does not count. "
    "Give each scene a concrete image with framing and subject; no captions or text overlays in the image."
)


def validate_review(result, schema):
    validate_schema(result, schema)
    if not all(story.valid_scene(scene) for scene in result["story"]["scenes"]):
        raise ValueError("Review did not return seven valid scenes")


def central_concepts(concepts, title, hypothetical):
    # One explanatory answer is central for a single factual question. A compound
    # question or a hypothetical can genuinely depend on distinct foundations.
    multiple = title.count("?") > 1 or re.search(r"\b(?:and|or) (?:why|how|what|when|where)\b", title, re.I)
    if hypothetical or multiple:
        return concepts
    central = next(key for key, concept in concepts.items() if concept["essential"])
    return {key: {**concept, "essential": key == central} for key, concept in concepts.items()}


def verified_facts(review, concepts, candidates, work, deps):
    proposed = []
    for i, item in enumerate(review["facts"], 1):
        row = candidates[item["source"]]
        if row.get("observation"):
            options = [(row, research.observation_claim(row["observation"]))]
        else:
            options = [(row, item["claim"].strip())]
            options.extend((candidate, item["claim"].strip()) for candidate in candidates.values()
                           if candidate != row and not candidate.get("observation")
                           and candidate["concept_id"] == row["concept_id"])
        for source, claim in options[:6]:
            proposed.append({"claim_id": f"F{i}", "concept_id": row["concept_id"],
                             "concept": concepts[row["concept_id"]], "source": source, "claim": claim})
    path = work / f"facts-{story.digest([research.SCOPE_VERSION, proposed])}.json"
    if path.is_file():
        return story.load(path)["decisions"]
    decisions, metrics = research.verified_proposals(proposed)
    selected = {}
    for decision in decisions:
        key = decision["claim_id"]
        if key not in selected or (decision["accepted"] and not selected[key]["accepted"]):
            selected[key] = decision
    selected = list(selected.values())
    deps.write(path, {"decisions": selected, "alternatives": decisions, "metrics": metrics})
    return selected


def repair_clauses(draft, failed, decisions, deps):
    """Keep passing text and use only propositions that already passed verification."""
    all_text = {research.norm(clause["text"]) for scene in draft["scenes"] for clause in scene["clauses"]}
    scenes = []
    for i, scene in enumerate(draft["scenes"]):
        clauses = []
        for j, clause in enumerate(scene["clauses"]):
            if (str(i + 1), j) in failed and clause["kind"] == "FACT" and len(clause["refs"]) == 1:
                fact = decisions.get(clause["refs"][0])
                if fact and fact["accepted"] and research.norm(fact["claim"]) not in all_text:
                    clause = {**clause, "text": fact["claim"]}
                    all_text.add(research.norm(fact["claim"]))
                elif (fact and not fact["accepted"] and (not fact["concept"]["essential"] or any(
                        other["accepted"] and other["concept_id"] == fact["concept_id"]
                        for other in decisions.values()))):
                    survivors = [r for k, r in enumerate(scene["clauses"])
                                 if (str(i + 1), k) not in failed]
                    if sum(len(r["text"].split()) for r in survivors) >= deps.scene_word_minimum(i):
                        continue
            clauses.append(clause)
        scenes.append({**scene, "clauses": clauses})
    return {**draft, "scenes": scenes}


def check_review(review, concepts, candidates, scenario, settings, work, deps):
    if (not isinstance(review.get("story"), dict)
            or not isinstance(review["story"].get("scenes"), list)
            or len(review["story"]["scenes"]) != 7
            or not all(story.valid_scene(scene) for scene in review["story"]["scenes"])):
        return None, {"scenario": scenario, "facts": [], "conditional_inferences": []}, {
            "plan": "Expected seven complete scenes with well-formed statement records"}
    decisions = verified_facts(review, concepts, candidates, work, deps)
    facts = [row for row in decisions if row["accepted"]]
    base_errors = {}
    for cid, c in concepts.items():
        supporting = [f for f in facts if f["concept_id"] == cid]
        corroboration = {f["source"]["url"].split("/")[2] for f in supporting}
        if c["essential"] and (not supporting or (c["corroborate"] and len(corroboration) < 2)):
            base_errors[cid] = "Essential factual explanation lacks documentary support: " + c["question"]
    package = {"scenario": scenario, "facts": facts, "conditional_inferences": review["inferences"]}
    draft = review["story"]
    for _ in range(2):
        failed = {}
        plan, failures = story.compile_and_check(draft, package, deps, clause_failures=failed)
        repaired = repair_clauses(draft, failed, {f["claim_id"]: f for f in decisions}, deps)
        if repaired == draft:
            break
        draft = repaired
        deps.write(work / "offline-story-repair.json", draft)
        package["repaired_story"] = draft
    else:
        plan, failures = story.compile_and_check(draft, package, deps)
    refs = {ref for scene in draft["scenes"] for clause in scene["clauses"] for ref in clause["refs"]
            if isinstance(ref, str)}
    errors = {**base_errors, **failures}
    errors.update({row["claim_id"]: row["reason"] for row in decisions
                   if not row["accepted"] and row["claim_id"] in refs})
    if errors:
        return None, package, errors
    try:
        production_preflight(plan, settings, research.downstream_sources(package), deps, work)
    except ValueError as error:
        errors["plan"] = str(error)
    return (None if errors else plan), package, errors


def production_preflight(plan, settings, sources, deps, work):
    from editorial import direct_sequence, inspect_scenes
    deps.validate(plan, settings, sources)
    deps.audit(plan, sources)
    directions = direct_sequence(plan["scenes"], settings["topic"], inspect_scenes(plan["scenes"]))
    coverage = deps.motion_coverage({f"scene-{i:02d}": direction for i, direction in enumerate(directions, 1)})
    deps.write(work / "motion-review.json", coverage)
    deps.require_subject_motion(coverage)
    return coverage


def offline_mode():
    return all(os.getenv(name) == "0" for name in (
        "FACTORY_GROQ_DAILY_REQUESTS", "FACTORY_GEMINI_DAILY_REQUESTS", "FACTORY_TAVILY_MAX_REQUESTS"))


def run(settings, job, deps, *, reviewer=GEMINI):
    work = job / "hybrid-v1"
    work.mkdir(exist_ok=True)
    cloud = Cloud(deps.write)
    hypothetical = not deps.educational_topic(settings["topic"], settings.get("instructions", ""))
    schema = draft_schema(deps)

    def validate_draft(result):
        validate_schema(result, schema)
        dependencies(result)
        if bool(result["assumptions"]) != hypothetical:
            raise ValueError("Scenario assumptions do not match the request")

    draft = cloud.generate(GROQ, "writing and research targets",
        "Brainstorm several different entertaining angles privately, choose the strongest, then draft seven spoken "
        "beats with a compelling hook, escalating causal explanation and a payoff. Favor an unexpected but "
        "defensible angle and visualizable subject action. Mark at most two specific existing factual dependencies, "
        "each with short alternate textbook search phrases. Make only the central explanation essential unless it "
        "truly requires two distinct facts. Optional material must be dispensable. Hypotheticals search real-world "
        "principles, not the fictional outcome. Never silently expand the premise. State the premise as a scenario "
        "assumption for hypotheticals. For factual stories return no assumptions. Set corroborate only for disputed "
        "or consequential empirical claims.", {**settings, "hypothetical": hypothetical}, schema, 2200, validate_draft)
    deps.write(work / "initial-draft.json", draft)
    concepts = dependencies(draft)
    assumptions = {f"A{i}": text for i, text in enumerate(draft["assumptions"], 1)}
    required = central_concepts(concepts, settings["topic"], hypothetical)
    scenario = {"hypothetical": hypothetical, "assumptions": draft["assumptions"], "concepts": list(required.values())}
    candidates = evidence(settings, job, work, concepts, deps)
    issues = {}
    previous = None
    package = None
    for attempt in (1, 2):
        if not candidates and attempt == 1 and not offline_mode():
            candidates = evidence(settings, job, work, concepts, deps, live=True)
        if not candidates:
            break
        schema = review_schema(deps, candidates, assumptions)
        source_context = {key: {field: row.get(field) for field in ("title", "url", "text", "observation", "concept_id")}
                          for key, row in candidates.items()}
        instruction = REVIEW
        context = {"title": settings["topic"], "duration": settings["duration"], "style": settings["style"],
                   "instructions": settings["instructions"], "draft": draft, "assumptions": assumptions,
                   "concepts": concepts, "sources": source_context, "issues": issues, "previous": previous}
        stage = "editorial review"
        if attempt == 2:
            stage = "targeted editorial repair"
            instruction += (" Correct only the reported issues and keep passing beats. Use the accepted propositions "
                            "where a paraphrase failed, or propose a source-backed replacement. Preserve conditions and do not "
                            "strengthen may or should into will. Plain rhetorical "
                            "questions and nonfactual imagery are permitted. Put testable claims in FACT records. "
                            "Replace scenes that cannot retain correct narration and supported movement. Use a short literal "
                            "subject-action-direction clause and end it with punctuation within about 50 characters of "
                            "the verb for the generic particle renderer. Do this only for source-supported movement.")
            context.update(concepts=required,
                           previous=previous | {"story": package.get("repaired_story", previous["story"])},
                           lengths={"scenes": [deps.scene_word_minimum(i) for i in range(7)], "scene_max": 32,
                                    "total_min": round(settings["duration"] * 1.9),
                                    "total_max": round(settings["duration"] * 3.35)},
                           accepted_facts=[{"claim_id": f["claim_id"], "concept_id": f["concept_id"], "claim": f["claim"],
                                            "supporting_span": f["source"]["text"], "source_url": f["source"]["url"]}
                                           for f in package["facts"]])
            deps.write(work / "editorial-repair-request.json",
                       {"model": reviewer, "stage": stage, "instruction": instruction,
                        "data": context, "schema": schema, "max_output_tokens": 4800})
        result = cloud.generate(reviewer, stage, instruction, context, schema, 4800,
                                lambda response: validate_review(response, schema))
        plan, package, issues = check_review(result, required, candidates, scenario, settings, work, deps)
        if attempt == 1 and offline_mode() and any(key in required for key in issues):
            alternatives = evidence(settings, job, work, concepts, deps, live=True)
            candidates.update({key.replace("-S", "-R"): row for key, row in alternatives.items()})
            if alternatives:
                plan, package, issues = check_review(result, required, candidates, scenario, settings, work, deps)
        if not issues:
            audit = deps.object_schema({"pass": {"type": "boolean"}, "reason": {"type": "string"}})
            audit_data = {"title": settings["topic"], "assumptions": assumptions,
                          "required_questions": [c["question"] for c in required.values() if c["essential"]],
                          "facts": {f["claim_id"]: f["claim"] for f in package["facts"]},
                          "inferences": result["inferences"],
                          "spoken": [s["statements"] for s in plan["scenes"]]}
            decision = cloud.generate(GROQ, "final spoken accuracy",
                "Audit the actual seven spoken scenes independently. Check that the title and essential questions "
                "are answered by the verified facts as spoken. Reject material factual leaps, misrepresented "
                "conditions, premise changes, unsupported deductions or factual assertions hidden in creative "
                "phrasing. Allow reasonable cinematic framing and omissions. Return one concise actionable reason "
                "if anything fails. Focus on factual and narrative integrity, not production aesthetics.",
                audit_data, audit, 1200, lambda response: validate_schema(response, audit))
            if decision["pass"]:
                deps.write(work / "verified-story.json", package)
                return plan, research.downstream_sources(package)
            issues["independent_review"] = decision["reason"] or "Spoken accuracy check failed"
        deps.write(work / f"review-issues-{attempt}.json", issues)
        if attempt == 1 and not offline_mode() and any(key.startswith("C") for key in issues):
            expanded = evidence(settings, job, work, concepts, deps, live=True)
            known = {(row["concept_id"], row["url"], row["text"]) for row in candidates.values()}
            for row in expanded.values():
                key = row["concept_id"], row["url"], row["text"]
                if key not in known:
                    candidates[f"{row['concept_id']}-R{len(candidates) + 1}"] = row
                    known.add(key)
        previous = result
    if not issues:
        questions = ", ".join(concept["question"] for concept in concepts.values())
        raise research.UnresolvedEvidence(f"No credible candidate passages for {questions}")
    raise research.UnresolvedEvidence(f"Hybrid story did not pass grounding or production preflight: {issues}")
