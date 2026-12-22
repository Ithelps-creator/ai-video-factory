# AI Video Factory — Status Report

**Generated:** 2026-12-21  
**Project:** AI Video Factory (short-studio/)  
**Foundation:** V14 physics engine (seed 277, 2000 rings) — ✅ 7/7 tests pass

## Project Overview

Building an automated video generation factory for physics-based music videos and educational animations. The core physics is confirmed working — V14 baseline with all 7 test suites passing. The machine takes an idea, writes the code, renders frames, generates voiceover, and produces vertical videos.

## Physics Engine (Confirmed Working)

- **Engine:** V14 (`short-studio/simulations/ring-v14/`)
- **Seed:** 277 (only seeded seed in repo)
- **Bodies:** Point particles with radius `pellet=3.5`
- **Collisions:** Analytic quadratic solve (`radial_roots`), no solver library
- **Time step:** 960 Hz fixed (`step_hz=960`), 16 ticks per 60 fps frame
- **Rings:** 2000 concentric rings, `gap_distribution="bands"` (39 bands)
- **Destruction mechanism:** `cross` event (ball through ring centerline inside gap) → `pass` event (ring removed). No scripted removal, no timer, no accumulation.
- **Clutch interlock:** zeroes inward radial feed if it would hit a face/cap
- **Default config:** gravity 1682.48, drag 0, restitution 0.998, `outward_only=true`
- **Test suite:** 7/7 pass in `simulations/ring-v14/`

## Acoustic Model (Muffled / Spacious)

- **"Muffled":** Two double-precision 2-pole low-pass filters (approved: 280 Hz + 550 Hz at gain 0.55), plus gain envelope
- **"Spacious":** `aecho` taps at 45/90/160/250 ms, or diffuse IR via `afir` (0.92 s field, seed 733)
- **The join:** Per-sample 48 kHz blend from actual crossings, shorter attack for short excursions, envelope reverses from current gain (no jump on reversal)
- **Key constraint:** `acoustic_state.observe()` requires `(0, ring) in world.crossings` for "outward gap crossing" — genuine solver proof token, not just ball position outside ring

## Pipeline (High Level)

| Stage | Module | Runs Automatically? |
|---|---|---|
| Script/research/verification | `factory/intelligence.py` | ✅ (after Instagram reader wired) |
| Scene-graph animation (opt-in) | `scenegraph_job.py` | ✅ (with `FACTORY_ANIMATOR=scenegraph`) |
| Materialise episode + editorial | `editorial.py` / `motion_bridge.py` | ✅ (bounded processes) |
| Key-frame stills | `short-studio/images.py` (SD-Turbo MLX) | ✅ (batched 2 shots) |
| Narration + word captions | `short-studio/audio.py` + `factory/narration.py` | ✅ (MLX Qwen3-TTS / chatterbox-turbo, Kokoro fallback) |
| Sync edit | `short-studio/animation/retime.py` | ✅ |
| Render 1080×1920 | Remotion `EditorialShort` + ffmpeg loudnorm | ✅ |
| QC | ffprobe/format check, ebur128 loudness gate, thumbnail + webm | ✅ (then human approval) |

## Key Constraints (from AGENTS.md & repo)

| Constraint | Detail |
|---|---|
| No paid APIs/subscriptions | AGENTS.md:25 explicitly |
| Keep overnight paused | AGENTS.md:31 |
| No batch production/publishing automation | AGENTS.md:405 |
| No publishing externally | AGENTS.md:404 |
| Instagram professional account + Facebook Page required | PDF:237-239 |
| AI label mandatory for realistic audio/video | PDF:969-975; Instagram ToS |
| 100 posts/24h max | Instagram rate limit |
| Manual approval before any post | PDF:131-132 |
| Watermarked reels deprioritized | PDF:174-177 |
| No arbitrary filesystem paths over HTTP | server.py:213 |

## 7 Reels Analyzed (from DMs)

