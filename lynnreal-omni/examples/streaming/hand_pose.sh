#!/usr/bin/env bash
set -euo pipefail
example="$(cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
omni="$(cd -- "$example/../.." && pwd)"
assets="$omni/../lynnreal-hand/examples/06"
cd -- "$omni"
exec bash script/sample/stream.sh --stream-mode v2v --task hand-pose \
  --prompt-file "$example/hand_pose.txt" \
  --ref "image:$assets/image.png" --ref "aligned-video:$assets/hand.mp4" \
  --width 1344 --height 768 --frames 240 --seed 7300 --no-prompt-rewrite \
  --stream-history-noise 0.10 --stream-audio-overlap 20 \
  --output output/stream_hand_pose.mp4 "$@"
