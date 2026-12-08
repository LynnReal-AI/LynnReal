#!/usr/bin/env bash
set -euo pipefail
script="$(cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec bash "$script/../../run.sh" --task white-without-image --weights Lynnreal-Omni-2-flash-3-step-distil "$@"
