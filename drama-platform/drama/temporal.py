"""Replace H3's timestep-dependent projections with exact schedule tables."""
import hashlib
import json
import os
import tempfile
from pathlib import Path
from types import MethodType

import torch
from torch import nn

from .placement import module_bytes


class StepProjection(nn.Module):
    def __init__(self, cursor, tables, dtype=None):
        super().__init__()
        self.cursor = cursor
        self.tables = tables
        if dtype is not None:
            self.register_buffer("weight", torch.empty(0, dtype=dtype), persistent=False)

    def forward(self, value):
        return self.tables[self.cursor.step]


class StepCursor:
    step = 0


CLOCK_MODULES = ("time_proj", "time_embedder", "delta_embedding")


def is_temporal(name):
    parts = name.split(".")
    return (
        parts[0] in CLOCK_MODULES
        or parts[:2] == ["norm_out", "linear"]
        or len(parts) >= 3 and parts[0] == "transformer_blocks" and parts[2] == "adaln_proj"
    )


def install_clock(core, cursor, clocks, embeddings):
    def time_condition(self, timestep, r_timestep=None, *, parameter_dtype):
        clock = clocks[cursor.step]
        if timestep is not clock and not torch.equal(timestep, clock):
            raise ValueError("Cached AdaLN clock differs from the inference schedule")
        if r_timestep is not None and r_timestep is not timestep and not torch.equal(timestep, r_timestep):
            raise ValueError("Cached AdaLN requires diagonal AnyFlow clocks")
        return embeddings[cursor.step]

    core._time_condition = MethodType(time_condition, core)
    for name in CLOCK_MODULES:
        if hasattr(core, name):
            delattr(core, name)


def prune_timestep_projections(core, forwards, device, capture=False):
    from solarwm.backends.minimax_h3.model import get_parameter_dtype

    cursor = StepCursor()
    clocks = [item["timestep"] for item in forwards]
    clock_modules = [module for name in CLOCK_MODULES if (module := getattr(core, name, None)) is not None]
    removed = sum(module_bytes(module) for module in clock_modules)
    for module in clock_modules:
        module.to(device)
    saved = {}

    def capture_series(name, series):
        saved[name] = torch.cat([tensor.reshape(-1) for tensor in series]).cpu()

    with torch.no_grad(), torch.autocast(device.type, dtype=torch.bfloat16):
        embeddings = [core._time_condition(clock, clock if core.uses_anyflow else None,
                                           parameter_dtype=get_parameter_dtype) for clock in clocks]
        if capture:
            capture_series("00-embedding", embeddings)
        for index, block in enumerate(core.transformer_blocks):
            projection = block.adaln_proj
            removed += module_bytes(projection)
            projection.to(device)
            tables = [projection(embedding) for embedding in embeddings]
            if capture:
                capture_series(f"01-block-{index:03}", (torch.cat(parts, dim=-1) for parts in tables))
            block.adaln_proj = StepProjection(cursor, tables)
            del projection
        output = core.norm_out.linear
        removed += module_bytes(output)
        output.to(device)
        dtype = output.weight.dtype
        tables = [output(torch.nn.functional.silu(embedding).to(dtype)) for embedding in embeddings]
        if capture:
            capture_series("02-output", tables)
        core.norm_out.linear = StepProjection(cursor, tables, dtype=dtype)
    install_clock(core, cursor, clocks, embeddings)
    return cursor, removed, saved


def cache_path(directory, checkpoint, identity, runtime, device, forwards, *, adapter=None):
    from solarwm.backends.minimax_h3 import model
    from diffusers.models.transformers import transformer_minimax_h3

    files = [Path(__file__), Path(model.__file__), Path(transformer_minimax_h3.__file__),
             checkpoint / "transformer/config.json", adapter or checkpoint / "student/adapter_model.safetensors"]
    index = checkpoint / "transformer/diffusion_pytorch_model.safetensors.index.json"
    weight_map = json.loads(index.read_bytes())["weight_map"]
    files.append(index)
    files.extend(checkpoint / "transformer" / shard for shard in sorted(
        {shard for key, shard in weight_map.items() if is_temporal(key)}
    ))
    stats = [(p.name, s.st_size, s.st_ino, s.st_mtime_ns, s.st_ctime_ns) for p in files if (s := p.stat())]
    precision = (torch.backends.cuda.matmul.allow_tf32, torch.backends.cuda.matmul.allow_bf16_reduced_precision_reduction)
    key = (identity, runtime, torch.__version__, torch.version.cuda, torch.cuda.get_device_name(device),
           torch.cuda.get_device_capability(device), precision, os.getenv("CUBLAS_WORKSPACE_CONFIG"), stats)
    digest = hashlib.sha256(json.dumps(key, sort_keys=True).encode())
    for kwargs in forwards:
        clock = kwargs["timestep"].detach().cpu()
        digest.update(str((clock.shape, clock.dtype)).encode())
        digest.update(clock.contiguous().view(torch.uint8).numpy().tobytes())
    return Path(directory) / f"{digest.hexdigest()}.safetensors"


