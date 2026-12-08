"""Load the exact BF16 projection state for the Omni 2 eight-step sampler."""

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import hashlib
import json
from pathlib import Path
import zlib

import numpy as np
from safetensors import safe_open
import torch


def projection_configuration(package, relative_manifest, adapter_rank):
    package = package.resolve(strict=True)
    relative = Path(relative_manifest)
    if relative.is_absolute():
        raise ValueError("Projection state must be relative to the model package")
    manifest = (package / relative).resolve(strict=True)
    if not manifest.is_relative_to(package):
        raise ValueError("Projection state must stay inside the model package")
    specification = json.loads(manifest.read_text())
    rank = specification["rank"]
    if specification["version"] != 1 or not 0 < rank < adapter_rank:
        raise ValueError("Unsupported projection state format")
    files = defaultdict(list)
    for key, item in specification["parameters"].items():
        name = Path(item["file"])
        if len(name.parts) != 1 or name.suffix != ".safetensors":
            raise ValueError("Projection shards must be sibling Safetensors files")
        shard = (manifest.parent / name).resolve(strict=True)
        if not shard.is_relative_to(manifest.parent):
            raise ValueError("Projection shards must stay inside the state directory")
        files[shard].append((key, item))
    if not files or not all(path.is_file() for path in files):
        raise FileNotFoundError("Projection state shards are incomplete")
    return rank, files


def raw_bytes(tensor):
    return tensor.detach().cpu().contiguous().view(torch.uint8).numpy()


def restore_projection(base, packed, info):
    """Recover projection bits and reject a base with a different checksum."""
    raw = raw_bytes(base)
    if raw.nbytes != info["bytes"] or hashlib.sha256(raw).hexdigest() != info["base_sha256"]:
        raise ValueError("The projection state needs the original Omni 2 base tensor")
    buffer = zlib.decompress(packed.numpy())
    order = base.element_size()
    if order != info["element_size"] or len(buffer) != raw.nbytes:
        raise ValueError("Projection state cannot be read in the current tensor dtype")
    delta = np.frombuffer(buffer, dtype=np.uint8).reshape(order, -1).T
    result = np.bitwise_xor(raw.reshape(-1, order), delta).reshape(raw.shape)
    if hashlib.sha256(result).hexdigest() != info["replay_sha256"]:
        raise ValueError("Projection state failed its tensor checksum")
    return torch.from_numpy(result).view(base.dtype).reshape(base.shape)


@torch.no_grad()
def load_projection_file(parameters, source):
    path, rows = source
    with safe_open(path, framework="pt", device="cpu") as state:
        if set(state.keys()) != {key for key, _ in rows}:
            raise ValueError(f"Unexpected tensor names in {path.name}")
        for key, info in rows:
            tensor = parameters[key]
            tensor.copy_(restore_projection(tensor, state.get_tensor(key), info))


@torch.no_grad()
def configure_projections(role, adapter, rank, files):
    """Keep a rank-sized adapter branch and restore its BF16 projections."""
    with safe_open(adapter, framework="pt", device="cpu") as state:
        if set(state.keys()) != set(role["params"]):
            raise ValueError("The adapter does not cover every expected projection")
        for key, target in role["params"].items():
            source = state.get_slice(key)
            if ".lora_A." in key:
                value = source[:rank]
            elif ".lora_B." in key:
                value = source[:, :rank]
            else:
                raise ValueError(f"Unrecognized adapter parameter {key}")
            if target.shape != value.shape or target.dtype != value.dtype:
                raise ValueError(f"Adapter tensor has the wrong shape or dtype at {key}")
            target.copy_(value)
    core = role["model"].get_base_model()
    parameters = {
        name.replace(".base_layer.", "."): tensor for name, tensor in core.named_parameters()
        if not any(part.startswith("lora_") for part in name.split("."))
    }
    load = partial(load_projection_file, parameters)
    with ThreadPoolExecutor(max_workers=4) as workers:
        for _ in workers.map(load, files.items()):
            pass
