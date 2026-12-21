# AI Video Factory — Permanent Product Vision

**Vision version:** 1.0  
**Established:** 2026-12-21 (IST)  
**Repository:** https://github.com/Ithelps-creator/ai-video-factory  
**Status:** Protected product charter — not a daily progress document

> This file defines what we ultimately want to build and the standards that the product must satisfy. Do not edit it as routine development progresses. The separate plan.md contains current engineering priorities, milestones, implementation decisions, evidence, and daily revisions. Changes to this vision require explicit approval from the project owner. Never change the vision merely to accommodate a failing implementation.

## 1. Mission

Build a local-first, extensible AI Video Factory that turns a natural-language idea into a finished, original, high-quality animated video. The user should be able to specify a concept, desired duration, visual direction and optional music, review meaningful intermediate outputs, correct the result, and export a ready-to-use video without manually constructing every scene, writing every line of animation code, or editing the timeline by hand.

The factory is not a collection of fixed video templates. Its central capability is to understand a genuinely new idea and construct the animation, narrative, environments, interactions and audio appropriate to that idea. It should support many domains through reusable capabilities, procedural generation and controlled extensibility.

The first product is the AI Video Factory, not the larger general-purpose Glass Window multi-agent platform. The Video Factory should eventually be usable as a capability within that platform.

## 2. Product capabilities

### 2.1 Satisfying physics animations

Generate visually compelling procedural simulations with controlled variation.

- Natural ball movement, rotating concentric rings, collisions, escape through physical openings and progressive destruction of surviving rings.
- Repeatable seed- and configuration-driven generation of distinct, valid trajectories.
- Continuous motion, coherent visual style, stable framing and meaningful changes throughout the clip.
- Genuine physical events, not teleportation, fake destruction, artificial orbiting, permanent inner enclosures, velocity resets or hidden timeline substitutions.
- User-selectable visual appearance, duration and preview quality where supported.

The existing V14 engine is our protected reference baseline for ring simulations. Other original simulation designs may be added where appropriate without rewriting it.

### 2.2 Physics-based music videos

Provide two clearly distinguished modes:

1. **Physics-driven audio:** the physical trajectory determines the acoustic state.
2. **Music-directed physics:** the user selects a music segment and defines a sequence of muffled and spacious sections; the system seeks a natural motion trajectory that satisfies the requested transitions.

While the ball is enclosed by surviving physical rings, music should be muffled. Genuine outward gap crossings lead to spacious audio. Genuine inward crossings or re-enclosure lead back to muffled audio. The final unrestricted spacious state is allowed after the last ring clears.

Use actual physical events, consistent audio/video clocks, smooth acoustic fades and the approved sound-processing characteristics. Do not infer the state from an artificial fixed boundary. Do not silently move the selected music segment, change requested timestamps, stretch the song or weaken collision checks.

Not every requested arrangement is necessarily achievable with a specific physical model. The system must honestly distinguish exact matches, approximate candidates and unmet constraints. Explain alternatives and seek the user's approval rather than fake successful synchronization.

### 2.3 Educational and explanatory animation

Turn questions and concepts into coherent, engaging animated explanations.

Examples include how a piano damper stops vibration, how a jet engine works, cloud formation, astronomical phenomena, scientific mechanisms and everyday technology.

The factory must research relevant facts, preserve evidence, craft a narrative, illustrate mechanisms in meaningful motion, use narration-linked camera framing, and produce accurate captions and clear audio. Visuals should convey the explanation, not merely decorate the narration.

### 2.4 Hypothetical and speculative scenarios

Support new hypothetical prompts such as:

- What if it started raining stones instead of water?
- What if gravity disappeared for ten seconds?
- What if the oceans froze?
- What if humans lived on Mars?
- Other original speculative scientific, environmental and creative scenarios.

For example, a stone-rain video may require an urban environment, procedurally generated falling stones, gravity, collisions and environmental interactions, a progression of consequences, original sound effects, narration and a coherent conclusion.

The scenario is fictional, but the explanation should make clear which aspects rely on established principles, chosen assumptions and creative speculation. Parameters such as object size, frequency and duration must be defined as scenario assumptions. Do not claim untested simulations predict exact real-world outcomes.

Do not build a hardcoded stone-rain template and call it general-purpose video generation. Demonstrate reuse by supporting genuinely different prompts not anticipated during implementation.

### 2.5 Original animated storytelling and motion graphics

