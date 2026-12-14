"""Convert released reconstruction overrides + Base and Base8 full Comfy weights."""
import argparse
import json
import shutil
from pathlib import Path

import torch
from safetensors.torch import load_file, save_file
from safetensors import safe_open

from convert import name
from convert_lite import modulation_tables

STAGES = {"refiner": [[0., 1.]], "second": [[1 - s, 1.] for s in (.8, 12/17, 12/23)]}


def overlays(package, state):
    folder = package / "reconstruction"
    files = json.loads((folder / "diffusion_pytorch_model.safetensors.index.json").read_text())["weight_map"]
    if len(files) != 300:
        raise ValueError("Expected 300 BF16 reconstruction matrices")

    def read(key):
        with safe_open(folder / files.pop(key), framework="pt") as src:
            value = src.get_tensor(key)
            if value.dtype != torch.bfloat16:
                raise ValueError(key)
            return value

    for i in range(50):
        src = f"transformer_blocks.{i}."
        dst = f"blocks.{i}."
        qkv = torch.cat([read(src + f"attn.to_{part}.weight") for part in "qkv"])
        fc1 = read(src + "ff.net.0.proj.weight")
        for key, tensor in (
            ("attn.qkv_proj", qkv),
            ("attn.out_proj", read(src + "attn.to_out.0.weight")),
            ("mlp.fc1", torch.cat(fc1.chunk(2)[::-1])),
            ("mlp.fc2", read(src + "ff.net.2.weight")),
        ):
            key = dst + key + ".weight"
            if state[key].shape != tensor.shape:
                raise ValueError(key)
            state[key] = tensor
        if i % 10 == 0:
            print("Reconstruction block", i, flush=True)


def detail(package):
    folder = package / "detail_lora"
    cfg = json.loads((folder / "adapter_config.json").read_text())
    raw = load_file(folder / "adapter_model.safetensors")
    if cfg["r"] != 16 or cfg["lora_alpha"] != 16 or len(raw) != 144:
        raise ValueError("Expected the original 16-rank detail adapter")
    for k, v in raw.items():
        owner, suffix = k.removeprefix("base_model.model.").rsplit(".lora_", 1)
        suffix = {"A.weight": "projection_aux_in", "B.weight": "projection_aux_out"}[suffix]
        key = name(owner + "." + suffix)
        if key.endswith(".mlp.fc1.projection_aux_out"):
            v = torch.cat(v.chunk(2)[::-1])
        yield "detail." + key, v


@torch.inference_mode()
def convert(models, package, output, stage, device):
    target = output / f"omni2_{stage}.safetensors"
    if target.exists():
        raise FileExistsError(target)
    variant = "base" if stage == "refiner" else "base8"
    filename = "omni2_" + variant + ".safetensors"
    full = load_file(models / "diffusion_models" / filename)
    branch = {} if variant == "base" else load_file(models / "lynnreal_projections" / filename)
    clocks = STAGES[stage]
    tables = modulation_tables(full, branch, variant, 50, clocks, device)
    state = dict(tables)
    if stage == "refiner":
        state.update((k, v) for k, v in full.items() if not k.startswith("time_embedder."))
        overlays(package, state)
    else:
        state.update(detail(package))
    meta = dict(format="pt", omni2_lite="2", variant=stage,
                clocks=json.dumps(clocks), steps=str(len(clocks)))
    tmp = target.with_suffix(".partial")
    save_file(state, tmp, metadata=meta)
    with safe_open(tmp, framework="pt") as src:
        if set(src.keys()) != set(state) or any(not torch.equal(src.get_tensor(k), v)
                                                for k, v in tables.items()):
            raise ValueError("Incomplete or incorrect modulation tables")
    tmp.replace(target)
    print(target, target.stat().st_size, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", type=Path, help="Full ComfyUI conversion (base and base8)")
    parser.add_argument("package", type=Path, help="Original upscale-Regenerate folder")
    parser.add_argument("--output", type=Path, help="Destination models root")
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--stage", choices=list(STAGES))
    args = parser.parse_args()
    torch.set_num_threads(min(torch.get_num_threads(), 6))
    output = (args.output or args.models) / "diffusion_models/omni2_1080p"
    output.mkdir(parents=True, exist_ok=True)
    for stage in ([args.stage] if args.stage else ["second", "refiner"]):
        convert(args.models, args.package, output, stage, args.device)
        if stage == "refiner":
            src = args.package / "latent_upsampler"
            record = json.loads((src / "provenance.json").read_text())
            for file in ("provenance.json", Path(record["filename"]).name):
                shutil.copyfile(src / file, output / file)
