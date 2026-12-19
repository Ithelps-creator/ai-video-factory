"""Generate one image at a time with SD-Turbo and Apple's MLX example runtime."""
import gc
import json
import os
import sys
from pathlib import Path

import mlx.core as mx
import mlx.nn as nn
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent

sys.path.insert(0, str(ROOT.parent / "wan-test/stable_diffusion"))
from stable_diffusion import StableDiffusion, model_io
from stable_diffusion.sampler import SimpleEulerAncestralSampler

MODEL = "stabilityai/sd-turbo"

def main():
    episode = json.loads(Path(sys.argv[1]).read_text())
    public = ROOT.parent / "remotion-project/public" / episode["slug"] / "stills"
    public.mkdir(parents=True, exist_ok=True)
    selected = set(sys.argv[2:])
    shots = {shot["id"]: shot for shot in episode["shots"] if not selected or shot["id"] in selected}
    if not shots or selected - shots.keys():
        raise ValueError("Unknown shot selection")
    local = ROOT.parent / "blackhole-short/models/sd-turbo"
    model_io._MODELS[MODEL] = {
        key: value.replace(".safetensors", ".fp16.safetensors")
        for key, value in model_io._MODELS[model_io._DEFAULT_MODEL].items()
    }
    # Apple's example expects per-block transformer depths, while SD-Turbo
    # publishes one depth shared by every resolution block.
    unet_config = json.loads((local / "unet/config.json").read_text())
    depth = unet_config["transformer_layers_per_block"]
    if isinstance(depth, int):
        unet_config["transformer_layers_per_block"] = [depth] * len(unet_config["block_out_channels"])
    adapted_config = ROOT / "unet.mlx.json"
    adapted_config.write_text(json.dumps(unet_config))

    def local_weight(repo, asset):
        if repo != MODEL or not (local / asset).is_file():
            raise FileNotFoundError(f"Missing local model asset {repo}/{asset}")
        return str(adapted_config if asset == "unet/config.json" else local / asset)

    model_io.hf_hub_download = local_weight
    mx.set_cache_limit(64 * 1024**2)
    print("Text conditioning", flush=True)
    sd = StableDiffusion.__new__(StableDiffusion)
    sd.dtype = mx.float16
    sd.sampler = SimpleEulerAncestralSampler(model_io.load_diffusion_config(MODEL))
    sd.tokenizer = model_io.load_tokenizer(MODEL)
    sd.text_encoder = model_io.load_text_encoder(MODEL, float16=True)
    conditions = {}
    for name in shots:
        shot = shots[name]
        prompt = shot["prompt"] if shot.get("rawPrompt") else shot["prompt"] + ", " + episode["visualStyle"]
        tokens = sd.tokenizer.tokenize(prompt)
        context_limit = sd.text_encoder.position_embedding.weight.shape[0]
        if len(tokens) > context_limit:
            tokens = [*tokens[:context_limit-1], tokens[-1]]
        conditions[name] = sd.text_encoder(mx.array([tokens])).last_hidden_state
        mx.eval(conditions[name])
    del sd.text_encoder
    gc.collect()
    mx.clear_cache()

    print("Denoising", flush=True)
    sd.unet = model_io.load_unet(MODEL, float16=True)
    if not os.getenv("SHORT_FP16_UNET"):
        nn.quantize(sd.unet, group_size=32, bits=8)
    latents = {}
    # The sampler indexes sigma with a leading zero, while the model uses 0–999.
    # The Turbo model is distilled for a single trailing step without CFG.
    t = mx.array(sd.sampler.max_time, dtype=mx.float32)
    for name in shots:
        mx.random.seed(shots[name]["seed"])
        noise = sd.sampler.sample_prior((1, 80, 56, 4), dtype=sd.dtype)
        predicted = sd.unet(noise, (t-1).reshape(1), encoder_x=conditions[name])
        latents[name] = sd.sampler.step(predicted, noise, t, mx.array(0, dtype=mx.float32))
        mx.eval(latents[name])
        del predicted, noise
        print(f"{name}: latent ready, MLX peak {mx.get_peak_memory()/1024**3:.2f} GiB", flush=True)
    del sd.unet
    gc.collect()
    mx.clear_cache()

    print("VAE decoding", flush=True)
    sd.autoencoder = model_io.load_autoencoder(MODEL, float16=not os.getenv("SHORT_FP32_VAE"))
    for name in shots:
        decoded = sd.decode(latents[name])[0]
        if not mx.all(mx.isfinite(decoded)).item():
            raise RuntimeError(f"Non-finite VAE output for {name}")
        pixels = (mx.clip(decoded, 0, 1) * 255).astype(mx.uint8)
        result = np.array(pixels)
        if grade := shots[name].get("shadowGrade"):
            cx, cy, rx, ry, floor = grade
            height, width = result.shape[:2]
            y, x = np.ogrid[:height, :width]
            orbit = np.hypot((x/width-cx)/rx, (y/height-cy)/ry)
            blend = np.clip((orbit-.70)/.30, 0, 1)
            gain = floor + (1-floor)*blend**2*(3-2*blend)
            result = np.rint(result*gain[...,None]).astype(np.uint8)
        Image.fromarray(result).save(public / f"{name}.webp", quality=94)
        print(f"{name}: {pixels.shape}, MLX peak {mx.get_peak_memory()/1024**3:.2f} GiB", flush=True)


if __name__ == "__main__":
    main()