Support coherent original narratives, conceptual explanations, experimental animation and expressive visual storytelling using the same production architecture. Extend scene generation and asset capabilities as required. Not every domain needs a physically exact simulation; artistic animation is valid when appropriate and clearly distinguished from scientific simulation.

## 3. Target user experience

1. Enter an idea or question and choose a production mode (or let the factory recommend one).
2. Optionally specify duration, aspect ratio, visual style, music, audience, references and constraints.
3. See a proposed concept, script, scene plan and any necessary assumptions.
4. Approve or revise the plan and requested assets.
5. Watch real production progress with meaningful agent or tool states, not a wall of raw logs.
6. Inspect storyboard frames, scene previews, simulation diagnostics, narration and draft video.
7. Request targeted changes to individual scenes, script, camera, acoustic timing, captions or appearance without unnecessarily regenerating previously approved work.
8. Review the complete preview and its quality-control evidence.
9. Approve and export a finished video and relevant supporting artifacts.

A simple, polished workflow matters. A user should not need to operate multiple terminals or manually join audio and video for routine production.

The normal target for short-form vertical video is 1080×1920. For fast visual reviews, use lighter previews (e.g., 540×960 at the intended output frame rate). Physics videos should support the approved 60 FPS output workflow. Other video styles may use an appropriate declared frame rate. Final settings must be explicit and technically verified.

## 4. Target end-to-end pipeline

The conceptual pipeline is fixed in purpose, but specific implementation technologies may evolve:

    Natural-language idea + user constraints
        |
        v
    Intent classifier / production planner
        |
        v
    Research, evidence, assumptions and creative brief
        |
        v
    Script + narration plan + storyboard
        |
        v
    Structured scene graph / animation specification
        |
        +--> Asset creation and retrieval
        +--> Procedural scene creation and reusable components
        +--> Physical simulation where appropriate
        +--> Camera, lighting, materials and motion planning
        |
        v
    Scene compilation, rendering and preview artifacts
        |
        +--> Narration, music and effects
        +--> Word-level caption timing and retiming
        +--> Physical/acoustic synchronization when applicable
        |
        v
    Editorial assembly and audio/video encoding
        |
        v
    Automated validation + human visual/listening approval
        |
        v
    Final video + production manifest + supporting evidence

### 4.1 Planning and research

- Extract deliverable requirements and choose the appropriate production capability.
- Ground factual claims in reliable evidence; record sources and uncertainty.
- Establish hypothetical scenario assumptions explicitly.
- Create a script and scene breakdown with clear narrative and visual purposes.
- Select or propose suitable reusable assets and animation capabilities.
- Avoid presenting fabricated sources or unverified material as factual.

### 4.2 General-purpose scene representation

Use a structured, versioned representation of scenes, entities, transforms, materials, camera, lighting, timings, animations, interactions, dependencies and intended outputs.

AI should generate scene specifications that deterministic software can validate and execute. The representation should support both 2D motion graphics and 3D scenes when justified, without requiring both technologies for every scene.

Scenes must be independently reproducible and replaceable. Preserve accepted scenes and regenerate only those affected by edits.

### 4.3 Reusable animation capabilities

Build and compose reusable components instead of authoring a complete engine per topic. Candidate capabilities include transforms, path animation, articulated motion, particles, gravity, collisions, rigid bodies, procedural geometry, camera movement, lighting, environmental effects, object state changes, deformation or fragmentation where justified.

AI may propose a new animation primitive or scene-specific code when existing capabilities are insufficient. Validate, constrain and isolate generated code before running it.

Choose the simplest renderer that can realize the required visuals. Existing Python, Remotion, scene-graph and FFmpeg infrastructure should be reused where appropriate. Three.js, Blender Python or other engines are options, not mandatory dependencies; adopt only after evaluating visual benefit, performance, maintainability and compatibility.

### 4.4 Audio

Generate or import properly authorized narration, effects and music. Prefer local tools where possible. Support the approved muffled/spacious profiles, physically grounded transition events, continuous envelopes, sample-clock alignment and speech-priority mixing where appropriate.

Captions should be legible, correctly timed and consistent with narration. Audio should remain intelligible and free of clipping or unintended discontinuities.

### 4.5 Rendering and quality control

The final file should be playable and technically valid. Verify dimensions, frame rate, frame count/duration, audio stream, synchronization, loudness/peak requirements and any domain-specific validation.

