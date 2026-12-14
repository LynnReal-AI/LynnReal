"""Build one self-contained Omni 2 Lite DiT from the full ComfyUI conversion.

The modulation tables are specific to H3 Euler/simple, video/audio shifts 12/3.
Each row records an actual time and its GEMM batch shape, including ref2v.
"""
import argparse
import hashlib
import math
import json
import os
from tempfile import TemporaryDirectory
from pathlib import Path
import torch
import torch.nn.functional as F
from safetensors.torch import load_file, save_file
from safetensors import safe_open

STEPS = {"flash3": 3, "flash30": 30, "base": 30, "base8": 8}


def schedule(steps, device):
    # Match ModelSamplingDiscreteFlow.set_parameters and simple_scheduler, including
    # the integer indexing of the 1000-entry grid when steps does not divide 1000.
    grid = torch.arange(1, 1001, dtype=torch.float32) / 1000 * 1000 / 1000
    grid = 12 * grid / (1 + 11 * grid)
    clocks = []
    for i in range(steps):
        sigma = grid[-1 - int(i * (1000.0 / steps))].to(device) * 1000 / 1000
        base = sigma / (12.0 - 11.0 * sigma)
        video = float(1 - sigma)
        audio = float(1 - 3 * base / (1 + 2 * base))
        for refs in ([], [.999], [1.], [.999, 1.]):
            times = sorted({video, audio, *refs})
            if times not in clocks:
                clocks.append(times)
    return clocks


def embed(core, times, device):
    t = torch.tensor(times, device=device, dtype=torch.float32)
    freqs = torch.exp(-math.log(10000.) * torch.arange(128, device=device, dtype=torch.float32) / 128)
    args = t[:, None] * freqs[None]
    x = torch.cat([args.cos(), args.sin()], dim=-1)
    for key in ("time_embedder.proj_in", "time_embedder.proj_out"):
        x = F.linear(x, core[key+".weight"].to(device), core[key+".bias"].to(device))
        if key.endswith("proj_in"):
            x = F.silu(x)
    return F.silu(x.bfloat16())


def compact(rows):
    """Deduplicate only identical BF16 rows. Equal times can differ across GEMM shapes."""
    keep, index, seen = [], [], {}
    for i, row in enumerate(rows):
        key = hashlib.sha256(row.view(torch.uint8).numpy()).digest()
        if key not in seen:
            seen[key] = len(keep)
            keep.append(i)
        index.append(seen[key])
    result = rows[keep].contiguous()
    ids = torch.tensor(index, dtype=torch.long)
    if not torch.equal(result[ids].view(torch.uint8), rows.view(torch.uint8)):
        raise ValueError("Modulation row replay differs")
    return result, ids


def modulation_tables(full, branch, variant, blocks, clocks, device):
    embeddings = [embed(full, times, device) for times in clocks]
    tables = {}
    owners = [f"blocks.{i}" for i in range(blocks)] + ["final_layer"]
    for index, owner in enumerate(owners):
        prefix = owner + ".adaln_proj.linear."
        weight = full.pop(prefix + "weight").to(device)
        bias = full.pop(prefix + "bias").to(device)
        if variant != "base":
            left = branch.pop(prefix + "projection_aux_in").to(device)
            right = branch.pop(prefix + "projection_aux_out").to(device)
        rows = []
        for x in embeddings:
            y = F.linear(x, weight, bias)
            if variant != "base":
                y.add_(F.linear(F.linear(x, left), right))
            rows.append(y)
        table = torch.cat(rows).contiguous()
        if not torch.isfinite(table).all():
            raise ValueError(f"non-finite modulation at {owner}")
        tables["lite." + owner], tables["indices." + owner] = compact(table.cpu())
        if index % 10 == 0:
            print(variant, index, "of", blocks, tuple(table.shape), flush=True)
        del weight, bias, rows, table
    return tables


@torch.inference_mode()
def convert(root, output, variant, device):
    name = "omni2_" + variant + ".safetensors"
    target = output / "diffusion_models" / ("omni2_" + variant + "_lite.safetensors")
    if target.exists():
        raise FileExistsError(target)
    full = load_file(root / "diffusion_models" / name)
    branch = {} if variant == "base" else load_file(root / "lynnreal_projections" / name)
    blocks = 42 if variant.startswith("flash") else 50
    steps = STEPS[variant]
    if len(full) != (791 if blocks == 42 else 535) or len(branch) != (648 if blocks == 42 else 736 if variant == "base8" else 0):
        raise ValueError("Expected complete converted Omni 2 weights")
    clocks = schedule(steps, device)
    tables = modulation_tables(full, branch, variant, blocks, clocks, device)
    core = {k:v for k,v in full.items() if not k.startswith("time_embedder.")}
    if any("adaln_proj" in k for k in (*core, *branch)):
        raise ValueError("Unconverted modulation branch")
    state = {**core, **tables, **{"aux."+k:v for k,v in branch.items()}}
    metadata = {"format":"pt", "omni2_lite":"2", "variant":variant,
                "clocks":json.dumps(clocks), "steps":str(steps)}
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".partial." + str(os.getpid()))
    try:
        save_file(state, temp, metadata=metadata)
        with safe_open(temp, framework="pt", device="cpu") as f:
            if set(f.keys()) != set(state):
                raise ValueError("Incomplete Lite checkpoint")
            for k,v in tables.items():
                if not torch.equal(f.get_tensor(k),v):
                    raise ValueError(k)
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)
    print(variant, "saved", target, target.stat().st_size, "bytes", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", type=Path, help="ComfyUI models directory")
    parser.add_argument("--from-release", type=Path, help="Convert original release packages in temporary storage")
    parser.add_argument("variants", nargs="+", choices=STEPS)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--device", default="cuda")
    args = parser.parse_args()
    output = args.output or args.models
    for v in args.variants:
        if args.from_release is None:
            convert(args.models, output, v, args.device)
        else:
            from convert import convert as prepare_full
            output.mkdir(parents=True, exist_ok=True)
            target = output / "diffusion_models" / f"omni2_{v}_lite.safetensors"
            if target.exists():
                raise FileExistsError(target)
            with TemporaryDirectory(dir=output, prefix=".omni2-") as tmp:
                prepare_full(args.from_release, Path(tmp), v)
                convert(Path(tmp), output, v, args.device)
