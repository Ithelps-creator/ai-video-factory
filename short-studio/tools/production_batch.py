"""Estimate or resume an explicitly approved sequential zero-search batch."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "factory"))
from cloud_intelligence import CloudError, NoRedirect, encode, generation_body, keychain, request_budget, model_route
from cloud_policy import enforce, policy
from scene_director import visual_model
from scenegraph_job import COMBINED_STAGE, COMBINED_GUIDE, combined_inputs, combined_maximum
from educational_acceptance import run, server

CATALOGS = {
    "gemini": "https://generativelanguage.googleapis.com/v1beta/models?pageSize=100",
    "groq": "https://api.groq.com/openai/v1/models",
}
LEDGER = ROOT / ".scratch/cloud-intelligence-v1"


def inventory():
    for provider, url in CATALOGS.items():
        try:
            key = keychain(provider)
        except CloudError as error:
            print(error)
            continue
        headers = {"x-goog-api-key": key} if provider == "gemini" else {"Authorization": "Bearer " + key}
        headers["User-Agent"] = "AI-Video-Factory/1.0"
        try:
            with build_opener(NoRedirect()).open(Request(url, headers=headers), timeout=15) as response:
                body = json.load(response)
        except HTTPError as error:
            error.close()
            print(f"{provider} catalog unavailable (HTTP {error.code})")
            continue
        except OSError as error:
            print(f"{provider} catalog unavailable ({type(error).__name__})")
            continue
        for model in body.get("models", body.get("data", [])):
            print(provider, model.get("name", model.get("id")), model.get("supportedGenerationMethods"),
                  model.get("inputTokenLimit"), model.get("outputTokenLimit"))
        if body.get("nextPageToken"):
            print(f"{provider}: first page only")
    print("Catalog access does not verify free entitlement, structured output, or quotas.")


def budget(titles, manifest):
    ledger = json.loads((LEDGER / "usage.json").read_text())
    model = visual_model()
    maximum = combined_maximum(model)
    provider = model_route(model)
    day = time.strftime("%Y-%m-%d", time.gmtime())
    rows = ledger.setdefault(day, {}).setdefault(provider, {}).setdefault("attempts", [])
    limits_ok = bool(policy())
    viable = 0
    for index, title in enumerate(titles, 1):
        saved = manifest.get(title)
        job = server.JOBS / saved if isinstance(saved, str) and server.ID.fullmatch(saved) else None
        if job and (job / "plan.json").is_file() and (job / "scenegraph-approved.json").is_file():
            print(f"{index:2} cached job · {title}")
            viable += 1
            continue
        data, schema = combined_inputs(server.settings({"topic": title}))
        prompt, body, _ = generation_body(model, COMBINED_STAGE, COMBINED_GUIDE, data, schema, maximum,
                                           native_schema=True)
        req, tok, reserve = request_budget(provider, prompt, maximum)
        identity = hashlib.sha256(encode([model, body]).encode()).hexdigest()
        if (LEDGER / f"{identity}.json").is_file():
            print(f"{index:2} response cache · {title}")
            viable += 1
            continue
        allowed = len(rows) < req and sum(x["charged_for_limit"] for x in rows) + reserve <= tok
        why = "local ceiling"
        if allowed and limits_ok:
            try:
                enforce(ledger, provider, model, reserve, len(prompt.encode()), body, planning=True)
            except ValueError as error:
                allowed, why = False, str(error)
        print(f"{index:2} one combined {provider} request · reserve {reserve:,} · {title}"
              + ("" if allowed else f" [held: {why}]"))
        if allowed:
            rows.append({"projection": True, "time": time.time(), "model": model,
                         "charged_for_limit": reserve, "input_upper": len(prompt.encode())})
            viable += 1
    print(f"Conservative local projection: {viable}/{len(titles)}. "
          f"Free project limits {'checked against local evidence' if limits_ok else 'UNVERIFIED; live batch blocked'}. "
          "No other generation stage uses an API in this mode.")
    return viable, limits_ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("catalog", "budget", "one", "recover-one", "run"))
    parser.add_argument("--titles", type=Path, default=ROOT/"tools/production_titles.txt")
    parser.add_argument("--job", help="Existing failed job ID for recover-one")
    parser.add_argument("--alternative", help="Explicit verified model for one authorized recovery after HTTP 503")
    args = parser.parse_args()
    if args.alternative and args.mode != "recover-one":
        parser.error("--alternative requires recover-one")
    if args.mode == "catalog":
        inventory()
        return 0
    titles = [line.strip() for line in args.titles.read_text().splitlines() if line.strip()]
    if len(titles) != 10 or len({x.casefold() for x in titles}) != 10:
        parser.error("Use exactly ten distinct titles")
    manifest_path = ROOT / ".scratch/combined-production-batch-v1.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.is_file() else {}
    if args.mode == "recover-one":
        if not args.job or not server.ID.fullmatch(args.job):
            parser.error("Select the exact recorded failed job using --job")
        selected = [title for title in titles if manifest.get(title) == args.job]
        if len(selected) != 1:
            parser.error("Failed job is not in this batch manifest")
        job = server.JOBS / args.job
        if not (job / "scenegraph/offline-recovery.json").is_file():
            parser.error("Missing offline recovery report; do not submit another request")
        if server.file_json(job / "state.json").get("status") not in {"error", "complete"}:
            parser.error("The selected job is still active or lacks a recorded failure")
        if args.alternative:
            prior = ROOT / ".scratch" / f"recovery-structured-v3-{args.job}.once"
            if not prior.is_file():
                parser.error("Alternative recovery requires a prior structured attempt")
            os.environ["FACTORY_VISUAL_MODEL"] = args.alternative
            model = visual_model()
            ledger = json.loads((LEDGER / "usage.json").read_text())
            unavailable = [row for day in ledger.values()
                           for provider in day.values() for row in provider.get("attempts", [])
                           if row.get("stage") == COMBINED_STAGE and row.get("status") == "http_503"
                           and row["time"] >= int(prior.stat().st_mtime)]
            if not unavailable or any(row.get("model") == model for row in unavailable):
                parser.error("Select a different verified model after the recorded provider outage")
    else:
        selected = titles
    usable, verified = budget(selected, manifest)
    if args.mode == "budget":
        return 0
    if not verified or usable == 0:
        parser.error("No capacity under a verified free-tier profile; no generation was started")
    import subprocess
    guard = ROOT.parent / "blackhole-short" / "watch.py"
    if subprocess.run([sys.executable, str(guard), "/usr/bin/true"]).returncode:
        parser.error("Factory watchdog preflight failed; no generation was started")
    os.environ.update(FACTORY_ANIMATOR="scenegraph", FACTORY_INTELLIGENCE="production",
                      FACTORY_COMBINED_SCENEGRAPH="1", FACTORY_TAVILY_MAX_REQUESTS="0")
    lock = ROOT / ".scratch/educational-acceptance.lock"
    with lock.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.mode == "one":
            os.environ["FACTORY_SINGLE_GENERATION_MARKER"] = str(ROOT / ".scratch/recovery-single-generation")
            return run(titles[:1], manifest_path, False)
        if args.mode == "recover-one":
            marker = ("recovery-alternative" if args.alternative else "recovery-structured-v3")
            marker = ROOT / ".scratch" / f"{marker}-{args.job}.once"
            os.environ["FACTORY_SINGLE_GENERATION_MARKER"] = str(marker)
            try:
                return run(selected, manifest_path, False)
            finally:
                for diagnostic in sorted((job / "scenegraph").glob("*.json")):
                    print(f"Artifact: {diagnostic}")
                print(f"Worker log: {job / 'run.log'}")
        status = 0
        for title in titles:
            try:
                status |= run([title], manifest_path, False)
            except (ValueError, RuntimeError, OSError) as error:
                print(f"HELD {title}: {error}", flush=True)
                status = 1
        return status


if __name__ == "__main__":
    sys.exit(main())
