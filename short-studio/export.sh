#!/bin/zsh
set -euo pipefail
project_root="${0:A:h}"
episode="${1:A}"
show="$project_root/../remotion-project"
python="${AVF_PYTHON:-${0:A:h:h}/.venv/bin/python}"
slug=$("$python" -c 'import json,sys; print(json.load(open(sys.argv[1]))["slug"])' "$episode/timeline.json")
filename="$episode/$slug.mp4"
intermediate="$episode/visual-track.mp4"
cd "$show"
./node_modules/.bin/remotion render src/index.ts EditorialShort "$intermediate" \
  --props="$episode/timeline.json" --concurrency=2 --codec=h264 --crf=17 \
  --muted --is-production=false --log=error
ffmpeg -hide_banner -loglevel error -n -i "$intermediate" -i "public/$slug/mix.wav" \
  -map 0:v:0 -map 1:a:0 -c:v copy -af 'loudnorm=I=-14:TP=-1.5:LRA=8' \
  -ar 48000 -c:a aac -b:a 192k -shortest -movflags +faststart "$filename"
ffmpeg -hide_banner -loglevel error -xerror -i "$filename" -f null -
ffprobe -v error -show_entries stream=codec_name,width,height,avg_frame_rate,nb_frames,duration:format=size,duration \
  -of json "$filename"
