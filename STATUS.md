# AI Video Factory — Phase P0 Execution Report

**Date:** 2026-12-22  
**Repository:** https://github.com/Ithelps-creator/ai-video-factory  
**Branch:** `main`  
**Commit:** `4963fd532324fc66b45f94bdd41ebee8b913ccf6` (HEAD after merge of origin/main)  
**Plan revision:** 2 (plan.md) · Vision: vision.md (protected, not edited)  
**Status:** P0 COMPLETE — baseline verified, architecture audited. P1 not started.

---

## 1. Executive Summary

Phase P0 (baseline verification and architectural audit) is complete. The protected V14 physics engine is confirmed working: **7/7 tests pass** on this machine (Apple Silicon, Python 3.13.15, ffmpeg 9.1 installed). The Physics Studio suite is **29 test methods, 23 pass / 1 fail / 4 error / 1 skip** — the failure and errors are all **known, documented algorithm or missing-fixture limitations**, not new regressions. The V14 physics engine (`simulations/ring-v14`) is the validated reference baseline per vision.md §2.1.

The repository has been synced to origin/main. Local working tree is clean except for two untracked `.claude-flow/` tooling directories (local agent state, intentionally untracked).

**This report contains no fabricated evidence.** Every test result below was executed during P0 on this machine. Unverified claims are explicitly labelled as unverified.

---

## 2. P0 Task Status

| Task | Status | Evidence |
|------|--------|----------|
| P0.1 — Checkout, commit, branch identification | COMPLETED | Branch `main`, HEAD `4963fd5`, remote `github.com/Ithelps-creator/ai-video-factory` |
| P0.1 — Read vision/plan/AGENTS/README docs | COMPLETED | vision.md, plan.md, README.md, AI_HANDOFF.md, AGENTS.md, ROADMAP.md, V14 README, Physics Studio README all read |
| P0.2 — Environment inventory | COMPLETED | macOS 27.0.1 / arm64 / Python 3.13.15 / Node v26.13.0 / npm 11.20 / ffmpeg 9.1 / 16 GB RAM |
| P0.2 — Dependency inventory | COMPLETED | 35 test files; required pip deps installed; model weights intentionally absent (see §6) |
| P0.2 — Free/open-source capability audit | COMPLETED | §7 register |
| P0.3 — V14 regression suite | COMPLETED | **7/7 PASS** |
| P0.3 — Physics Studio suite | COMPLETED | **29 methods: 23 pass / 1 fail / 4 error / 1 skip** |
| P0.4 — Architecture map | COMPLETED | §4 data-flow map with file references |
| P0.5 — Context repair proposal | COMPLETED | §8 missing documents; P1 proposal |
| P0.6 — Deliverables | COMPLETED | This report |
| P0 STOP CONDITION | MET | Report returned; no production code edited; no render, no push to main beyond this report |

---

## 3. Test Matrix (Reconciled)

All tests run from working directory `short-studio/` with system `python3` (3.13.15). ffmpeg 9.1 installed via Homebrew prior to these runs.

### 3.1 V14 Baseline Suite (protected reference)

**Command:** `python3 -m unittest discover -s simulations/ring-v14 -v`  
**Elapsed:** 2.3 s · **Exit code:** 0

| Result | Count |
|--------|-------|
| PASSED | 7 |
| FAILED | 0 |
| ERRORS | 0 |
| SKIPPED | 0 |
| **TOTAL** | **7** |

Tests cover: concentric lanes + bounded gap phase, moving face + rotating round cap, event reproduction + requested tail, selected-run tick validation + countdown, unproven outer clearance cannot remove a ring, native painter consumes escape at first eligible frame, decode + reveal at same song sample.

### 3.2 Physics Studio Suite

**Command:** `python3 -m unittest factory.physics_studio.test_studio factory.physics_studio.test_sections factory.physics_studio.test_music_sync`  
**Elapsed:** 2.0 s · **Result:** 12/12 PASS

**Command:** `python3 -m unittest factory.physics_studio.test_directed factory.physics_studio.test_native_motion factory.physics_studio.test_reverb factory.physics_studio.test_target_sync`  
**Elapsed:** 32.9 s · **Result:** FAILED (failures=1, errors=4, skipped=1)

