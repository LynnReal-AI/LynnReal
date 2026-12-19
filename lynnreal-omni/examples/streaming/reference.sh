#!/usr/bin/env bash
set -euo pipefail
example="$(cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd -- "$example/../.."
scene=${1:-cafe}
mode=${2:-image}
if [[ $scene != cafe && $scene != lantern ]] || [[ $mode != image && $mode != video ]]; then
  echo "Usage: bash examples/streaming/reference.sh {cafe|lantern} {image|video} [sampler flags]" >&2
  exit 2
fi
if (( $# >= 2 )); then shift 2; else shift "$#"; fi
input="$example/${scene}_input"
if [[ $mode == image ]]; then
  control=(--task ti2v --first-image "$input.png" --resident-blocks 12)
else
  control=(--task ref-video --ref "video:$input.mp4" --resident-blocks 10)
fi
exec bash script/sample/stream.sh "${control[@]}" --prompt-file "$input.txt" \
  --width 1344 --height 768 --frames 1440 --seed 7300 \
  --output "output/${scene}_${mode}.mp4" "$@"
