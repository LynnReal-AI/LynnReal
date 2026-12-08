#!/usr/bin/env bash
set -euo pipefail
script="$(cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec bash "$script/run.sh" \
  --weights Lynnreal-Omni-2-8-step-distil-lora \
  --frames 2880 --width 1344 --height 768 --seed 7300 \
  --stream-window-frames 136 --stream-overlap-frames 34 \
  "$@"
