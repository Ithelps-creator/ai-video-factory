# Escape the Rings V13

V13 extends the standalone V12 engine in a separate directory. It uses the same planar simulation, swept ring faces and moving round endpoints, native shader, particle painter and local FFmpeg encoder. The pink clip at `references/simulations/WhatsApp Video 2026-12-06 at 14.20.29.mp4` is the sole visual reference. See [REFERENCE.md](REFERENCE.md) for measurements and differences.

## Generate a new variation

Run from the project root in macOS Terminal with the installed Python environment, C compiler and FFmpeg.

```bash
python ~/blackhole-short/watch.py \
  python simulations/ring-v13/render.py new-rings.mp4 \
  --music /absolute/path/to/song.m4a --music-offset 0 --seed 96 --search 24
```

MP3, WAV and M4A are decoded to a single 48 kHz stereo source. Supply enough source after the offset to cover the selected animation including its post-escape hold. The music starts once and plays at its source speed. The rounded simulation sample starts the 320 ms crossfade from the enclosed low-pass mix into the full-band dry track and gently damped stereo hall reflections. Omitting `--music` retains V12-style event synthesis.

Modify a copy of `default.json` and pass `--config` to set count, gap half-angle in radians, spin in rad/s, ball radius, gravity, stroke, pitch, colours or initial launch state. Set `generation.duration` for the simulation time budget, `generation.post_escape` for the ending hold and `generation.music_offset` for the source offset. The generator ends after the selected hold. The simulation requires an integer number of ticks per output frame. For a fixed seed, omit `--search`. To preselect three seeds with no encoding:

```bash
python simulations/ring-v13/render.py unused.mp4 \
  --seed 96 --search 24 --take 3 --select-only .scratch/new-rings-seeds
```

Each completed export writes a matching JSON with chosen settings, source hash, event positions, passage clearance, final escape sample, first empty frame and simulation quality metrics. Use a fresh output stem for a new export.

## Three test exports

Run these two phases in a normal macOS Terminal. The unmodified host watchdog checks memory pressure, swap, process-group RSS and disk. Both `sysctl` queries fail in the managed session before FFmpeg launches. This is independent of the encoder. The two demonstration songs are generated locally in the first phase.

```bash
cd $HOME/short-studio
bash simulations/ring-v13/render_tests.sh preview
open simulations/ring-v13/exports/*-preview.mp4
```

Review continuous motion and the music reveal in each 270×480 preview. Then run:

```bash
bash simulations/ring-v13/render_tests.sh final
open simulations/ring-v13/exports/seed-{110,111,119}.mp4
```

The final phase produces `exports/seed-110.mp4`, `exports/seed-111.mp4` and `exports/seed-119.mp4` at 1080×1920/60 fps, with matching JSON files. Each phase runs a full decode, checks video/audio format and duration, correlates the encoded music with the expected mix around the reveal, and reports integrated loudness and true peak.

## Lightweight checks

```bash
python -m unittest discover -s simulations/ring-v13 -v
```