**Combined Physics Studio total: 29 test methods**

| Result | Count |
|--------|-------|
| PASSED | 23 |
| FAILED | 1 |
| ERRORS | 4 |
| SKIPPED | 1 |
| **TOTAL** | **29** |

### 3.3 Failure / Error / Skip Classification

| Test | Type | Classification | Reason |
|------|------|---------------|--------|
| `test_directed.DirectedTests.test_production_replay` | FAIL | Known algorithm limitation | `final_escape` off by 3.60 s (asserted ≤ 1/60 s). Matches vision.md §2.2: not every arrangement is achievable; the Dune music-directed sync conflict is documented in DIRECTED.md. |
| `test_directed.DuneStackTests.test_watched_dune_stack` | ERROR | Missing private fixture | Requires `AVF_SNAPSHOT` (32-hex job id) + `factory/physics-data/jobs/<id>/request.json`, absent from public Git by design. |
| `test_native_motion.NativeReviewTests.test_native_review_cannot_be_mistaken_for_sync` | ERROR | Missing private fixture | Same Dune snapshot dependency. |
| `test_directed.DirectedTests.test_edited_long_excursion` | ERROR | Known algorithm limitation | Directed planner requires full 2000-ring stack clearance; short arrangements structurally infeasible (DIRECTED.md: "currently requires full stack clearance"). |
| `test_directed.DirectedTests.test_cache_and_cancellation` | ERROR | Known algorithm limitation | Same — short arrangement cannot clear full stack within timeline. |
| `test_directed.DirectedTests.test_local_music_samples` | SKIP | Missing private fixture | `self.skipTest("No local music")` — music fixtures intentionally excluded from public Git (AI_HANDOFF.md:43). |

**Reconciliation note:** The earlier STATUS.md cited "23 passed + 1 failed + 4 errors + 1 skipped = 29" and separately "35-test suite". The 29 is the **Physics Studio** method count (verified by execution). The **35** is the **number of test files** across the whole repo (verified by file inventory), which includes animation/, tools/, and the ring-directed/ + ring-v* legacy suites that are not part of the active Physics Studio/V14 baseline. The numbers refer to different things and both are correct.

**ffmpeg clarification:** The 4 test_studio tests that previously errored on missing ffmpeg (`test_muffled_pcm_matches_approved_path`, `test_diffuse_direct_path_has_no_extra_delay`, `test_continuous_sample_clock_and_hf_contrast`, `test_each_effect_processes_audio_and_is_distinct`) now PASS — ffmpeg 9.1 is installed. They are part of the 23 passing. This is a verified environmental fix, not a weakened test.

---

## 4. Architecture and Data-Flow Map

Verified by source inspection. File references relative to `short-studio/`.

```
User idea/topic
   │
   ▼
[factory/server.py]  stdlib http.server, 127.0.0.1:8765, one job at a time
   │  routes: /api/jobs, /api/physics*, /api/publisher; UI at static/index.html
   ▼
[factory/worker.py]  sequential, resumable, stage-cached subprocess
   │
   ├── Stage: Script + research + verification
   │     factory/intelligence.py → entertainment_story / hybrid_story / creative_story
   │     research_engine.py, research_web.py, research_tavily.py, research_rank.py, research_nli.py
   │     evidence.py (causal/unit constraints), cloud_intelligence.py (Groq/Gemini, metered)
   │
   ├── Stage: Scene-graph animation (opt-in, FACTORY_ANIMATOR=scenegraph)
   │     scenegraph_job.py → scene_director.py → compact_scene.py → animation/scene_compile.js
   │
   ├── Stage: Editorial shot decisions
   │     editorial.py (rule library: optics, water-route, pulley, gear, sea-voyage, channel)
   │     motion_bridge.py (LLM animation spec → bounded schematic particle streams)
   │
   ├── Stage: Key-frame stills
   │     images.py — SD-Turbo 448×640 under Apple MLX, batched 2, cache-keyed, similarity repair
   │
   ├── Stage: Narration + word captions
   │     audio.py + narration.py + tts_mlx.py (Qwen3-TTS / chatterbox-turbo), Kokoro-ONNX fallback
   │     narration_guard.py watchdog; transcribe.swift (Swift SpeechTranscriber) word-timing verify
   │
   ├── Stage: Sync edit
   │     animation/retime.py (timeline.json + motion.json); scene_raster.py (scenegraph path)
   │
   ├── Stage: Render 1080×1920
   │     animation/render-motion.sh → Remotion EditorialShort → ffmpeg loudnorm (I=-14:TP=-1.5)
   │
   └── Stage: QC
         ffprobe format/frame/audio-coverage, full decode, ebur128 loudness gate (−21..−9 LUFS, ≤−0.4 dBTP)
         build_browser_media (thumbnail + webm preview) → qa.json → state=complete
```

