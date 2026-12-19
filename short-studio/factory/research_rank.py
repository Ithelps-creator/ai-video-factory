"""CPU-only optional ranker using the existing MiniLM snapshot."""
import json
import os
from pathlib import Path
import resource
import sys


def main():
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    # The TTS environment supplies compatible Transformers. The base distribution
    # supplies CPU Torch when it is absent from that environment.
    import importlib.util
    if importlib.util.find_spec("torch") is None:
        sys.path.append(str(Path(sys.base_prefix) / "lib" /
                            f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages"))
    import torch
    from transformers import AutoModel, AutoTokenizer

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    root = Path.home() / ".cache/huggingface/hub/models--sentence-transformers--all-MiniLM-L6-v2"
    snapshot = root / "snapshots" / (root / "refs/main").read_text().strip()
    if not (snapshot / "model.safetensors").is_file():
        raise FileNotFoundError("MiniLM weights are not cached")
    tokenizer = AutoTokenizer.from_pretrained(snapshot, local_files_only=True)
    model = AutoModel.from_pretrained(snapshot, local_files_only=True).eval()
    groups = json.load(sys.stdin)
    ranking = {}
    with torch.inference_mode():
        for key, texts in groups.items():
            tokens = tokenizer(texts, padding=True, truncation=True, max_length=192, return_tensors="pt")
            mask = tokens["attention_mask"].unsqueeze(-1)
            vectors = (model(**tokens).last_hidden_state * mask).sum(1) / mask.sum(1).clamp(min=1)
            vectors = torch.nn.functional.normalize(vectors, dim=1)
            ranking[key] = (vectors[1:] @ vectors[0]).tolist()
    print(json.dumps({"scores": ranking, "peakRssBytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}))


if __name__ == "__main__":
    main()
