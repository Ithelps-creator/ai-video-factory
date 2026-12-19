"""Adaptive discovery, independent claim verification and scenario provenance."""
from decimal import Decimal
import hashlib
from http.client import HTTPException
import json
from pathlib import Path
import re
import subprocess
import time
from urllib.parse import urlsplit

from evidence import NUMBER, decimal, rejection, requirements
from research_nli import REVISION, THRESHOLD
from research_tavily import SearchBudgetExhausted, SearchStopped, SearchUnavailable, Tavily, credential
from research_web import WebDiscovery

VERSION = "v6"


class UnresolvedEvidence(ValueError):
    """Essential concepts could not be grounded within the allowed research stages."""
DOMAINS = ("earth", "health", "society", "physical", "general")
MAX_CONCEPTS = 5
PRIMARY_HOSTS = {"openstax.org", "britannica.com", "worldbank.org", "un.org", "who.int",
                 "oecd.org", "si.edu", "royalsociety.org", "royalsociety.org.uk"}


def norm(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


def authoritative(row):
    host = (urlsplit(row["url"]).hostname or "").casefold()
    return (bool(re.search(r"\.(?:gov|edu|ac)(?:\.[a-z]{2})?$", host))
            or any(host == root or host.endswith("." + root) for root in PRIMARY_HOSTS)
            or (row.get("provider") in {"crossref", "europe-pmc"} and
                not re.search(r"\b(?:retraction|withdrawn|correction to)\b", row["title"], re.I)))


SIGNED = r"(?<!\w)[+−-]?\d+(?:[,.]\d+)*(?:e[+-]?\d+)?"
UNITS = {"%": r"%|per cent|percent", "temperature-c": r"°\s*C|degrees? Celsius",
         "temperature-f": r"°\s*F|degrees? Fahrenheit", "people": r"people|persons",
         "km/h": r"km/h|kilomet(?:er|re)s? per hour", "m/s": r"m/s|met(?:er|re)s? per second",
         "kg": r"kg|kilograms?", "g": r"grams?", "percentage points": r"percentage points?"}


def quantities(text):
    values = set()
    for unit, pattern in UNITS.items():
        for match in re.finditer(rf"({SIGNED})\s*(?:{pattern})(?![a-z])", text, re.I):
            values.add((decimal(match[1].replace(",", "").replace("−", "-")), unit))
    return values



def percentage_denominators(text):
    pattern = (
        rf"({SIGNED})\s*(?:%|per cent|percent)\s+of\s+"
        r"([^.;!?\n]+)"
    )
    result = set()
    for match in re.finditer(pattern, text, re.I):
        value = decimal(
            match[1].replace(",", "").replace("−", "-")
        )
        phrase = re.split(
            r"\b(?:in|during|as of|were|are|was|is|have|has)\b",
            match[2], maxsplit=1, flags=re.I
        )[0]
        denominator = norm(phrase)
        if denominator:
            result.add((value, denominator))
    return result

def rounded_match(claimed, original, approximate):
    if claimed == original:
        return True
    if not approximate or claimed is None or original is None or claimed.is_zero():
        return False
    # Decimal retains the significant place written by the claimant.
    place = claimed.as_tuple().exponent
    if place == 0 and abs(claimed) >= 100:
        place = len(str(abs(int(claimed)))) - len(str(abs(int(claimed))).rstrip("0"))
    from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
    try:
        return original.quantize(Decimal(1).scaleb(place), rounding=ROUND_HALF_UP) == claimed
    except InvalidOperation:
        return False


def observation_matches(concept, row):
    observation = row.get("observation")
    if not observation:
        return True
    if concept.get("evidence_type") not in {"count", "proportion", "comparison", "measurement"}:
        return False
    question = norm(concept["question"])
    measure = norm(observation["measure"])
    dimensions = (
        r"\b(?:workers?|workforce|employees?|employment|labou?r|jobs?)\b",
        r"\b(?:fertility|births?|birthrate|reproduction)\b",
        r"\b(?:deaths?|mortality)\b",
        r"\b(?:population|inhabitants?|residents?)\b",
    )
    for family in dimensions[:-1]:
        if bool(re.search(family, question)) != bool(re.search(family, measure)):
            return False
    if re.search(dimensions[-1], question) and not re.search(dimensions[-1], measure):
        return False
    aliases = {"men": "male", "women": "female", "males": "male", "females": "female",
               "workers": "employment", "workforce": "employment", "labour": "employment",
               "labor": "employment", "jobs": "employment"}
    generic = set("how what is was are were of the a an in for to recorded count number share proportion percentage "
                  "global globally world total current most recent latest value rate population people inhabitants".split())
    def terms(text):
        return {aliases.get(word, word) for word in text.split()} - generic
    if not terms(question) & terms(measure):
        # Generic totals without an explicit subgroup are legitimate.
        if terms(question) or terms(measure) or not re.search(dimensions[-1], measure):
            return False
    sex = {"male", "female"}
    return not (terms(question) & sex) or (terms(question) & sex) == (terms(measure) & sex)


def observation_claim(observation):
    from decimal import Decimal
    value = format(Decimal(observation["value"]), "f")
    measure = observation["measure"]
    unit = "percent" if observation["unit"] == "%" else observation["unit"]
    scope = (f"from {observation['calculation']['from_year']} to {observation['calculation']['to_year']}"
             if observation.get("calculation") else f"in {observation['year']}")
    action = "changed by" if observation.get("calculation") else "was recorded at"
    denominator = observation.get("denominator")
    reference = f", relative to {denominator}" if denominator and norm(denominator) not in norm(measure) else ""
    return f"{measure} for {observation['geography']} {action} {value} {unit} {scope}{reference}."


SCOPE_VERSION = "proposition-scope-v2"
CONDITION = re.compile(r"\b(?:if|unless|only when|provided|without|assuming|when)\b", re.I)
ASSUMPTION = re.compile(r"\b(?:assumptions? (?:were|was|is|are|made)|assum(?:e|es|ed) that)\b", re.I)
CONTEXT_LIMIT = re.compile(
    r"\b(?:some of (?:these|those) cases|in (?:this|these|our) simulations?|most of the time|"
    r"in this sample|under (?:these|those|our) (?:conditions|assumptions))\b", re.I)
DEPENDENT_SENTENCE = re.compile(
    r"^(?:it|its|they|their|these|those|this|such|then|therefore|in (?:this|that|these|those) case)\b", re.I)


def supporting_source(row, claim):
    """Isolate standalone propositions without peeling restrictions from their clauses."""
    passage = row["text"]
    if row.get("observation") or not any(pattern.search(passage) for pattern in (CONDITION, ASSUMPTION, CONTEXT_LIMIT)):
        return row
    sentences = re.split(r"(?<=[.!?])\s+", passage)
    if len(sentences) == 1:
        return row
    terms = question_terms(claim)
    scores = [len(question_terms(sentence) & terms) for sentence in sentences]
    best = max(scores)
    choices = [i for i, score in enumerate(scores) if score == best]
    if best < 3 or len(choices) != 1:
        return row
    index = choices[0]
    sentence = sentences[index]
    if (DEPENDENT_SENTENCE.match(sentence)
            or (index and ASSUMPTION.search(sentences[index - 1]))
            or (index + 1 < len(sentences) and re.match(
                r"^(?:however|but|this (?:only|applies)|(?:it|they) (?:only|cannot)|(?:that|this) (?:requires|assumes))\b",
                sentences[index + 1], re.I))):
        return row
    return {**row, "text": sentence, "full_passage": passage}


def verify_shape(concept, row, claim):
    passage = row["text"]
    if not observation_matches(concept, row):
        return "observation does not measure the requested subject and relationship"
    if not authoritative(row):
        return "source authority was not established"
    if len(norm(claim).split()) < 5 or norm(claim) == norm(passage) or norm(claim) == norm(row["title"]):
        return "claim is trivial or repeats the evidence"
    if re.search(r"\b(?:this animation|this video|this illustration) (?:shows|depicts|is)\b", passage, re.I):
        return "illustration description does not establish the scientific claim"
    reason = rejection(concept, row, passage)
    if reason:
        return reason
    actual = {decimal(value.replace(",", "").replace("−", "-")) for value in re.findall(SIGNED, passage, re.I)}
    numbers = {decimal(value.replace(",", "").replace("−", "-")) for value in re.findall(SIGNED, claim, re.I)}
    approximate = bool(re.search(r"\b(?:about|around|roughly|approximately)\b", claim, re.I))
    if any(not any(rounded_match(number, source, approximate and not (
            number is not None and Decimal("1800") <= number <= Decimal("2099")
            and number == number.to_integral_value())) for source in actual) for number in numbers):
        return "claim includes an unmatched numeric value or date"
    known_quantities = quantities(passage)
    if any(not any(unit == known_unit and rounded_match(value, known, approximate)
                   for known, known_unit in known_quantities) for value, unit in quantities(claim)):
        return "claim changed an observed unit or value-unit pair"

    if not row.get("observation"):
        if any(unit == "%" for _, unit in quantities(claim)):
            source_denominators = percentage_denominators(passage)
            claim_denominators = percentage_denominators(claim)
            if not claim_denominators:
                return "percentage claim lacks an explicit verifiable denominator"
            if any(not any(denominator == known_denominator and rounded_match(value, known, approximate)
                           for known, known_denominator in source_denominators)
                   for value, denominator in claim_denominators):
                return "percentage claim changed or obscured the source denominator"

    if numbers and row.get("observation"):
        observation = row["observation"]
        if not any(unit == observation["unit"] and rounded_match(value, decimal(observation["value"]), approximate)
                   for value, unit in quantities(claim)):
            return "claim omitted or changed the observed value and unit"
        if observation["unit"] == "%" and not re.search(r"%|\bpercent\b", claim, re.I):
            return "claim lost the observed percent unit"
        if observation.get("denominator") and norm(observation["denominator"]) not in norm(claim):
            return "claim omitted or changed the statistical denominator"
        if observation.get("calculation"):
            years = (observation["calculation"]["from_year"], observation["calculation"]["to_year"])
        else:
            years = (observation["year"],)
        if any(year not in claim for year in years):
            return "claim omitted the observation dates"
    support = supporting_source(row, claim)["text"]
    if ASSUMPTION.search(support) and not re.search(r"\b(?:assum\w*|hypothes\w*|model\w*)\b", claim, re.I):
        return "claim presents a source assumption as an established fact"
    if CONTEXT_LIMIT.search(support) and not CONTEXT_LIMIT.search(claim):
        return "claim generalizes a finding beyond its observed or modeled context"
    if CONDITION.search(support) and not CONDITION.search(claim):
        return "claim omitted a source condition"
    if ";" in claim or len(re.split(r"(?<=[.!?])\s+", claim.strip())) > 1:
        return "claim must express one atomic proposition"
    if requirements(concept)["ratio"] and not re.search(r"%|\b(?:percent|proportion|fraction|ratio)\b", claim, re.I):
        return "claim omitted the proportion requested by the concept"
    return None


def nli(pairs):
    python = Path(__import__("os").environ.get("AVF_NLI_PYTHON", __import__("sys").executable))
    if not python.is_file():
        raise ValueError("Installed NLI interpreter unavailable: AVF_NLI_PYTHON")
    result = subprocess.run([str(python), str(Path(__file__).with_name("research_nli.py"))],
                            input=json.dumps(pairs), text=True, capture_output=True,
                            timeout=90, check=False)
    if result.returncode:
        raise ValueError(f"Offline NLI worker exited {result.returncode}: {result.stderr[-400:]}")
    output = json.loads(result.stdout)
    if output["revision"] != REVISION or len(output["scores"]) != len(pairs):
        raise ValueError("Unexpected NLI worker response")
    return output


def verified_proposals(items, worker=nli):
    decisions = []
    pending = []
    for proposed in items:
        concept, row, claim = (proposed[k] for k in ("concept", "source", "claim"))
        reason = verify_shape(concept, row, claim)
        support = supporting_source(row, claim)
        if not reason and support is not row:
            reason = verify_shape(concept, support, claim)
        decision = {**proposed, "source": support, "reason": reason, "accepted": False}
        decisions.append(decision)
        if not reason:
            pending.append(decision)
    metrics = {}
    if pending:
        pairs = [{"passage": item["source"]["text"], "claim": item["claim"]} for item in pending]
        result = worker(pairs)
        metrics = {k: v for k, v in result.items() if k != "scores"}
        for item, score in zip(pending, result["scores"], strict=True):
            item["nli"] = score
            item["accepted"] = score.get("entailment", 0) >= THRESHOLD
            if not item["accepted"]:
                item["reason"] = score.get("reason", "entailment below 0.90")
    return decisions, metrics


def factual_question(question):
    return not re.search(r"\b(?:what if|would|might|suppose|hypothetically|in this scenario)\b", question, re.I)


def question_terms(text):
    words = set(norm(text).split())
    return words - set("a an the how what why when which where of in for does do is are was were to and by on".split())


def classify_concept(concept, metadata):
    question = concept["question"]
    kind = metadata["evidence_type"]
    if re.search(r"\b(?:how many|number of)\b", question, re.I):
        kind = "count"
    elif re.search(r"\b(?:proportion|percentage|share of|fraction)\b", question, re.I):
        kind = "proportion"
    elif re.search(r"\b(?:how fast|how high|how far|how hot|how cold|what (?:is|was) (?:the )?(?:speed|temperature|density|mass|distance))\b", question, re.I):
        kind = "measurement"
    elif kind in {"count", "proportion", "measurement", "comparison"} and not re.search(
        r"\b(?:measur\w*|amount|rate|average|much|long|compar\w*|between|difference|change|trend|"
        r"population size|temperature|pressure|density|speed|distance|weight|height|depth|period)\b",
        question, re.I
    ):
        kind = "event" if re.match(r"\bwhen\b", question, re.I) else "mechanism"
    geo = metadata["geography"].strip()
    if geo and not re.search(r"\b" + re.escape(geo) + r"\b", question, re.I):
        geo = ""
    return {**concept, **metadata, "evidence_type": kind, "geography": geo}


def validate_decomposition(brief):
    concepts = brief["concepts"]
    if not 1 <= len(concepts) <= MAX_CONCEPTS or not any(c["essential"] for c in concepts):
        raise ValueError("Adaptive brief needs an essential factual foundation")
    seen = []
    for c in concepts:
        q = c["question"]
        vocabulary = question_terms(q)
        if not factual_question(q) or len(vocabulary) < 3 or not q.endswith("?"):
            raise ValueError(f"Concept is speculative or not independently searchable: {q}")
        if any(len(vocabulary & other) / len(vocabulary | other) >= .72
               or vocabulary == other for other in seen):
            raise ValueError(f"Redundant concepts: {q}")
        seen.append(vocabulary)
        for query in c["queries"]:
            if not factual_question(query) or not 2 <= len(norm(query).split()) <= 12:
                raise ValueError(f"Invalid factual search phrase: {query}")


def plan_research(topic, directory, deps, *, story_seed=None, foundations_only=False):
    item = deps.object_schema({"question": deps.text_schema(130), "essential": {"type": "boolean"},
                              "queries": {"type": "array", "items": deps.text_schema(80),
                                          "minItems": 1, "maxItems": 2}})
    fields = {
        "hypothetical": {"type": "boolean"},
        "ambiguities": {"type": "array", "items": deps.text_schema(130), "maxItems": 4},
        "concepts": {"type": "array", "items": item, "minItems": 1, "maxItems": 3 if foundations_only else MAX_CONCEPTS},
    }
    if foundations_only:
        fields["changed_condition"] = {"type": "string"}
    brief_schema = deps.object_schema(fields)
    model = deps.ROOT / "models/Qwen3.5-4B-Q4_K_M.gguf"
    if not model.is_file():
        raise ValueError("Installed Qwen3.5-4B research planner is unavailable")

    baseline_context = None
    changed_condition = ""

    if foundations_only and re.match(r"^what\s+if\b", topic, re.I):
        changed_condition = re.sub(
            r"^what\s+if\s+", "", topic,
            flags=re.I
        ).rstrip("?").strip()

        baseline_context = deps.qwen_json(
            directory,
            "normal-world-context",
            "Describe only how the relevant phenomenon "
            "normally works in the real world. Identify "
            "three relevant textbook principles. "
            "Do not explain the imagined change or its "
            "consequences. Do not invent mechanisms. "
            "Use three concise bullets, under 75 words.",
            {"title": topic},
            None, 320, ".25", model=model
        )

        if not isinstance(baseline_context, str) or len(
            baseline_context.split()
        ) < 12:
            raise ValueError("Incomplete normal-world context")

        (directory / "normal-world-context.txt").write_text(
            baseline_context
        )

    feedback = ""
    for attempt in (1, 2):
        try:

            if baseline_context is not None:
                brief = deps.qwen_json(
                    directory,
                    f"baseline-questions-{attempt}",
                    "Generate independently searchable "
                    "textbook research questions from the "
                    "ordinary real-world principles below. "
                    "These principles are provisional and "
                    "require verification. Select one or two "
                    "essential mechanisms. Use concise "
                    "complete questions and specific search "
                    "terms. Do not invent a scenario. "
                    "Set hypothetical to false, "
                    "changed_condition to an empty string "
                    "and ambiguities to an empty array.",
                    {
                        "ordinary_principles": baseline_context,
                        "previous_issue": feedback
                    },
                    brief_schema, 850, model=model
                )
                brief["hypothetical"] = True
                brief["changed_condition"] = changed_condition
            else:
                brief = deps.qwen_json(directory, f"decompose-v6-{attempt}",
                    "List only specific questions about distinct, documented factual foundations for this title. "
                    "For a hypothetical, ask about ordinary mechanisms, measures or events that explain the premise, "
                    "without asking what would happen. Mark essential versus optional. List material unresolved "
                    "ambiguities as questions. Never resolve an ambiguity, assert a new scenario condition, "
                    "or impose a fixed taxonomy. Give natural independently searchable queries. If a selected story "
                    "angle is supplied, identify at most two essential real-world mechanisms needed for it. Skip "
                    "optional ornaments, hypothetical outcomes and mechanisms unrelated to that angle. "
                    "If foundations_only is true, identify exactly the ordinary principles or mechanisms that "
                    "normally govern the changed condition, with one or two essential questions. "
                    "Search specific established terms, especially textbook names for the normal process. "
                    "Do not attempt to document the hypothetical event, describe a fictional mechanism, "
                    "or research impacts before grounding the governing principles. In changed_condition, "
                    "copy the changed condition from the title verbatim, or use an empty string for factual titles.",
                    {"title": topic, "selected_angle": story_seed, "foundations_only": foundations_only,
                     "previous_issue": feedback},
                    brief_schema, 950, model=model)
            validate_decomposition(brief)
            if foundations_only and (brief["hypothetical"] or re.match(r"^what\s+if\b", topic, re.I)):
                changed = brief["changed_condition"].strip()
                if len(changed.split()) < 2 or norm(changed) not in norm(topic):
                    raise ValueError("Changed condition must come from the title without adding assumptions")
            if (story_seed or foundations_only) and (len(brief["concepts"]) > 3
                               or sum(c["essential"] for c in brief["concepts"]) >
                              (3 if foundations_only and not story_seed
                               and not brief["hypothetical"]
                               and not re.match(r"^what\s+if\b", topic, re.I)
                               else 2)):
                raise ValueError("A story angle needs at most two essential and three total dependencies")
            break
        except (ValueError, TypeError, KeyError) as error:
            feedback = str(error)
    else:
        error = UnresolvedEvidence if story_seed else ValueError
        raise error(f"Research decomposition rejected: {feedback}")
    concepts = {f"C{i}": c for i, c in enumerate(brief["concepts"], 1)}
    kinds = ["mechanism", "measurement", "count", "proportion", "comparison", "dependency", "event"]
    fields = deps.object_schema({"domain": {"enum": list(DOMAINS)}, "evidence_type": {"enum": kinds},
                                 "geography": {"type": "string", "maxLength": 45},
                                 "corroborate": {"type": "boolean"}})
    classified = deps.qwen_json(directory, "classify-v6",
        "Classify each question independently without rewriting it. A mechanism explains how something occurs; "
        "a measurement is a physical quantity; count, proportion and comparison are distinct. "
        "Geography must be explicit in the question and is empty for universal facts. "
        "Require corroboration only for genuinely disputed or consequential empirical claims.",
        {key: c["question"] for key, c in concepts.items()},
        deps.object_schema(dict.fromkeys(concepts, fields)), 600, model=model)
    if set(classified) != set(concepts) or any(
        row["domain"] not in DOMAINS or row["evidence_type"] not in kinds
        or not isinstance(row["geography"], str) or type(row["corroborate"]) is not bool
        for row in classified.values()
    ):
        raise ValueError("Invalid independent research metadata")
    hypothetical = brief["hypothetical"] or bool(re.match(r"^what\s+if\b", topic, re.I))
    return {"interpretation": topic, "hypothetical": hypothetical,
            "changed_condition": brief.get("changed_condition", "") if hypothetical else "",
            "assumptions": [topic] if hypothetical else [],
            "ambiguities": [q for q in brief["ambiguities"] if q.endswith("?")],
            "concepts": [classify_concept(c, classified[key]) for key, c in concepts.items()]}


def educational_plan(topic, directory, deps):
    """Keep the user's central explanation essential and use aliases for discovery."""
    kinds = ("mechanism", "measurement", "count", "proportion", "comparison", "dependency", "event")
    schema = deps.object_schema({
        "domain": {"enum": list(DOMAINS)},
        "evidence_type": {"enum": list(kinds)},
        "geography": {"type": "string"},
        "corroborate": {"type": "boolean"},
        "queries": {"type": "array", "items": deps.text_schema(80), "minItems": 1, "maxItems": 2},
    })
    model = deps.ROOT / "models/Qwen3.5-4B-Q4_K_M.gguf"
    feedback = ""
    for attempt in (1, 2):
        try:
            result = deps.qwen_json(directory, f"educational-query-{attempt}",
                "Identify the evidence type of the original title and give one or two distinct short textbook "
                "search phrases for its central explanation. Translate colloquial wording into the standard "
                "technical name where known. Use a different terminology or explanatory perspective in the "
                "second phrase. Do not add narrower topics or assume answers. Geography must be explicit "
                "in the title. Require corroboration only for disputed or consequential empirical claims.",
                {"title": topic, "repair": feedback}, schema, 300, model=model)
            if (result["domain"] not in DOMAINS or result["evidence_type"] not in kinds
                    or not isinstance(result["geography"], str) or type(result["corroborate"]) is not bool
                    or not isinstance(result["queries"], list) or not 1 <= len(result["queries"]) <= 2):
                raise ValueError("Invalid educational search metadata")
            queries = []
            for query in result["queries"]:
                if not isinstance(query, str) or not factual_question(query) or not 2 <= len(norm(query).split()) <= 12:
                    raise ValueError("Invalid educational search phrase")
                if novel_query(query, [set(norm(previous).split()) for previous in queries]):
                    queries.append(query)
            if not queries:
                raise ValueError("Missing educational search phrase")
            concept = classify_concept({"question": topic, "essential": True},
                                       {**result, "queries": queries})
            return {"interpretation": topic, "hypothetical": False, "changed_condition": "",
                    "assumptions": [], "ambiguities": [], "concepts": [concept]}
        except (ValueError, TypeError, KeyError) as error:
            feedback = str(error)
    raise ValueError(f"Educational search planning rejected: {feedback}")


def retrieve(concept, query, topic, tavily, web, deps, report, unavailable):
    rows = []
    use_free = tavily is None
    try:
        hits = tavily.search(query) if tavily is not None else []
        if tavily is not None:
            report("discovery", query=query, count=len(hits))
        hits.sort(key=lambda row: not authoritative(row))
        for hit in hits[:6]:
            url = hit["url"]
            key = "article-v4:" + url
            try:
                extracted = web.cached(key)
                if extracted is None:
                    final, body = web.extract(url)
                    extracted = {"url": final, "discovery_url": url, "text": body}
                    web.save(key, extracted)
                fetched = web.cache[key]["created"]
                rows.append({**hit, **extracted, "provider": "tavily",
                             "retrieval": "independent_https_article",
                             "retrieved_at": timestamp(fetched)})
            except (OSError, ValueError, LookupError, HTTPException) as error:
                report("article_skipped", url=url, reason=type(error).__name__ + ": " + str(error)[:140])
            if len(rows) >= 3:
                break
    except SearchBudgetExhausted as error:
        report("provider_budget_exhausted", provider="tavily", reason=str(error))
        use_free = True
    except SearchStopped:
        raise
    except SearchUnavailable as error:
        report("provider_failed", provider="tavily", reason=str(error))

    if use_free:
        if "free-web" not in unavailable:
            try:
                fallback = web.sources(query, eligible=authoritative) if tavily is None else web.sources(query)
                rows.extend({**row, "provider": "free-web", "retrieval": "independent_https_article"}
                            for row in fallback[:3])
                report("provider_results", provider="free-web", count=len(fallback))
            except (OSError, ValueError, HTTPException, KeyError, TypeError) as failure:
                if getattr(failure, "code", None) in (403, 429, 503):
                    unavailable.add("free-web")
                report("provider_failed", provider="free-web", reason=str(failure)[:150])
    if tavily is None and "wiki-references" not in unavailable:
        try:
            hits = web.reference_hits(query, authoritative)
            fallback = web.sources(query, hits=hits, maximum=2, eligible=authoritative)
            rows.extend({**row, "provider": "wiki-references", "retrieval": "independent_https_article"}
                        for row in fallback)
            report("provider_results", provider="wiki-references", count=len(fallback))
        except (OSError, ValueError, HTTPException, KeyError, TypeError) as failure:
            if getattr(failure, "code", None) in (403, 429, 503):
                unavailable.add("wiki-references")
            report("provider_failed", provider="wiki-references", reason=str(failure)[:150])

    domain = deps.route_research({**concept, "query": query})
    if domain == "general":
        domain = concept["domain"]
    crossref_options = {"matches_per_query": 4} if tavily is None else {}
    providers = [("crossref", lambda: deps.crossref_background([query], candidate_mode=True, **crossref_options))]
    if domain == "health":
        providers.append(("europe-pmc", lambda: deps.literature_fallback([query], candidate_mode=True)))
    elif domain == "earth":
        providers.append(("usgs", lambda: deps.usgs_background(query)))
    if requirements(concept)["quantity"] and "society" in (domain, concept["domain"]):
        providers.insert(0, ("world-bank", lambda: deps.indicator_sources([query], candidate_mode=True, question=concept)))
    for name, fetch in providers:
        if name in unavailable:
            continue
        try:
            batch = fetch()[:4]
            report("provider_results", provider=name, count=len(batch))
            rows.extend({**row, "provider": name,
                         "retrieval": "api_observation" if row.get("observation") else "provider_abstract"}
                        for row in batch)
        except (OSError, KeyError, ValueError, TypeError) as error:
            if getattr(error, "code", None) in (403, 429, 503):
                unavailable.add(name)
            report("provider_failed", provider=name, reason=str(error)[:150])
    return [{"retrieved_at": timestamp(time.time()),
             "source_type": ("structured_statistics" if row.get("observation") else "scholarly_abstract"
                             if row["provider"] in {"crossref", "europe-pmc"} else "institutional_article"),
             **row} for row in rows if authoritative(row)]


def timestamp(epoch):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))


