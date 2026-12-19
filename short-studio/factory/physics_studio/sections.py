"""Versioned acoustic arrangement on the selected song's relative clock."""
from .engines import number
from .reverb import validate


def validate_sections(raw):
    if not isinstance(raw, list) or len(raw) > 512:
        raise ValueError("Invalid acoustic arrangement.")
    end = 0
    result = []
    for part in raw:
        if not isinstance(part, dict) or set(part) != {"end", "effect", "reverb"}:
            raise ValueError("Invalid acoustic section.")
        end = number(part["end"], end+.019999, 7200)
        if part["effect"] not in {"muffled", "spacious"}:
            raise ValueError("Choose muffled or spacious.")
        result.append(dict(end=end, effect=part["effect"],
                           reverb=validate(part["reverb"]) if part["effect"] == "spacious" else None))
    return result


def transitions(project):
    state = "muffled"
    start = 0
    result = []
    for part in project["sections"]:
        if state != part["effect"]:
            result.append(dict(time=project["start"]+start,
                               kind="outward" if part["effect"] == "spacious" else "inward",
                               priority=1, tolerance=.15))
        state = part["effect"]
        start = part["end"]
    return result


def sync_revision(project):
    from .storage import digest
    return digest([project.get(key) for key in ("engine_version", "asset", "start", "end", "tail",
                  "fps", "markers", "allow_offset_search")] + [transitions(project)])
