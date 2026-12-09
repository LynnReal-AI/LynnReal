"""Load the local model bundles and the projection tensors in their DiT shards."""

from collections import defaultdict
import json
from pathlib import Path

from safetensors import safe_open

BASE_NAME = "LynnReal-Omni-2-base"
ADAPTER_NAME = "Lynnreal-Omni-2-8-step-distil-lora"
FLASH_NAME = "Lynnreal-Omni-2-flash"
FLASH3_NAME = "Lynnreal-Omni-2-flash-3-step-distil"
INDEX = "diffusion_pytorch_model.safetensors.index.json"
RELEASE = Path(__file__).resolve().parents[1]
AUXILIARY_SUFFIXES = (
    (".projection_aux_in", ".lora_A.weight"),
    (".projection_aux_out", ".lora_B.weight"),
)


def read_index(transformer):
    return json.loads((transformer / INDEX).read_bytes())["weight_map"]


def embedded_key(key):
    for suffix, parameter in AUXILIARY_SUFFIXES:
        if key.endswith(suffix):
            return "base_model.model." + key.removesuffix(suffix) + parameter
    return None


def load_projections(role, transformer, torch):
    projections = defaultdict(dict)
    for key, filename in read_index(transformer).items():
        mapped = embedded_key(key)
        if mapped is not None:
            projections[filename][key] = mapped
    parameters = role["params"]
    if {key for lane in projections.values() for key in lane.values()} != set(parameters):
        raise ValueError("Flash projection tensors differ from the transformer topology")
    with torch.no_grad():
        for filename, lane in projections.items():
            with safe_open(transformer / filename, framework="pt", device="cpu") as shard:
                for key, mapped in lane.items():
                    saved, target = shard.get_tensor(key), parameters[mapped]
                    if saved.shape != target.shape or saved.dtype != target.dtype:
                        raise ValueError(f"Unexpected Flash projection layout for {key}")
                    target.copy_(saved)
