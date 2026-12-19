#!/bin/zsh
set -euo pipefail
episode="$1"
python="${AVF_PYTHON:-${0:A:h:h}/.venv/bin/python}"
watch="${0:A:h:h}/blackhole-short/watch.py"
if (( $# > 1 )); then
  ids=("${@:2}")
else
  ids=("${(@f)$( "$python" -c 'import json,sys; print("\n".join(s["id"] for s in json.load(open(sys.argv[1]))["shots"]))' "$episode" )}")
fi
for ((i=1; i<=${#ids}; i+=3)); do
  "$python" "$watch" "$python" -u images.py "$episode" "${(@)ids[i,i+2]}"
  sleep 1
done
