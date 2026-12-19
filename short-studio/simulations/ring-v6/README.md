# Ring destruction V6

A standalone deterministic simulation and renderer for macOS. Requires the existing NumPy/Pillow Python environment, Command Line Tools C compiler, FFmpeg and FFprobe. The engine uses seeded ring geometry, independent pellet positions and velocities, a 960 Hz physics clock, velocity impulses and swept contacts. Motion advances continuously through rotating arc faces, rounded caps and a fixed outer chamber. Equal-mass pellets can also collide with each other.

An arc is destroyed when a pellet crosses its radial centerline outward relative to the moving geometry with enough clearance for the pellet and stroke. Closing gaps deflect the pellet. Each removed inner arc frees a pitch of continuous inward feed for the remaining stack. The counter comes from surviving arc IDs. The last physical passage triggers circular debris and the final audio accent. Ring caps use a linearized endpoint sweep within each microstep. The motion study uses an illustrative central spring, downward gravity, air drag and constrained radial feed.

Run from the project root with the normal hardware watchdog:

```sh
python ~/blackhole-short/watch.py python \
  simulations/ring-v6/render.py simulations/ring-v6/new-render.mp4 \
  --trace simulations/ring-v6/new-trace.json
```

Use `--height 960 --duration 5` for a short preview. Add `--start 58.75` for a late excerpt. Output defaults to 1080×1920 at 60 fps. Supply a JSON copy of [default.json](default.json) with `--config` to set the seed, pellet colors, initial positions and velocities, arc phase, gap, pitch, rotation and force parameters. Each entry in `balls` holds x, y, vx and vy in canvas pixels and pixels per second. Coordinates are relative to the center and positive y points down. A preset may stall if pellets never reach another opening. A full render requires a physically resolved finale within `--limit` seconds. FFmpeg preserves an existing named export.

Run `python simulations/ring-v6/test_physics.py` to check the contacts and deterministic default. Run `python simulations/ring-v6/review.py` to regenerate the final comparison and verify media timing. See [REFERENCE.md](REFERENCE.md) for the source frame and audio measurements.