A passing unit test is not a substitute for a watchable video. Human review remains a required acceptance gate for visual storytelling, motion, composition, listening quality and user intent.

A video that is just a slideshow of still images, fades, zooms or pans is not the intended product. Include meaningful internal animation, object motion, evolving mechanisms or environmental state changes. Camera motion alone must not substitute for animation.

## 5. Architecture principles

- Reuse verified components. Preserve reference V14 and approved acoustic profiles.
- Separate planner, task specification, execution, artifacts and validation.
- Treat AI as planner/generator; conventional code enforces permissions, budgets, state transitions, correctness checks and deterministic execution.
- Separate production modes and experimental algorithms; do not destabilize working capabilities to solve a harder research problem.
- Use versioned scene specifications, configurations, artifacts and reproducible run manifests.
- Cache and reuse verified intermediate work.
- Use bounded retries, explicit cancellation and recovery procedures; report failure honestly.
- Maintain testable components, documented interfaces and portable installation where realistically supported.
- Prefer local-first and no-cost tooling within project constraints.
- Optimize for the owner's available Apple Silicon Macs while recognizing collaborators may have different platforms. Measure real resource use, rather than assuming hardware equivalence.

## 6. Future Glass Window integration

The Video Factory should expose clear, versioned job and artifact interfaces so it can be invoked by a separate domain-agnostic AI Factory.

That future platform may use a Head AI, a validated task graph (DAG), capability-based model and tool selection, bounded workers, standardized tool wrappers/MCP, shared artifact storage and an event-driven visual workspace.

For the video capability, users should see real worker states, task dependencies, tool operations, intermediate artifacts, resource use, blockers, approvals and final output. Show meaningful activity summaries and observable evidence, not imaginary progress or inaccessible private reasoning.

This integration must not force a premature rewrite of the Video Factory. A reliable independent video workflow is the prerequisite.

## 7. Definition of success

The product is successful when it can, repeatedly and on supported hardware:

- Produce multiple distinct natural physics videos with valid event audits and human-approved motion.
- Produce complete physics-driven music videos using genuine enclosure events and approved audio processing.
- Seek user-directed timing arrangements, report real accuracy and feasibility, and clearly reject or label imperfect outcomes.
- Generate a complete original educational video with meaningful animation and verified factual content.
- Generate complete original hypothetical videos from substantially different prompts without building a dedicated hardcoded factory for each prompt.
- Allow the user to preview, intervene, revise, cancel and approve production.
- Export playable videos with verified metadata and quality-control evidence.
- Reproduce or diagnose runs from project inputs, configuration, source/version provenance and artifact manifests.
- Recover safely from failed steps, missing dependencies and interrupted jobs.
- Keep existing accepted functionality intact as new capabilities are added.

Do not claim arbitrary synchronization, scientifically exact simulation of every scenario or universal creative capability before those claims are supported. The vision is aspirational; the current plan and progress reports establish actual implementation status.

## 8. Non-negotiable safeguards

Follow applicable repository instructions, including AGENTS.md. Present constraints include:

- No paid APIs or extra paid subscriptions without an explicit authorized policy change.
- No external publishing, no unattended batch production or automated publishing; keep the overnight scheduler paused.
- No destructive or unapproved access to the owner's original project, saved data, credentials, accounts or previous approved exports.
- Use original or authorized media. Do not copy third-party videos, art, scripts, copyrighted music or private fixtures into the public repository without permission.
- Do not commit personal identifiers, secrets, credentials, private media, databases, model weights, logs or machine-specific data.
- Do not weaken physics, synchronization or quality-control requirements merely to make tests pass.
- Do not hide limitations, invent progress, or claim that an unseen video was reviewed.
- Work on separate branches, review changes, and obtain owner approval before integrating into main.
- Human review is required at significant milestones, especially visual and listening quality gates.
- External distribution is outside the currently authorized development scope.

## 9. Governance of this document

- vision.md is the permanent product charter and source of the destination.
- plan.md is the mutable engineering roadmap and source of the next authorized task.
- Progress reports record what happened, not what we merely intended.
- The implementation agent must report conflicts between vision.md, plan.md, repository instructions and reality.
- The mentor revises plan.md based on submitted progress evidence. It may reorder or split milestones while preserving the vision.
- The owner approves changes to project scope or acceptance gates, and any alteration of this vision.
- Do not silently edit this charter while updating the daily plan.