def novel_query(query, used):
    filler = {"the", "a", "and", "of", "how", "why", "study", "article", "research", "data", "overview"}
    terms = set(norm(query).split()) - filler
    return len(terms) >= 2 and all((new := terms - (previous - filler)) and
                                  (len(new) >= 2 or (previous - filler) - terms)
                                  for previous in used)



def propose_claims(concepts, candidates, directory, deps, stage):
    obj = deps.object_schema
    item = obj({
        "id": {"type": "integer"},
        "claim": deps.text_schema(260)
    })
    proposals = {}

    for key, rows in candidates.items():
        numeric = [{"id": row["id"], "claim": observation_claim(row["observation"])}
                   for row in rows if row.get("observation") and observation_matches(concepts[key], row)]
        rows = [row for row in rows if not row.get("observation")]
        valid_ids = {row["id"] for row in rows}
        if not rows:
            proposals[key] = numeric[:3]
            continue

        for attempt, maximum in enumerate((3, 1), 1):
            try:
                result = deps.qwen_json(
                    directory,
                    f"claims-v6-{stage}-{key}-attempt{attempt}",
                    f"Propose at most {maximum} distinct atomic facts "
                    "answering this single research question. "
                    "Choose a supporting candidate id. "
                    "Use a complete, concise sentence well under the character limit. Preserve source conditions. "
                    "Exclude bibliographic citations and unrelated passages. Preserve subject, population, "
                    "geography, dates, denominator, units, numbers "
                    "and qualifications. Exclude unsupported guesses. "
                    "Return an empty array if no evidence directly answers.",
                    {key: {
                        "concept": concepts[key],
                        "candidates": rows
                    }},
                    obj({key: {
                        "type": "array",
                        "items": item,
                        "maxItems": maximum
                    }}),
                    700 if attempt == 1 else 450
                )

                if not isinstance(result, dict) or set(result) != {key}:
                    raise ValueError("Unexpected proposal structure")

                entries = result[key]

                if not isinstance(entries, list) or len(entries) > maximum:
                    raise ValueError("Invalid proposal count")

                for entry in entries:
                    if (
                        not isinstance(entry, dict)
                        or set(entry) != {"id", "claim"}
                        or type(entry["id"]) is not int
                        or entry["id"] not in valid_ids
                        or not isinstance(entry["claim"], str)
                        or not 1 <= len(entry["claim"]) <= 260
                    ):
                        raise ValueError("Invalid claim or source id")

                proposals[key] = [*numeric[:2], *entries][:4]
                print(f"Concept {key}: {len(entries)} proposals", flush=True)
                break

            except ValueError as exc:
                print(f"Concept {key}: invalid output: {exc}", flush=True)
                if attempt == 2:
                    proposals[key] = numeric[:3] or None

    return proposals


