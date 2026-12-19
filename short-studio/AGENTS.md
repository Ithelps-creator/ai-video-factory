# AI Video Factory | session instructions

## Active development mandate

Follow verified production recovery in ROADMAP.md. Preserve watchdog thresholds, approved narration, publisher approvals and usage ledgers. Keep the scene graph animator opt-in until host media acceptance; preserve the entertainment-first scriptwriter. Strict research is an explicit alternative. Use the configured free Groq and Gemini credentials and installed local models only. Preserve the optional local educational and hypothetical paths. Keep overnight paused. Run the active acceptance title through default title-only production settings. Keep existing narration, visual quality gates, factual validation and watchdogs. Preserve unrelated work and verified exports. Focus on small general improvements proven through the ordinary worker.

These instructions apply to every Codex session working on this project, including work in the linked Remotion checkout. Checkpointing and context maintenance are part of the task and require no reminder or handoff request.

## Start and resume

1. Read `PROJECT_CONTEXT.md`, the latest entry and open items in `DEVELOPMENT_PROGRESS.md`, and `ROADMAP.md`. Consult `PROJECT_STATE.md` for detailed implementation and reproduction notes.
2. Run `python tools/checkpoint.py log` from `~/short-studio`. Resume from the latest verified work and exact next step relevant to the user's request. Review actual changes in both directories before editing. Current user instructions and newer working files take precedence over historical notes. Inspect checkpoint contents when needed without checking them out over current files.
3. Before significant edits, record the objective, scope, known user changes, and applicable baseline checks in `DEVELOPMENT_PROGRESS.md`. Save a checkpoint with `python tools/checkpoint.py save 'Before: <scope>'`. Do the same before a migration or similarly risky operation.

## During implementation

- Maintain the four context files as work proceeds. Put stable requirements and architecture in `PROJECT_CONTEXT.md`, chronology and precise resumption instructions in `DEVELOPMENT_PROGRESS.md`, and future work and acceptance gates in `ROADMAP.md`. Update this file when the operating instructions change.
- Approximately every five minutes of active work, when execution permits, log meaningful progress and save `'Incremental: <what changed>'`. Also checkpoint before and after a significant change or a long render, and immediately when a known context, usage, time, or tool limit is approaching. Prefer saving a partial state while tools remain available. If a tool call blocks checkpointing, save at the first opportunity afterward. The timer snapshots eligible source files even between agent tool calls.
- Each useful entry records the timestamp, completed and pending work, modified files, decisions and reasons, commands run, observed test results, bugs and limitations, and the exact next step. Document failed or abandoned approaches and why they failed. Separate evidence from assumptions and avoid recording private data or secrets.
- Save recoverable Git checkpoints using `tools/checkpoint.py`. It records allowlisted source and notes in the private `.checkpoints/history.git`, including source from the linked Remotion checkout. Do not stage or change unrelated user work in the Remotion Git index, switch user branches, or overwrite working files to restore a snapshot. Recover into a new directory and inspect or merge the needed files. Report any missed checkpoint or storage or permissions problem in the progress log.
- Before the final response, update the relevant context and roadmap, record what was actually verified and what is pending in the progress log, and save `'After: <scope and result>'`. Verify the checkpoint and confirm it includes the progress entry. Do this for partial, blocked, and completed work. Do not depend on an explicit user handoff.

## Project requirements

- No paid APIs or subscriptions. Preserve operation on a MacBook Air M4 with 16 GB unified memory and the app's independence from Codex. Public internet research is allowed where requested. Keep heavy stages sequential and watched. Honor existing memory pressure, swap, and disk thresholds.
- Reuse local models and assets. Do not retry Wan 2.1 or download large models without explicit approval. Preserve existing videos, source, caches, and user changes. Keep the runtime standalone and loopback-only. Do not publish or batch-generate without a specific request.
- Checkpointing is independent of the application. Do not restart the app for checkpoint maintenance. Bear in mind that checkpoints are source snapshots, not a backup of model weights, media, private job data, or developer Git state.

## Overnight sessions

If invoked by `tools/overnight.py`, also honor the slice deadline and `tools/overnight_prompt.md`. Use the normal source checkpoint helper with the existing project context. Keep subprocesses in the foreground, do not bypass the macOS write boundary, and leave scheduler files and launchd state untouched. Report completed and blocked work in the structured summary the supervisor requests.
