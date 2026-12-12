"""Replay actual H3 time embedding and modulation against a Lite checkpoint.

Run with the ComfyUI Python, on the device used for conversion. Arguments:
ComfyUI checkout, full models folder, Lite diffusion_models folder, variants.
"""
import argparse
import json
import sys
from pathlib import Path

import torch
import torch.nn as nn
from safetensors import safe_open


@torch.inference_mode()
def replay(args, variant):
    from comfy.ldm.minimax.model import TimeEmbedder, AdalnProj
    name = "omni2_" + variant
    full = args.models / "diffusion_models" / (name + ".safetensors")
    aux = args.models / "lynnreal_projections" / full.name
    lite = args.lite / (name + "_lite.safetensors")
    device = args.device
    with safe_open(lite, framework="pt", device="cpu") as f, safe_open(full, framework="pt", device="cpu") as raw:
        assert f.metadata()["variant"] == variant
        groups = json.loads(f.metadata()["clocks"])
        assert not any("adaln_proj" in k or "time_embedder" in k for k in f.keys())
        embedder = TimeEmbedder(256, 5376, 2688, operations=nn).to(device)
        embedder.load_state_dict({k[14:]: raw.get_tensor(k) for k in raw.keys() if k.startswith("time_embedder.")})
        times = [embedder(torch.tensor(g, device=device)).bfloat16() for g in groups]
        blocks = 42 if variant.startswith("flash") else 50
        tested = list(range(blocks)) if args.all_blocks else [0, blocks // 2, blocks - 1]
        owners = ["blocks." + str(i) for i in tested] + ["final_layer"]
        for owner in owners:
            prefix = owner + ".adaln_proj.linear."
            expand, modalities = (2, 1) if owner == "final_layer" else (6, 3)
            with torch.device("meta"):
                proj = AdalnProj(2688, 5376, expand, modalities, operations=nn)
            proj.linear.load_state_dict({key:raw.get_tensor(prefix + key).to(device)
                                         for key in ("weight", "bias")}, assign=True)
            if variant != "base":
                with safe_open(aux, framework="pt", device="cpu") as branch:
                    left = branch.get_tensor(prefix+"projection_aux_in").to(device)
                    right = branch.get_tensor(prefix+"projection_aux_out").to(device)
                def update(module, xs, output):
                    return output + nn.functional.linear(nn.functional.linear(xs[0], left), right)
                proj.linear.register_forward_hook(update)
            table = f.get_tensor("lite." + owner)
            index = f.get_tensor("indices." + owner)
            expected = torch.cat([torch.cat(proj(t), dim=1).reshape(len(t), -1) for t in times]).cpu()
            torch.testing.assert_close(expected, table[index], atol=0, rtol=0)
            del proj
        print(variant, len(owners), "layers,", len(groups), "time groups, BF16 exact", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("models", type=Path)
    parser.add_argument("lite", type=Path)
    parser.add_argument("variants", nargs="+")
    parser.add_argument("--all-blocks", action="store_true")
    parser.add_argument("--device", default="cuda")
    args = parser.parse_args()
    sys.path.insert(0, str(args.checkout.resolve()))
    sys.argv = [sys.argv[0]]
    import comfy.ops
    for variant in args.variants:
        replay(args, variant)
