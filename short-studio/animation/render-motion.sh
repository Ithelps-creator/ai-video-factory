#!/bin/zsh
set -euo pipefail
timeline="${1:A}"
mode="${2:-full}"
episode="${timeline:h}"
python="${AVF_PYTHON:-${0:A:h:h:h}/.venv/bin/python}"
show="${0:A:h:h:h}/remotion-project"
slug=$("$python" -c 'import json,sys; print(json.load(open(sys.argv[1]))["slug"])' "$timeline")
cd "$show"
if [[ "$mode" == preview ]]; then
  ./node_modules/.bin/remotion render src/index.ts EditorialShort "$episode/motion-preview.mp4" \
    --props="$timeline" --scale=.5 --concurrency=1 --crf=21 --is-production=false --log=error
  exit
fi
if [[ "$mode" != full ]]; then
  print -u2 "Usage: render-motion.sh timeline.json [preview|full]"
  exit 2
fi
visual="$episode/motion-visuals.mp4"
final="$episode/$slug-motion.mp4"
version=2
while [[ -e "$final" ]]; do
  final="$episode/$slug-motion-v$version.mp4"
  (( version++ ))
done
./node_modules/.bin/remotion render src/index.ts EditorialShort "$visual" \
  --props="$timeline" --concurrency=2 --muted --codec=h264 --crf=16 --is-production=false --log=error
ffmpeg -v error -n -i "$visual" -i "public/$slug/motion/mix.wav" -map 0:v:0 -map 1:a:0 \
  -c:v copy -af 'loudnorm=I=-14:TP=-1.5:LRA=8,apad=pad_dur=0.05' -ar 48000 -c:a aac -b:a 192k \
  -shortest -movflags +faststart "$final"
ffmpeg -hide_banner -loglevel error -xerror -i "$final" -f null -
ffprobe -v error -show_entries stream=codec_name,width,height,avg_frame_rate,nb_frames,duration:format=size,duration \
  -of json "$final"
