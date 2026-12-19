# AI Video Factory

Private collaborative development repository.

## Project structure

- short-studio: Main application, factory server, physics simulations,
  music synchronization, audio processing and rendering.
- remotion-project: Remotion video compositions and rendering.
- blackhole-short: Resource watchdog.
- black-hole-shot: Black hole animation renderer.

## Development environment

The original development machine uses Apple Silicon macOS.

Recorded environment:
- Python 3.13.5
- Node.js 22.23.5
- npm 10.9.9
- FFmpeg 9.1

## Initial setup

Install Python, Node.js, FFmpeg and Apple command-line developer tools.

From the repository root:

    python3.13 -m venv .venv
    source .venv/bin/activate
    python -m pip install -r requirements-physics.txt

    (cd remotion-project && npm ci)
    (cd short-studio && npm ci)

The physics dependencies are a starting point, not a verified complete
installation for every factory subsystem.

python-environment-reference.txt records the original Python environment.
Optional narration and research features require additional dependencies
and separately obtained model weights.

## Launch

Ensure no unrelated factory server is already using port 8765.

    cd short-studio
    ./Launch\ Video\ Factory.command

Open http://127.0.0.1:8765/#physics

The launcher and watchdog contain macOS-specific functionality.
Windows and Linux support have not been verified.

## Important

Read AI_HANDOFF.md, short-studio/AGENTS.md and short-studio/ROADMAP.md
before changing the project.

Historical videos, uploaded music, private project data, credentials,
model weights and generated caches are not included.

This is a development snapshot, not an accepted production release.
