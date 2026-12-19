"""Deterministic evidence constraints, independent of ranking and model verdicts."""
from decimal import Decimal, InvalidOperation
import re


ENTITY = {
    "human": r"human\w*|people|men|women|patients?|workers?|households?|labor markets?",
    "plant": r"plants?|monocots?|angiosperms?|anthers?|seedlings?|botanical|blossoms?|crops?",
    "animal": r"animals?|mice|mouse|rats?|zebrafish|insects?|birds?|bees?|mammals?",
}
QUANTITY = re.compile(r"\b(?:how many|how much|what (?:percentage|proportion|share|fraction|rate)|distribution|"
                      r"percentage|proportion|fraction|number of|how (?:fast|long|often)|measured trend)\b", re.I)
RATIO = re.compile(r"\b(?:percentage|proportion|fraction|share|rate|ratio|distribution)\b|%", re.I)
NUMBER = re.compile(r"(?<!\w)\d+(?:[,.]\d+)*(?:e[+-]?\d+)?", re.I)
YEAR = re.compile(r"\b(?:18|19|20)\d{2}\b")
UNIT = re.compile(r"%|\b(?:percent|per cent|people|persons|workers|inhabitants|met(?:er|re)s?|"
                  r"kilomet(?:er|re)s?|seconds?|hours?|days?|degrees?|celsius|kelvin|"
                  r"pascal\w*|lit(?:er|re)s?|grams?|tons?|tonnes?|joules?|watts?|"
                  r"kilograms?|million|billion|dollars?|euros?)\b", re.I)
DEPENDENCY = re.compile(r"\b(?:depend\w*|reli(?:es|ed|ance)|rely|requires?|accounts? for|"
                        r"makes? up|constitut\w*|employ\w*|work(?:s|ed)? in|"
                        r"contribut\w*|participat\w*|driv\w*|suppl\w*|raises?|increas\w*|improv\w*|enabl\w*|support\w*)\b", re.I)
TOPIC_ONLY = re.compile(r"^(?:abstract\s+)?(?:this|the|our)\s+(?:paper|article|study|report|review)\s+"
                        r"(?:is concerned with|examines?|investigates?|explores?|focuses on|aims? to|"
                        r"presents? (?:a study|an analysis|a review))\b", re.I)
RESULT = re.compile(r"\b(?:results? show|found that|we found|increased|decreased|revealed|"
                    r"conclud\w*|identified|observed|estimated)\b", re.I)
GLOBAL = re.compile(r"\b(?:global(?:ly)?|world(?:wide)?|international aggregate)\b", re.I)


def words_match(text, pattern):
    return bool(re.search(r"\b(?:" + pattern + r")\b", text, re.I))


def requirements(question):
    text = question["question"]
    return {
        "entity": next((label for label, pattern in ENTITY.items() if words_match(text, pattern)), None),
        "quantity": bool(QUANTITY.search(text) or question.get("evidence_type") in {"count", "proportion", "comparison", "measurement"}),
        "ratio": bool(RATIO.search(text) or question.get("evidence_type") == "proportion"),
        "dependency": bool(re.search(r"\b(?:depends?|dependen\w*|relies|reliance|rely)\b", text, re.I)),
        "geo": (
            "global" if GLOBAL.search(text)
            else question.get("geography", "").strip()
            if question.get("geography", "").strip()
            and re.search(
                r"\b" + re.escape(question["geography"].strip()) + r"\b",
                text, re.I
            )
            else ""
        ),
        "comparison": question.get("evidence_type") == "comparison",
    }


def rejection(question, row, passage):
    """Screen the actual selected passage. A clear failure cannot be overruled."""
    req = requirements(question)
    title = row["title"]
    context = f"{title}. {passage}"
    if req["entity"]:
        entities = {label for label, pattern in ENTITY.items() if words_match(context, pattern)}
        title_entities = {label for label, pattern in ENTITY.items() if words_match(title, pattern)}
        if title_entities and req["entity"] not in entities:
            return "subject-identity: evidence describes a different organism or population"
        if req["entity"] == "human" and words_match(title, ENTITY["plant"]) and not words_match(title, ENTITY["human"]):
            return "subject-identity: source title identifies a plant study"
    if TOPIC_ONLY.match(passage) and not RESULT.search(passage):
        return "relationship: passage describes the study topic and supplies no finding"
    if (
        req["dependency"]
        and re.search(
            r"\b(?:labor|labour|employment|workforce|workers?|economic|economy|industry|industries)\b",
            question["question"], re.I
        )
        and not DEPENDENCY.search(passage)
    ):
        return "relationship: passage supplies no employment, contribution or dependency finding"
    observation = row.get("observation")
    if observation:
        if passage != observation_text(observation):
            return "provenance: API observation must use the canonical data statement"
        if req["geo"] == "global" and observation["geography_code"] != "WLD":
            return "geography: observation is not a world aggregate"
        if req["geo"] not in ("", "global") and req["geo"].casefold() != observation["geography"].casefold():
            return "geography: scope differs from the question"
        if req["ratio"] and (observation["unit"] not in {"%", "percentage points"} or not observation.get("denominator")):
            return "evidence-type: proportion needs a denominator and a percent observation"
        if req["comparison"] and not observation.get("calculation"):
            return "evidence-type: comparison requires matched observations and a calculation"
    else:
        if req["geo"] == "global" and not GLOBAL.search(passage):
            return "geography: selected passage does not establish global scope"
        if req["geo"] not in ("", "global") and not re.search(r"\b"+re.escape(req["geo"])+r"\b", context, re.I):
            return "geography: selected evidence does not establish the requested scope"
        if req["quantity"]:
            measure = YEAR.sub("", passage)
            if not NUMBER.search(measure) or not UNIT.search(measure):
                return "evidence-type: quantitative answer needs a measured number and unit"
            if req["ratio"] and (not re.search(r"%|\bpercent\b", measure, re.I)
                    or not re.search(r"\b(?:of|among|per|out of)\b", measure, re.I)):
                return "evidence-type: proportion needs a stated reference population"
            if req["ratio"] and req["entity"] == "human" and not YEAR.search(passage):
                return "evidence-type: demographic proportion needs a reference year"
            if req["comparison"] and len(NUMBER.findall(measure)) < 2:
                return "evidence-type: comparison needs both observed values"
    return None


def decimal(value):
    try:
        result = Decimal(str(value))
        return result if result.is_finite() else None
    except (InvalidOperation, ValueError):
        return None


def observation_text(row):
    value = format(Decimal(row["value"]), "f")
    unit = row["unit"]
    denominator = f"; denominator: {row['denominator']}" if row.get("denominator") else ""
    if calculation := row.get("calculation"):
        return (f"{row['geography']}: {row['measure']} changed by {value} {unit} "
                f"from {calculation['from_year']} to {calculation['to_year']}{denominator}.")
    return f"{row['geography']}, {row['year']}: {row['measure']} = {value} {unit}{denominator}."


def changes(first, last):
    metadata = ("indicator", "geography_code", "unit", "denominator")
    if (first["year"] >= last["year"] or first["unit"] not in {"%", "people"}
            or any(first.get(key) != last.get(key) for key in metadata)):
        return None
    delta = Decimal(last["value"]) - Decimal(first["value"])
    return {**last, "value": str(delta), "unit": "percentage points" if last["unit"] == "%" else last["unit"],
            "calculation": {"method": "later minus earlier", "from_year": first["year"], "to_year": last["year"],
                            "inputs": [first, last]}}
