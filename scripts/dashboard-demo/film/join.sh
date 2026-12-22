#!/usr/bin/env bash
# Encodes each recorded part behind its title card, then joins them:
# demo-out/dashboard-film-0N-<part>.mp4 and demo-out/dashboard-film.mp4.
set -euo pipefail
OUT="${OUT:-demo-out}"
CARD="${CARD_SECONDS:-3}"
cd "$OUT/film"
list=parts.txt
: > "$list"
for webm in [0-9][0-9]-*.webm; do
  name="${webm%.webm}"
  ffmpeg -loglevel error -y -loop 1 -t "$CARD" -i "$name.png" -i "$webm" \
    -filter_complex "[0:v]fps=25,scale=1280:720,setsar=1,format=yuv420p[c];[1:v]fps=25,scale=1280:720,setsar=1,format=yuv420p[v];[c][v]concat=n=2:v=1[out]" \
    -map "[out]" -c:v libx264 -preset slow -crf 22 -movflags +faststart "../dashboard-film-$name.mp4"
  echo "file '../dashboard-film-$name.mp4'" >> "$list"
  echo "dashboard-film-$name.mp4"
done
ffmpeg -loglevel error -y -f concat -safe 0 -i "$list" -c copy -movflags +faststart ../dashboard-film.mp4
echo "dashboard-film.mp4"
