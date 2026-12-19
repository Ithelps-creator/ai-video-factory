#!/bin/zsh
set -euo pipefail
if (( $# < 2 || $# > 4 )); then
  print -u2 "Usage: produce-motion.sh base-timeline.json scene-config.json [speed] [preview|full]"
  exit 2
fi
root="${0:A:h}"
timeline="${1:A}"
config="${2:A}"
episode="${timeline:h}"
mode="${4:-preview}"
python="${AVF_PYTHON:-${0:A:h:h:h}/.venv/bin/python}"
guard="${0:A:h:h:h}/blackhole-short/watch.py"
output="$episode/motion-timeline.json"
"$python" "$root/retime.py" "$timeline" "$config" "$output" --speed "${3:-1.15}"
"$python" "$guard" "$python" "$root/plates.py" "$output"
"$python" "$guard" /bin/zsh "$root/render-motion.sh" "$output" "$mode"