| Reel | Author | Likes | Comments | Duration | Audio | Key Note |
|---|---|---|---|---|---|---|
| `DhIW5N_KHn6` | segmentzerostories | 959 | 2,424 | 28.6s | Original audio | **Benchmark:** "Claude Code built every frame in my own 3D engine… 72M views in 8 wks, 700+ paying buyers (Gumroad)" |
| `DgxN7glRZpK` | sandeshyaar | 12K | (said 11K) | 41.6s | DensoMusic•Inspire The World | Antigravity hype reel |
| `DfWuPg8p5Ho` | alok.ai_ | 43K | 34K | 40.87s | Original audio | Funnel: "Comment STUDIO → Telegram" |
| `Dg5xBD3tONJ` | relatando__historias | 1,924 | 778 | 38.31s | Original audio | `#claude #ia #guerra #threejs` — three.js war animation |
| `DhIzn_3h3W9` | markshowsai | 29 | 9 | 23.94s | Original audio | Small/underperforming |
| `DhIFXsWo00j` | canwe.ai | — | — | 49.27s | Original audio | "Google Antigravity + 4 free tools, no timeline" |
| `Dgm44UEPAA3` | harshilrekhi | 12K | 39K | 126s | Original audio | `"Claude ne 1 din mein 1.6 lakh views laye. 0 edits by me."` |

**Key pattern:** 4 of 7 reels use `Comment <WORD> → DM` funnel — verbatim step 4 of the PDF's caption prompt (`"Comment {{WORD}} and I'll send you {{WHAT YOU GIVE}}"`).

## Repo State

- **309 tracked files**, single commit `a9ea6de "Initial AI Video Factory development handoff"`
- **`.gitignore`** excludes `*.mp4 *.mov *.mp3 *.wav`, `*.onnx *.safetensors *.pt *.pth`, `short-studio/factory/physics-data/`, `short-studio/factory/generation.lock`
- **Project context files absent:** `PROJECT_CONTEXT.md`, `DEVELOPMENT_PROGRESS.md`, `PROJECT_STATE.md`, `PRO_IMPLEMENTATION.md`, `REFERENCE_ANALYSIS.md`, `overnight_prompt.md` — all listed in `AGENTS.md:11-13` as required but missing
- **Test suite:** V14: 7/7 pass. Physics studio: 12/12 pass. Full 35-test suite: 23 passed, 1 failed, 4 errors (4 from missing `ffmpeg`, now installed), 1 skip (`test_local_music_samples` — "No local music", consistent with `AI_HANDOFF.md:43`)
- **Missing deps:** Model weights (MLX/Torch not in repo), music fixture files (absent per `.gitignore`), project context files

## What's Ready

- V14 physics engine: ✅ proven, 7/7 tests pass
- Acoustic model: ✅ defined (muffled = low-pass + gain 0.55; spacious = aecho taps or diffuse IR; blend from actual crossings)
- Pipeline stages: ✅ mapped, all run automatically within the factory
- Submission constraints: ✅ documented (Instagram professional account, AI label, manual approval, no paid APIs, keep overnight paused)

## What's Missing (to Run Everything)

- Model weights (MLX/Torch) — not in repo, need separate download
- Music fixture files — absent per `.gitignore`
- Project context files (`PROJECT_CONTEXT.md`, etc.) — listed in `AGENTS.md:11-13` as required but missing
- Instagram API keys / professional account — not in repo

## Next Steps (Chosen Order)

1. **Solidify the physics** — V14 is confirmed. Explore `ring-directed/` solvers or `factory/physics_studio/directed.py` if interested in inverse design from target times.
2. **Understand submission constraints** — read `short-studio/tools/factory_publisher/` for YouTube/Instagram paths; acknowledge the explicit terms (no paid APIs, manual approval, AI label, keep overnight paused).
3. **Fill project context gaps** — create `PROJECT_CONTEXT.md`, `DEVELOPMENT_PROGRESS.md`, `PROJECT_STATE.md` as `AGENTS.md:11-13` directs; checkpoint with `tools/checkpoint.py` before and after edits.
4. **Only then consider publishing** — the repo's own terms say "do not publish externally," "keep overnight paused," and "do not introduce batch production or publishing automation."

---

**Status:** Physics engine confirmed. Acoustic model defined. Pipeline mapped. Submission terms acknowledged. Ready to proceed with chosen next step.

