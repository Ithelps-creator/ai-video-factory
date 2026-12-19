#!/bin/bash
# Render the three independently selected variations under the existing host watchdog.
set -euo pipefail
cd "$(dirname "$0")/../.."
engine="$PWD/simulations/ring-v13"
python_exe="${AVF_PYTHON:-${0:A:h:h:h:h}/.venv/bin/python}"
watchdog="${0:A:h:h:h:h}/blackhole-short/watch.py"
output="${2:-$engine/exports}"
phase="${1:-preview}"
case "$phase" in preview|final) ;; *) echo "Use preview or final." >&2; exit 2 ;; esac
"$python_exe" "$watchdog" /bin/sleep 1
mkdir -p "$output"
if [[ "$phase" == final ]]; then
  for seed in 110 111 119; do
    test -s "$output/seed-$seed-preview.mp4" || {
      echo "Render and review previews before starting finals." >&2; exit 2;
    }
  done
fi
if [[ ! -f "$output/music/demo-b.m4a" ]]; then
  "$python_exe" "$watchdog" "$python_exe" "$engine/demo_music.py" "$output/music"
fi
for seed in 110 111 119; do
  music="$output/music/demo-a.wav"
  if [[ "$seed" == 111 ]]; then music="$output/music/demo-b.m4a"; fi
  height=1920
  destination="$output/seed-$seed.mp4"
  if [[ "$phase" == preview ]]; then
    height=480
    destination="$output/seed-$seed-preview.mp4"
  fi
  if [[ ! -e "$destination" ]]; then
    "$python_exe" "$watchdog" "$python_exe" "$engine/render.py" "$destination" \
      --config "$engine/seed-$seed.json" --height "$height" --music "$music"
  fi
  "$python_exe" "$watchdog" "$python_exe" "$engine/verify.py" "$destination"
done
