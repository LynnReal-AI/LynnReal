#!/usr/bin/env bash
set -euo pipefail
script="$(cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec bash "$script/../../run.sh" --task white-with-image --weights LynnReal-Omni-2-base "$@"
