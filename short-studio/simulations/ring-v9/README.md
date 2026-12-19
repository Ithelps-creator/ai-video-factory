# Standalone Ring V8

Read REFERENCE.md for the reference comparison, V6 diagnosis and remaining differences. V8 uses a deterministic microstep solver with swept contacts, an outer clearance release predicate, a radial-drive interlock, and a rendered guide. Rendering and synthesized sound follow the same event stream. No production or publisher integration is needed.

Edit default.json to control geometry, seed, initial ball states, field, contact coefficients, rotation, palette, bloom and audio gain. The render CLI controls portrait resolution and frame rate. An unfinished physical run cannot produce a full export. Set a preview duration to inspect it without changing physics.

From the repository root, use the existing host watchdog for the slow preview:

```bash
python ~/blackhole-short/watch.py python simulations/ring-v8/render.py simulations/ring-v8/preview-slow.mp4 --height 960 --fps 60 --start .55 --duration .65 --slow-motion 4
```

After inspection of guarded previews, render and audit the complete video:

```bash
python ~/blackhole-short/watch.py python simulations/ring-v8/render.py simulations/ring-v8/ring-v8-1080x1920-60fps.mp4 --trace .scratch/ring-v8/export-trace.json &&
ffmpeg -v error -xerror -threads 2 -i simulations/ring-v8/ring-v8-1080x1920-60fps.mp4 -map 0:v:0 -map 0:a:0 -f null - &&
python simulations/ring-v8/review.py --video simulations/ring-v8/ring-v8-1080x1920-60fps.mp4 --trace .scratch/ring-v8/export-trace.json --sheet .scratch/ring-v8/export-comparison.jpg
```

The managed session could not read required sysctl telemetry, so the watchdog refused media generation before launch. The preview and final export are pending. Static diagnostic cards are not substitutes for continuous playback.
