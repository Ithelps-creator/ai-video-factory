"""Optional host-verified free-tier limits, applied in addition to existing UTC caps."""
import json
import os
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import time


def policy():
    path = os.getenv("FACTORY_CLOUD_LIMITS")
    return json.loads(Path(path).read_text()) if path else {}


def enforce(ledger, provider, model, reserve, input_upper, body, *, planning=False):
    config = policy()
    if not config:
        return
    project = config.get("projects", {}).get(provider, {})
    entry = config.get("models", {}).get(model, {})
    now = time.time()
    observed = config.get("observed_epoch", 0)
    if (project.get("verified_free") is not True or entry.get("provider") != provider
            or not observed <= now <= observed + 86400):
        raise ValueError("Current free project and model limits must be verified explicitly")
    if entry.get("output_limit", 0) < (body.get("max_completion_tokens") or
                                      body["generationConfig"]["maxOutputTokens"]):
        raise ValueError("Requested output exceeds model capability")
    rows = [row for day in ledger.values() for row in day.get(provider, {}).get("attempts", [])]
    pacific = ZoneInfo("America/Los_Angeles")
    reset = datetime.fromtimestamp(now, pacific).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    if provider != "gemini":
        reset = now - 86400
    for limits, scoped in ((project, rows), (entry, [r for r in rows if r.get("model") == model])):
        if sum(r.get("time", 0) >= observed for r in scoped) >= limits.get("remaining_requests", 0):
            raise ValueError("Verified project or model remaining-request limit exhausted")
        daily = [r for r in scoped if r.get("time", 0) >= reset]
        minute = [] if planning else [r for r in scoped if r.get("time", 0) > now - 60]
        if len(daily) >= limits.get("rpd", 0) or len(minute) >= limits.get("rpm", 0):
            raise ValueError("Verified project or model request window exhausted")
        used_input = sum(r.get("usage", {}).get("input", r.get("input_upper", r["charged_for_limit"])) for r in minute)
        if used_input + input_upper > limits.get("tpm", 0):
            raise ValueError("Verified project or model input-token window exhausted")
        if "remaining_tokens" in limits:
            used = sum(r["charged_for_limit"] for r in scoped if r.get("time", 0) >= observed)
            if used + reserve > limits["remaining_tokens"]:
                raise ValueError("Verified project or model remaining-token allowance exhausted")


def select_model(role, environment, default):
    config = policy()
    chosen = os.getenv(environment)
    if not config:
        return chosen or default
    eligible = [model for model, spec in config.get("models", {}).items()
                if role in spec.get("verified_roles", []) and
                config.get("projects", {}).get(spec.get("provider"), {}).get("verified_free") is True]
    if chosen:
        if chosen not in eligible:
            raise ValueError(f"Selected model lacks verified free capability for {role}")
        return chosen
    if default in eligible:
        return default
    if not eligible:
        raise ValueError(f"No verified free model for {role}")
    return min(eligible, key=lambda model: (config["models"][model].get("priority", 100), model))
