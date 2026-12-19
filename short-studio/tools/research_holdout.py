"""Measure the pinned NLI model and the full verification gate on held-out pairs."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "factory"))
from research_engine import nli, verify_shape
from research_nli import THRESHOLD


def main():
    cases = json.loads((ROOT / "animation/research-nli-holdout.json").read_text())
    output = nli([{"passage": case["source"]["text"], "claim": case["claim"]} for case in cases])
    print(json.dumps({k: v for k, v in output.items() if k != "scores"}))
    raw_fp = raw_fn = gated_fp = gated_fn = 0
    for case, score in zip(cases, output["scores"], strict=True):
        accepted = score.get("entailment", 0) >= THRESHOLD
        reason = verify_shape(case["concept"], case["source"], case["claim"])
        gated = accepted and not reason
        expected = case["expected"]
        raw_fp += accepted and not expected
        raw_fn += not accepted and expected
        gated_fp += gated and not expected
        gated_fn += not gated and expected
        print(json.dumps({"case": case["name"], "expected": expected, "scores": score,
                          "accepted": gated, "deterministic_rejection": reason}))
    print(json.dumps({"count": len(cases), "raw_false_accepts": raw_fp, "raw_false_rejects": raw_fn,
                      "gated_false_accepts": gated_fp, "gated_false_rejects": gated_fn}))
    return int(bool(gated_fp or gated_fn))


if __name__ == "__main__":
    sys.exit(main())