def assess(concepts, facts, directory, deps, stage):
    item = deps.object_schema({"answered": {"type": "boolean"}, "why": deps.text_schema(190)})
    return deps.qwen_json(directory, f"coverage-v6-{stage}",
        "For each question assess whether the verified facts jointly answer its precise factual need. "
        "A related but insufficient fact, different geographic group or proxy is not an answer. "
        "A time, distribution, dependency or causal mechanism must be addressed as asked. "
        "If unresolved give the specific missing foundation.",
        {key: {"question": c["question"], "facts": [f["claim"] for f in facts if f["concept_id"] == key]}
         for key, c in concepts.items()}, deps.object_schema(dict.fromkeys(concepts, item)), 720)


def reason_about(brief, facts, directory, deps, *, angle=None):
    if not brief["hypothetical"]:
        return []
    obj = deps.object_schema
    fact_ids = [f["claim_id"] for f in facts]
    assumptions = {f"A{i}": text for i, text in enumerate(brief["assumptions"], 1)}
    item = obj({"fact_ids": {"type": "array", "items": {"enum": fact_ids}, "minItems": 1, "maxItems": 4},
                "assumption_ids": {"type": "array", "items": {"enum": list(assumptions)}, "minItems": 1, "maxItems": 4},
                "inference": deps.text_schema(220), "uncertainty": deps.text_schema(150)})
    result = deps.qwen_json(directory, "scenario-v6",
        "Connect the stated assumptions to verified facts. Return at most four explicitly conditional "
        "inferences with a substantive limit or uncertainty. Explain the causal connection in each inference. "
        "Do not invent times, quantities, guarantees or theories beyond the verified foundations. "
        "These are reasoned hypotheses, not observed facts.",
        {"interpretation": brief["interpretation"], "assumptions": assumptions,
         "selected_angle": angle, "open_ambiguities": brief.get("ambiguities", []),
         "facts": {fact["claim_id"]: fact["claim"] for fact in facts}},
        obj({"consequences": {"type": "array", "items": item, "maxItems": 4}}), 850)
    valid = [c for c in result["consequences"] if set(c["fact_ids"]) <= set(fact_ids)
             and set(c["assumption_ids"]) <= set(assumptions)
             and c["fact_ids"] and c["assumption_ids"]
             and not NUMBER.search(c["inference"]) and not NUMBER.search(c["uncertainty"])
             and re.search(r"\b(?:if|could|might|may|would)\b", c["inference"], re.I)]
    return valid