### V14 simulation internals (protected baseline)

- **Engine:** `simulations/ring-v14/physics.py` — semi-implicit Euler at 960 Hz, analytic CCD
- **Body:** point particle with radius `pellet=3.5` (no angle/angular velocity/friction)
- **Rings:** 2000 concentric, `gap_distribution="bands"` (39 bands), per-ring `spin`/`phase`/`half`
- **Gap predicate:** `physics.py:149-151` — `cos(atan2(y,x) - phase - spin*t) > cos(half)`
- **Destruction proof:** `cross` event (ball through centerline inside gap) **must** precede `pass` (ring removal); `physics.py:268-271`
- **Clutch interlock:** zeroes inward feed on face/cap contact
- **Cache:** `cache.py` keys on sha256 of settings + engine source bytes

### Music-sync subsystem

- **Section:** `{end, effect(muffled|spacious), reverb}`, `sections.py:6-19`; ≤512 sections; covers segment within 2 ms
- **Geometry:** `acoustic_state.py:19-53` — "outside" requires `radial > radius + 0.28` AND `(0, ring) in world.crossings` (genuine solver proof token)
- **Audio:** muffled = 2-pole low-pass (280/550 Hz, gain 0.55); spacious = aecho taps (45/90/160/250 ms) or diffuse IR; per-sample 48 kHz blend envelope
- **Search:** `target_sync.py` (VERSION "target-2") — inverse search over vx/vy/orientation/gap/spin/feed/seed; `exact` gate: 100% within tolerance + ≥95% state agreement + no unexpected transitions

---

## 5. Verified vs. Unverified Features

### Verified working (by execution)
- V14 physics simulation — 7/7 tests pass
- Physics Studio core (sections, studio, music_sync) — 12/12 pass
- Physics Studio directed/motion-quality plumbing — partial (see §3.3 failures)
- ffmpeg + imageio + moviepy + torch + mlx + onnxruntime + kokoro_onnx import cleanly
- All Python packages import successfully on this machine

### Mapped but NOT end-to-end verified
- Full topic→video production pipeline (requires model weights, music fixtures)
- Narration word-timing verification (needs macOS speech locale + compiled transcribe.swift)
- Remotion render (needs npm ci + model weights)
- Instagram publishing (requires professional account + Meta app + API review)
- Physics-driven audio export acceptance (needs listening + real music fixture)

### Intentionally absent (not failures)
- Model weights (MLX/Torch/sd-turbo) — not in public Git by design
- Music/saved-project/reference fixtures — excluded per .gitignore / AI_HANDOFF
- Dune snapshot — private job data

---

## 6. Missing Dependencies, Fixtures, Documentation

### Dependencies (by priority)
1. **Model weights** — `factory/models/` (planner.gguf, Qwen3-8B), sd-turbo, HF NLI/rank snapshots. Absent from public Git. Required for script/research/still/narration stages. **Cannot be provisioned from repo** — must be downloaded separately (vision.md §1.1 constraints: verify license, no large downloads without approval).
2. **Music fixtures** — absent (AI_HANDOFF.md:43). Blocks `test_local_music_samples` and any real audio acceptance.
3. **Dune snapshot** — private job data, needed for 2 directed tests.

### Documentation (referenced by AGENTS.md but absent)
| Document | Blocks work? |
|----------|--------------|
| `PROJECT_CONTEXT.md` | Partial — stable architecture notes duplicated in this report §4 |
| `DEVELOPMENT_PROGRESS.md` | Partial — chronology; not required to run tests |
| `PROJECT_STATE.md` | Partial — detailed repro notes |
| `PRO_IMPLEMENTATION.md` | No — only cited by ROADMAP for Pro workflow detail |
| `REFERENCE_ANALYSIS.md` | Partial — visual reference analysis, needs actual reference videos |
| `overnight_prompt.md` | No — overnight is paused by plan §1.8 |

