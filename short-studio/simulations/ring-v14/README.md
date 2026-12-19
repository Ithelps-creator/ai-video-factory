# Escape the Rings V14

V14 extends the standalone V13 solver with banded gap orientations, native stroke coverage and a checked simulation cache. It preserves V13's continuously playing music and 320 ms reveal.

## Preview

Run in normal macOS Terminal with the existing watchdog. The managed shell denies the required sysctl queries.

```bash
cd $HOME/short-studio
bash simulations/ring-v14/render_review.sh preview
open simulations/ring-v14/exports/v14-preview.mp4
```

Use `motion` in place of `preview` for a seven-second, 540×960 opening excerpt. Pass a music path as the second argument to supply your own song. The default is the same local demonstration WAV used by the V13 comparison video. Preview and final write a same-stem JSON sidecar.

After visual approval:

```bash
bash simulations/ring-v14/render_review.sh final
open simulations/ring-v14/exports/v14-final.mp4
```

The final is 1080×1920 at 60 fps. Preview and final are separate guarded stages, followed by guarded full media verification.

## Generate locally

```bash
python ~/blackhole-short/watch.py \
  python simulations/ring-v14/render.py new-rings.mp4 \
  --music /absolute/path/to/song.m4a --music-offset 0 --post-escape 3.6 \
  --seed 277 --search 12 --height 1920 --fps 60 --cache .scratch/ring-v14-cache
```

Use MP3, WAV or M4A with enough source duration after the start offset. Omit `--search` to replay one seed exactly. Seed search scores first and final escape, countdown samples across the clip, late rim radius and stalls. It screens candidates with the same solver and runs a tick audit on the selected candidate. No trajectories are scripted. Use a fresh output stem. Each MP4 gets event clocks, configuration, audio settings and source hash in its sidecar.

Copy `default.json` to change count, stroke, pitch, palette, background, gap width or distribution, band width and angular offset, angular velocity or direction, radial feed, ball radius and colours, launch velocity, gravity and restitution. A signed spin sets the main rotation direction. `band_spin_delta` applies to the second band family. The fixed camera crops the actual physical rings automatically. There is no independent visible-count control because the preset has no separate ring pool. The `generation` fields set the time budget, post-escape hold and offset. The `audio` fields set cutoff, trapped gain and stereo width, reveal duration and hall intensity.

## Diagnostics

```bash
python -m unittest discover -s simulations/ring-v14 -v
python simulations/ring-v14/compare.py \
  .scratch/ring-v14-review/comparison.jpg --motion-still-sequence
```

The comparison uses actual decoded frames from the pink reference and the existing V13 MP4, plus bounded stills from the V14 native painter. The silent opening GIF is assembled from sampled diagnostic stills. See [REFERENCE.md](REFERENCE.md) for measured differences.