def archived_candidates(directory):
    """Read captured evidence only. Old approvals and plans are never imported."""
    rows = {}
    files = sorted(directory.glob("research-ranked-v5-*.json"))
    files += sorted(directory.glob("research-candidates-v4-*.json"))
    states = [directory / "research-state-v5.json",
              *sorted(directory.glob("creative-cf1/angle-*/research-state-v6.json")),
              directory / "research-offline-v6/research-state-v6.json"]
    states.extend(directory / folder / "foundations/research-state-v6.json"
                  for folder in ("creative-cf2", "educational-v1"))
    pools = [json.loads(p.read_text()) for p in files]
    pools[:0] = [json.loads(state.read_text()).get("pool", {})
                 for state in states if state.is_file()]
    for pool in pools:
        for candidates in pool.values():
            for row in candidates:
                if {"url", "title", "text", "provider"} <= set(row):
                    key = row["url"]
                    if key not in rows or len(rows[key]["text"]) < len(row["text"]):
                        rows[key] = row
    return list(rows.values())


def select_saved_evidence(concept, rows):
    terms = question_terms(concept["question"] + " " + " ".join(concept["queries"]))
    return sorted((row for row in rows if observation_matches(concept, row)),
                  key=lambda row: len(terms & question_terms(row["title"])), reverse=True)[:24]



