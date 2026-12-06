#!/bin/bash
# Two-pass re-encode a rendered edit so it fits under MAX_MB (Drive connector upload limit ~7.5 MB).
# usage: pipeline/fit_size.sh in.mp4 out.mp4 [MAX_MB=7.1]
set -e
in=$1; out=$2; max=${3:-7.1}
dur=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$in")
vk=$(python3 -c "print(int(($max*8*1024*1024/ $dur - 128000)/1000))")
tmp=$(mktemp -d)
ffmpeg -loglevel error -y -i "$in" -c:v libx264 -preset medium -b:v ${vk}k -pass 1 -passlogfile $tmp/p -an -f mp4 /dev/null
ffmpeg -loglevel error -y -i "$in" -c:v libx264 -preset medium -b:v ${vk}k -pass 2 -passlogfile $tmp/p -c:a aac -b:a 128k -movflags +faststart "$out"
rm -rf $tmp
