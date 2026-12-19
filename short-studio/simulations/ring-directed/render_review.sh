#!/bin/bash
# Run only from a macOS Terminal session with working host telemetry.
set -euo pipefail
cd "$(dirname "$0")/../.."
engine="$PWD/simulations/ring-v14"
python_exe="${AVF_PYTHON:-${0:A:h:h:h:h}/.venv/bin/python}"
watchdog="${0:A:h:h:h:h}/blackhole-short/watch.py"
music="${2:-$PWD/simulations/ring-v13/exports/music/demo-a.wav}"
out="$engine/exports"
case "${1:-preview}" in
  preview) name=preview; options=(--height 960) ;;
  motion) name=opening-motion; options=(--height 960 --start 0 --duration 7) ;;
  final) name=final; options=(--height 1920) ;;
  *) echo "Use motion, preview or final." >&2; exit 2 ;;
esac
"$python_exe" "$watchdog" /bin/sleep 1
mkdir -p "$out"
destination="$out/v14-$name.mp4"
if [[ ! -e "$destination" ]]; then
  "$python_exe" "$watchdog" "$python_exe" "$engine/render.py" "$destination" \
    --config "$engine/default.json" --fps 60 --music "$music" \
    --cache "$PWD/.scratch/ring-v14-cache" "${options[@]}"
fi
"$python_exe" "$watchdog" "$python_exe" "$engine/verify.py" "$destination"