def reuse_verified(origin, topic, concepts, facts, coverage):
    if origin is None:
        return
    path = origin / "research-package-v6.json"
    if not path.is_file():
        return
    package = json.loads(path.read_text())
    if (package.get("version") != VERSION or package.get("revision") != REVISION
            or package.get("status") != "verified" or package.get("topic") != topic):
        return
    previous = {f"C{i}": concept for i, concept in enumerate(package["scenario"]["concepts"], 1)}
    for key, concept in concepts.items():
        if coverage.get(key, {}).get("answered"):
            continue
        matches = [prior for prior, detail in previous.items()
                   if all(detail.get(name) == concept.get(name)
                          for name in ("question", "evidence_type", "geography", "corroborate"))
                   and package["coverage"].get(prior, {}).get("answered")]
        if len(matches) != 1:
            continue
        rows = [item for item in package["facts"] if item["concept_id"] == matches[0]
                and item.get("accepted") is True and item.get("nli", {}).get("entailment", 0) >= THRESHOLD]
        if not rows or any(verify_shape(concept, row["source"], row["claim"]) for row in rows):
            continue
        claimed = {norm(item["claim"]) for item in facts if item["concept_id"] != key}
        if any(norm(row["claim"]) in claimed for row in rows):
            continue
        current = {norm(item["claim"]) for item in facts if item["concept_id"] == key}
        for row in rows:
            if norm(row["claim"]) not in current:
                facts.append({**row, "concept_id": key, "claim_id": f"F{len(facts)+1}"})
        coverage[key] = package["coverage"][matches[0]]


