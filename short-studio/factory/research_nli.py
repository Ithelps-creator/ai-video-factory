"""Offline, pinned CPU entailment worker. Input is a JSON array on stdin."""
import json
import os
from pathlib import Path
import resource
import sys
import time

REVISION = "fa2804872c3b4bd748f38c0185cc85775361e735"
THRESHOLD = .90


def main():
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    start = time.monotonic()
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    snapshot = (Path.home() / ".cache/huggingface/hub/models--cross-encoder--nli-deberta-v3-small"
                / "snapshots" / REVISION)
    if not (snapshot / "model.safetensors").is_file():
        raise ValueError("Pinned NLI snapshot is unavailable offline")
    pairs = json.load(sys.stdin)
    if not isinstance(pairs, list) or len(pairs) > 48:
        raise ValueError("NLI worker accepts at most 48 pairs")
    tokenizer = AutoTokenizer.from_pretrained(snapshot, local_files_only=True, trust_remote_code=False)
    model = AutoModelForSequenceClassification.from_pretrained(
        snapshot, local_files_only=True, use_safetensors=True, trust_remote_code=False).cpu().eval()
    labels = {i: label.casefold() for i, label in model.config.id2label.items()}
    if set(labels.values()) != {"entailment", "neutral", "contradiction"}:
        raise ValueError("Unexpected NLI labels")
    outputs = [None] * len(pairs)
    encoded = []
    for i, pair in enumerate(pairs):
        premise, claim = pair["passage"], pair["claim"]
        if len(premise) > 8000 or len(claim) > 750:
            outputs[i] = {"reason": "input exceeds bounded text size"}
            continue
        tokens = tokenizer(premise, claim, truncation=False, verbose=False)
        if len(tokens["input_ids"]) > 512:
            outputs[i] = {"reason": "pair exceeds token limit without truncation"}
            continue
        encoded.append((i, tokens))
    loaded = time.monotonic()
    with torch.inference_mode():
        for at in range(0, len(encoded), 4):
            batch = encoded[at:at+4]
            tensors = tokenizer.pad([tokens for _, tokens in batch], return_tensors="pt")
            rows = model(**tensors).logits.softmax(dim=-1).tolist()
            for (index, _), probabilities in zip(batch, rows, strict=True):
                outputs[index] = {labels[i]: score for i, score in enumerate(probabilities)}
    print(json.dumps({"revision": REVISION, "scores": outputs,
                      "inference_seconds": round(time.monotonic() - loaded, 3),
                      "runtime_seconds": round(time.monotonic() - start, 3),
                      "peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}))


if __name__ == "__main__":
    main()
