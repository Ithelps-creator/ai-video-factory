"""Replay one existing hybrid job without network, credentials or media generation."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "factory"))
import cloud_intelligence
import hybrid_story
import intelligence
import research_tavily
import research_web


def blocked(*args, **kwargs):
    raise AssertionError("Network and credentials are disabled during offline preflight")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", type=Path)
    args = parser.parse_args()
    job = args.job.resolve()
    work = job / "hybrid-v1"
    os.environ.update(FACTORY_INTELLIGENCE="hybrid", FACTORY_GROQ_DAILY_REQUESTS="0",
                      FACTORY_GEMINI_DAILY_REQUESTS="0", FACTORY_TAVILY_MAX_REQUESTS="0")
    cloud_intelligence.build_opener = cloud_intelligence.keychain = blocked
    research_tavily.build_opener = research_tavily.credential = blocked
    research_web.urlopen = research_web.fetch_page = intelligence.read_url = blocked
    settings = hybrid_story.story.load(job / "request.json")
    try:
        plan, sources = hybrid_story.run(settings, job, intelligence)
    except cloud_intelligence.CloudCacheMiss as error:
        print(f"BLOCKED: {error}", flush=True)
        request = work / "editorial-repair-request.json"
        if error.stage == "targeted editorial repair" and request.is_file():
            payload = hybrid_story.story.load(request)
            _, _, wire = cloud_intelligence.generation_body(
                payload["model"], payload["stage"], payload["instruction"], payload["data"],
                payload["schema"], payload["max_output_tokens"])
            print(f"Validated request construction: {len(wire)} bytes")
            print(json.dumps(payload["data"]["issues"], indent=2, ensure_ascii=False))
            print(f"Unsent repair payload: {request}")
        return 1
    coverage = hybrid_story.production_preflight(plan, settings, sources, intelligence, work)
    print(f"PASS: cached story and production preflight, {len(coverage['animated'])} animated scenes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