def run(topic, directory, deps, prior=(), gaps=None, *, archive=None, story_seed=None,
        cache_first=None, foundations_only=False, educational=False):
    if gaps:
        raise ValueError("A story repair requested unevaluated evidence; return to research review")
    package_path = directory / "research-package-v6.json"
    if package_path.is_file():
        package = json.loads(package_path.read_text())
        if (package.get("version") != VERSION or package.get("revision") != REVISION
                or package.get("topic") != topic or package.get("status") != "verified"
                or package.get("retrieval_mode") != ("archived_only" if archive is not None else "live")
                or bool(package.get("foundations_only")) != foundations_only):
            raise ValueError("Research package identity mismatch")
        return package
    def report(event, **data):
        with (directory / "research-v6.log").open("a") as log:
            log.write(json.dumps({"event": event, **data}, ensure_ascii=False) + "\n")

    # A missing key must stop before expensive model use or cascading fallbacks.
    offline = archive is not None
    tavily = web = None
    if offline or cache_first is not None or educational:
        origin = archive if offline else cache_first
        cached_rows = archived_candidates(origin) if origin is not None else []
        if educational and origin is not None and not offline:
            for sibling in sorted(origin.parent.glob("job-*"), reverse=True):
                request = sibling / "request.json"
                if sibling == origin or not request.is_file():
                    continue
                try:
                    matches = norm(json.loads(request.read_text()).get("topic", "")) == norm(topic)
                except (ValueError, OSError, TypeError):
                    continue
                if matches:
                    cached_rows.extend(archived_candidates(sibling))
            cached_rows = list({(r["url"], norm(r["text"])): r for r in cached_rows}.values())
        if educational:
            report("provider_disabled", provider="tavily", reason="educational recovery uses free providers and caches")
    else:
        tavily = Tavily(deps.write, report)
        tavily._key = credential()
        web = WebDiscovery(directory, report, deps.write)
    brief_path = directory / "research-plan-v6.json"
    brief = json.loads(brief_path.read_text()) if brief_path.is_file() else (
        educational_plan(topic, directory, deps) if educational else
        plan_research(topic, directory, deps, story_seed=story_seed, foundations_only=foundations_only)
        if story_seed or foundations_only else plan_research(topic, directory, deps))
    if brief["interpretation"] != topic:
        raise ValueError("Cached research plan belongs to another title")
    deps.write(brief_path, brief)
    concepts = {f"C{i}": c for i, c in enumerate(brief["concepts"], 1)}
    state_path = directory / "research-state-v6.json"
    state = json.loads(state_path.read_text()) if state_path.is_file() else {}
    pool = state.get("pool", {})
    facts = state.get("facts", [])
    coverage = state.get("coverage", {})
    tried = state.get("tried", {})
    if story_seed or foundations_only:
        reuse_verified(archive if offline else cache_first, topic, concepts, facts, coverage)
        deps.write(state_path, {"pool": pool, "facts": facts, "coverage": coverage, "tried": tried})
    unavailable = set()
    stages = (0,) if offline else (0, 1, 2) if cache_first is not None else (1, 2)
    for stage in stages:
        open_keys = [key for key in concepts if not coverage.get(key, {}).get("answered")]
        if not open_keys or (stage > 0 and cache_first is not None and
                             not any(concepts[key]["essential"] for key in open_keys)):
            break
        if stage > 0 and web is None:
            if not educational:
                tavily = Tavily(deps.write, report)
            web = WebDiscovery(directory, report, deps.write)
        if stage == 2:
            reformulation = deps.qwen_json(directory, "research-reformulate-v6",
                "For only the unresolved concepts write a genuinely different precise search query with "
                "different technical terms. Seek primary or educational evidence for the specific gap.",
                {key: {"question": concepts[key]["question"], "coverage": coverage.get(key),
                       "used": tried.get(key, [])} for key in open_keys},
                deps.object_schema(dict.fromkeys(open_keys, deps.text_schema(80))), 300)
        else:
            reformulation = {}
        for key in open_keys:
            c = concepts[key]
            if stage == 0:
                if cached_rows and not pool.get(key):
                    pool[key] = select_saved_evidence(c, cached_rows)
                continue
            queries = [reformulation[key]] if stage == 2 else c["queries"]
            for query in queries:
                used = [set(norm(q).split()) for q in tried.get(key, [])]
                if not novel_query(query, used):
                    report("duplicate_query", concept=key, query=query)
                    continue
                existing = {row["url"]: row for row in pool.get(key, [])}
                texts = {norm(row["text"]) for row in existing.values()}
                for row in retrieve(c, query, topic, tavily, web, deps, report, unavailable):
                    signature = norm(row["text"])
                    if row["url"] not in existing and signature not in texts:
                        existing[row["url"]] = row
                        texts.add(signature)
                pool[key] = [row for row in existing.values() if observation_matches(c, row)][:32]
                tried.setdefault(key, []).append(query)
                deps.write(state_path, {"pool": pool, "facts": facts, "coverage": coverage, "tried": tried})
                if not educational and stage == 1 and len(existing) >= 3:
                    break
        ranked = deps.research_rank({k: pool.get(k, []) for k in open_keys}, concepts_with_queries(concepts), report, complete_passages=True)
        candidates = {key: rows for key, rows in ranked.items() if rows}
        deps.write(directory / f"research-ranked-v6-{stage}.json", candidates)
        if not candidates:
            continue
        proposed = []
        for key, rows in candidates.items():
            fingerprint = hashlib.sha256(json.dumps(
                [concepts[key], rows], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
            cache = directory / f"proposal-v6-{key}-{fingerprint}.json"
            if cache.is_file():
                entries = json.loads(cache.read_text())
            else:
                entries = propose_claims(concepts, {key: rows}, directory, deps, stage)[key]
                # Successful model output survives a later concept or NLI failure.
                if entries is not None:
                    deps.write(cache, entries)
                else:
                    report("unresolved_proposal", concept=key, reason="both bounded attempts returned invalid JSON")
                    entries = []
            by_id = {row["id"]: row for row in rows}
            for item in entries:
                if item["id"] in by_id:
                    proposed.append({"concept_id": key, "concept": concepts[key],
                                     "source": by_id[item["id"]], "claim": item["claim"]})
                else:
                    report("invalid_source_id", concept=key, id=item["id"])
        signature = hashlib.sha256(json.dumps([SCOPE_VERSION, proposed], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
        verified_path = directory / f"verification-v6-{signature}.json"
        if verified_path.is_file():
            verified = json.loads(verified_path.read_text())
            decisions = verified["decisions"]
            metrics = verified["metrics"]
        else:
            decisions, metrics = verified_proposals(proposed)
            deps.write(verified_path, {"metrics": metrics, "decisions": decisions})
        deps.write(directory / f"research-verification-v6-{stage}.json", {"metrics": metrics, "decisions": decisions})
        existing_claims = {(f["concept_id"], norm(f["claim"]), f["source"]["url"]) for f in facts}
        for decision in decisions:
            key = (decision["concept_id"], norm(decision["claim"]), decision["source"]["url"])
            same_answer = any(f["concept_id"] != decision["concept_id"] and
                              norm(f["claim"]) == norm(decision["claim"]) for f in facts)
            if decision["accepted"] and key not in existing_claims and not same_answer:
                facts.append(dict(decision, claim_id=f"F{len(facts)+1}"))
                existing_claims.add(key)
        deps.write(state_path, {"pool": pool, "facts": facts, "coverage": coverage, "tried": tried})
        ready = {key: concepts[key] for key in open_keys if any(f["concept_id"] == key for f in facts)}
        if ready:
            assessments = assess(ready, facts, directory, deps, stage)
            for key, verdict in assessments.items():
                support = [fact for fact in facts if fact["concept_id"] == key]
                independent = {(urlsplit(f["source"]["url"]).hostname, norm(f["source"]["title"]))
                               for f in support}
                if not support or (concepts[key]["corroborate"] and
                                    (len({host for host, _ in independent}) < 2 or
                                     len({title for _, title in independent}) < 2 or
                                     len({norm(f["source"]["text"]) for f in support}) < 2)):
                    verdict.update(answered=False, why="No verified support or independent corroboration")
            coverage.update(assessments)
        deps.write(state_path, {"pool": pool, "facts": facts, "coverage": coverage, "tried": tried})
    unresolved = {key: {"question": concepts[key]["question"],
                        **coverage.get(key, {"answered": False, "why": "No verified support"})}
                  for key in concepts if not coverage.get(key, {}).get("answered")}
    deps.write(directory / "research-unresolved-v6.json", unresolved)
    required = [key for key in unresolved if concepts[key]["essential"]]
    if required:
        raise UnresolvedEvidence("Essential research foundations unresolved: " +
                                 "; ".join(unresolved[key]["question"] for key in required))
    accepted = [fact for fact in facts if fact["concept_id"] not in unresolved]
    consequences = [] if foundations_only else reason_about(brief, accepted, directory, deps)
    package = {"version": VERSION, "revision": REVISION, "status": "verified", "topic": topic,
               "retrieval_mode": "archived_only" if offline else "live",
               "foundations_only": foundations_only, "scenario": brief, "facts": accepted, "coverage": coverage,
               "conditional_inferences": consequences, "unresolved_optional": unresolved}
    deps.write(package_path, package)
    return package


def concepts_with_queries(concepts):
    return {key: {**c, "query": " ".join(c["queries"])} for key, c in concepts.items()}


def downstream_sources(package):
    sources = []
    for fact in package["facts"]:
        source = fact["source"]
        sources.append({**source, "id": len(sources) + 1, "claim_id": fact["claim_id"],
                        "verified_claim": fact["claim"], "nli": fact["nli"]})
    return sources
