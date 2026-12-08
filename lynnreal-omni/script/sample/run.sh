#!/usr/bin/env bash
set -euo pipefail
script="$(cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export PYTHONDONTWRITEBYTECODE=1 TOKENIZERS_PARALLELISM=false
export OMP_NUM_THREADS=4 MALLOC_ARENA_MAX=2 CUDA_MODULE_LOADING=LAZY
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True CUBLAS_WORKSPACE_CONFIG=:4096:8 NCCL_CUMEM_ENABLE=1
exec "${LYNNREAL_PYTHON:-python}" -u "$script/run.py" "$@"
