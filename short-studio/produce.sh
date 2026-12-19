#!/bin/zsh
set -euo pipefail
if (( $# != 1 )); then
  print -u2 "Usage: zsh produce.sh /path/to/episode.json"
  exit 2
fi
episode="${1:A}"
episode_dir="${episode:h}"
cd "${0:A:h}"
python="${AVF_PYTHON:-${0:A:h:h}/.venv/bin/python}"
watch="${0:A:h:h}/blackhole-short/watch.py"
"$python" -u audio.py "$episode" | tee "$episode_dir/audio.log"
/bin/zsh batch-images.sh "$episode" | tee "$episode_dir/images.log"
"$python" "$watch" /bin/zsh export.sh "$episode_dir" | tee "$episode_dir/export.log"