def save_tables(path, tables, removed):
    from safetensors.torch import save_file

    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".tables-")
    os.close(fd)
    try:
        save_file(tables, temporary, metadata={"key": path.stem, "removed": str(removed)})
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def install_tables(core, path, forwards, device):
    from math import prod

    from safetensors import safe_open

    clocks = [kwargs["timestep"] for kwargs in forwards]
    cursor = StepCursor()
    with safe_open(str(path), framework="pt", device="cpu") as saved:
        metadata = saved.metadata()
        if metadata["key"] != path.stem:
            raise ValueError("AdaLN table identity differs from its cache key")

        def series(name, shapes, dtype):
            value = saved.get_tensor(name)
            lengths = [prod(shape) for shape in shapes]
            if value.shape != (sum(lengths),) or value.dtype != dtype:
                raise ValueError(f"Cached {name} projection has the wrong shape or dtype")
            return [piece.view(shape) for piece, shape in zip(value.to(device).split(lengths), shapes, strict=True)]

        width = core.config.time_embed_dim
        embeddings = series("00-embedding", [(*clock.shape, width) for clock in clocks], torch.float32)
        for index, block in enumerate(core.transformer_blocks):
            width = block.adaln_proj.hidden_size * 6
            modalities = block.adaln_proj.linear.out_features // width
            shapes = [(clock.numel() * modalities, width) for clock in clocks]
            tables = [value.chunk(6, dim=-1) for value in series(f"01-block-{index:03}", shapes, torch.bfloat16)]
            block.adaln_proj = StepProjection(cursor, tables)
        width = core.norm_out.linear.out_features
        tables = series("02-output", [(*clock.shape, width) for clock in clocks], torch.bfloat16)
        core.norm_out.linear = StepProjection(cursor, tables, dtype=torch.bfloat16)
    install_clock(core, cursor, clocks, embeddings)
    return cursor, int(metadata["removed"])


def reuse_request_features(core, inputs, alternate_text=None):
    """Hoist RoPE and the text refiner out of the native denoising loop."""
    from solarwm.backends.minimax_h3.model import get_parameter_dtype

    positions = inputs["position_ids"]
    text = inputs["encoder_hidden_states"]
    embeddings = (text,) if alternate_text is None or alternate_text is text else (text, alternate_text)
    features = {}
    refinements = {}
    with torch.no_grad(), torch.autocast(positions.device.type, dtype=torch.bfloat16):
        rotary = core.rope(positions)
        for value in embeddings:
            projected = core.context_embedder(value.to(get_parameter_dtype(core.context_embedder)))
            features[id(value)] = value, projected
            refinements[id(projected)] = core.token_refiner(projected)
    original_rope = core.rope.forward
    original_context = core.context_embedder.forward
    original_refiner = core.token_refiner.forward

    def rope(value, *args, **kwargs):
        return rotary if value is positions and not args and not kwargs else original_rope(value, *args, **kwargs)

    def context(value, *args, **kwargs):
        feature = features.get(id(value))
        if feature is not None and value is feature[0] and not args and not kwargs:
            return feature[1]
        return original_context(value, *args, **kwargs)

    def refiner(value, *args, **kwargs):
        if not args and not kwargs and id(value) in refinements:
            return refinements[id(value)]
        return original_refiner(value, *args, **kwargs)

    core.rope.forward = rope
    core.context_embedder.forward = context
    core.token_refiner.forward = refiner