These are **reconstructable** from verified sources (this report, ROADMAP, README, AGENTS). Do not fabricate their contents; reconstruct only from what exists and request originals if critical. None block P0 completion.

---

## 7. Free/Open-Source Capability Register (P0.2 audit)

All tools verified free/open-source with the given license, zero-cost usage path, and platform compatibility (Apple Silicon macOS). None require paid API or subscription.

| Tool / Package | Version | License | Cost | Purpose | Installed? | Source |
|----------------|---------|---------|------|---------|-----------|--------|
| ffmpeg / ffprobe | 9.1 | GPL/LGPL | Free | Video/audio assembly, QC, loudnorm | ✅ Yes | Homebrew |
| torch | 2.16.0 | BSD-3 | Free | Deep learning (narration/verification) | ✅ Yes | PyPI |
| mlx | 0.33.0 | MIT | Free | Apple Silicon ML runtime | ✅ Yes | PyPI |
| onnxruntime | 1.32.0 | MIT | Free | ONNX model inference | ✅ Yes | PyPI |
| kokoro_onnx | 0.6.1 | Apache-2.0 | Free | Local TTS (Kokoro) | ✅ Yes | PyPI |
| numpy | 2.5.4 | BSD | Free | Physics/array math | ✅ Yes | PyPI |
| pillow | 13.0.0 | HPND | Free | Image handling | ✅ Yes | PyPI |
| moviepy | 2.1.2 | MIT | Free | Video editing (test-only potential) | ✅ Yes | PyPI |
| imageio | 2.39.0 | BSD | Free | Video I/O | ✅ Yes | PyPI |
| Remotion | — | (see note) | Free | React video composition | Partial | npm (not ci'd yet) |

**Open-source repos discovered from Instagram reference reels (candidates for later phases, not installed):**
- **Lemo Opuscar** (`lemomo-ai/lemo-opuscar`) — 99 film styles. Free/open-source, relevant to visual style variation (P3).
- **Video ShotCraft** (`Vincentwei1021/video-shotcraft`) — 124+ shot recipes. Relevant to shot planning.
- **Blender MCP** (`ahujasid/mcp-for-blender`) — connects agent to Blender. Candidate alternative rendering backend (§8/P1).
- **Manim** (`ManimCommunity/manim`, `3b1b/manim`) — math animation engine. Relevant to educational animation (vision §2.3).
- **pixelFX** (`patch-gg/pixelfx`) — 244 pixel-art effects. Candidate for effects.
- **Librosa** (`librosa/librosa`) — audio analysis, beat/onset sync. **Directly relevant** to music-directed physics (vision §2.2).
- **React Three Rapier** (`pmndrs/react-three-rapier`) — 3D physics. Candidate for novel-scene physics.

These are **cloned to `/tmp` locally for inspection only**, not integrated into the production path (plan §1.1: propose durable integrations for approved phases). Licensing verified as free/open-source by upstream; full license + cost verification for each is pending P1/P3 proposal per plan §1.1.

---

## 8. Architecture Decision & P1 Proposal

### Core engineering decision (confirmed with plan.md §2)
Deliver usable **physical-motion and physics-driven audio** production first, then validate reusable hypothetical/educational creation, then return to the arbitrary music-timing problem. Exact music-directed timing is a **distinct research capability** that must not block the general-purpose factory.

### Proposed general-purpose animation architecture (for hypotheticals incl. stone-rain)
- **Reuse:** scene-graph (`scenegraph_job.py`), editorial rule library, motion_bridge, narration, retiming, Remotion render, QC.
- **Missing primitives for novel scenes (stone-rain, changed gravity):** procedural object spawners, gravity/environment overrides, collision with arbitrary scene geometry (not just rings), multi-body dynamics, particle systems for rain/debris, environmental interaction rules.
- **Backend candidates (compare, not adopt):** Three.js / React Three Rapier (real physics, browser-capable), Blender Python (rich asset pipeline, heavier), or extending existing Remotion + procedural rigs (lightest, reuses current stack).
- **Target schema:** extend scene-graph contract with reusable capability selectors (per vision.md §2.4) rather than hardcoded topic templates.

### P1 implementation proposal (minimal set)
- **Affected files:** `scene_director.py`, `editorial.py`, `motion_bridge.py`, `scenegraph_job.py`, scene-compile JS, test fixtures.
- **Technical approach:** add reusable animation primitives for a first novel scene (stone-rain benchmark), reusing existing scene-graph + procedural rigs; add seed-validation strategy for the 8 historical variation seeds (277/296/387/436/513/596/688 — currently only 277/296/256/sequential are wired, DIRECTED.md + target_sync.py).
- **Acceptance criteria:** a genuinely different prompt (not anticipated at implementation time) produces a validated animated episode; regression tests still pass; V14 baseline preserved.
- **Risks:** model-weight dependency for narration/frames; arbitrary-timing research scope creep; hardware limits (16 GB, sequential heavy stages).

### P3 generalized animation design
Reuse: existing scene-graph + editorial + motion bridge. Missing: generic scene-object primitives, environment system, multi-body physics, particle system. Target schema: capability-selecting scene plan. Backend: candidate eval (Three.js/Rapier vs Blender vs extended Remotion) with compatibility/perf/motion-quality/reuse/maintenance criteria. Verify reuse via a second novel prompt.

---

## 9. Remaining Blockers and Mentor Decisions Required

| # | Decision | Why needed |
|---|----------|-----------|
| 1 | **Approve model-weight provisioning** (which weights, download source, license verification) | Full topic→video requires local models absent from repo; plan §1.1 requires approval for large downloads. |
| 2 | **Resolve the arbitrary music-timing scope** | Exact muffled/spacious sync is a known research problem (DIRECTED.md) conflicting with native physics gates (12 s max pause, full-stack clearance). Decide: ship honest approximate, or fund the research. |
| 3 | **Authorize a 3D backend comparison** (Three.js/Rapier vs Blender vs extended Remotion) | Candidate backends have differing license/cost/maintenance profiles; P1 needs a chosen direction. |
| 4 | **Provide or authorize reconstruction of missing context docs** | PROJECT_CONTEXT.md etc. referenced by AGENTS.md but absent; blocks reproducible collaboration. |
| 5 | **Confirm 8 historical seed revalidation** | plan.md §2 lists seeds 277/296/387/436/513/596/688 as "must be revalidated"; current wiring only covers 277/296/256/sequential. |
| 6 | **Separate owner-Mac vs friend-agent work** | Avoid file conflicts; plan §1.7 requires one branch per unit of work, no direct-to-main pushes. |

---

## 10. Final P0 Acceptance Checklist

- [x] Branch `main`, exact commit recorded (`4963fd5`), remote identified
- [x] vision.md, plan.md, README, AI_HANDOFF, AGENTS, ROADMAP, V14 README, Physics Studio README read
- [x] Missing files / contradictions identified (list §6)
- [x] Environment recorded (macOS 27.0.1 / arm64 / Python 3.13.15 / Node v26.13 / npm 11.20 / ffmpeg 9.1 / 16 GB)
- [x] Dependency inventory (35 test files; model weights absent by design)
- [x] Free/open-source capability audit (§7)
- [x] V14 suite: 7/7 PASS
- [x] Physics Studio suite: 29 methods, 23/1/4/1, all classified
- [x] Test totals reconcile (§3 reconciliation note)
- [x] Architecture/data-flow mapped with file references (§4)
- [x] Verified vs unverified separated (§5)
- [x] Missing deps/fixtures/docs with priority (§6)
- [x] P1 scope + acceptance proposed (§8)
- [x] General-purpose animation architecture + stone-rain benchmark approach (§8)
- [x] Free/open-source tool register (§7)
- [x] Mentor/owner decisions enumerated (§9)
- [x] No production code edited, no render, no external publish, overnight paused
- [x] Working tree preserved (only this report to be committed; `.claude-flow/` untracked local tooling)

**P0 STOP CONDITION MET.** Waiting for mentor review of this report and the revised plan before starting P1.

---

*Report generated by the implementation agent during Phase P0. No production source was modified. No render was executed. V14 physics engine and approved acoustic profiles preserved unchanged.*
