"""One-time, offline conversion from Omni 2 release shards to ComfyUI H3 weights."""
import argparse
from pathlib import Path
import json
import os
import sys

import torch
from safetensors.torch import load_file, save_file

PACKAGES = {
    "base": "LynnReal-Omni-2-base",
    "base8": "Lynnreal-Omni-2-8-step-distil-lora",
    "flash30": "Lynnreal-Omni-2-flash",
    "flash3": "Lynnreal-Omni-2-flash-3-step-distil",
}
HEADS = dict(zip(
    "proj_in audio_proj_in context_embedder time_embedder.linear_1 time_embedder.linear_2 proj_out audio_proj_out norm_out.norm norm_out.linear".split(),
    "video_patch_proj audio_patch_proj condition_proj time_embedder.proj_in time_embedder.proj_out final_layer.video_out final_layer.audio_out final_layer.norm final_layer.adaln_proj.linear".split()
))


def name(key):
    for before, after in HEADS.items():
        if key.startswith(before + "."):
            return after + key[len(before):]
    if not key.startswith(("transformer_blocks.", "token_refiner.")):
        raise KeyError(key)
    return (key.replace("transformer_blocks.", "blocks.").replace("refiner_blocks.", "blocks.")
            .replace(".attn.norm_q.", ".attn.q_norm.").replace(".attn.norm_k.", ".attn.k_norm.")
            .replace(".attn.to_out.0.", ".attn.out_proj.").replace(".ff.net.0.proj.", ".mlp.fc1.")
            .replace(".ff.net.2.", ".mlp.fc2."))


def prepare_adapter(package, raw):
    # Reconstruct the BF16 replay checkpoint before fusing QKV or swapping SwiGLU.
    roots = Path(__file__).resolve().parents
    helpers = next((root / "model" for root in (roots[2], roots[3])
                    if (root / "model/projection_precision.py").is_file()), None)
    if helpers is None:
        raise FileNotFoundError("Keep model/projection_precision.py alongside the ComfyUI package")
    sys.path.insert(0, str(helpers))
    from projection_precision import projection_configuration, restore_projection
    from safetensors import safe_open
    config = json.loads((package / "omni2_config.json").read_text())
    rank, files = projection_configuration(package, config["projection_state"], config["rank"])
    for path, rows in files.items():
        with safe_open(path, framework="pt", device="cpu") as f:
            for key, info in rows:
                raw[key] = restore_projection(raw[key], f.get_tensor(key), info)
    for key, t in load_file(package / config["adapter"]).items():
        key = key.removeprefix("base_model.model.")
        if key.endswith(".lora_A.weight"):
            raw[key.removesuffix(".lora_A.weight") + ".projection_aux_in"] = t[:rank].contiguous()
        elif key.endswith(".lora_B.weight"):
            raw[key.removesuffix(".lora_B.weight") + ".projection_aux_out"] = t[:, :rank].contiguous()
        else:
            raise KeyError(key)


def write(path, state, variant):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".partial." + str(os.getpid()))
    save_file(state, temp, metadata={"format": "pt", "omni2": variant})
    temp.replace(path)
    print(path, len(state), path.stat().st_size, flush=True)


@torch.no_grad()
def convert(root, output, variant):
    flash = variant.startswith("flash")
    package = root / PACKAGES[variant]
    transformer = (root / PACKAGES["base"] if variant == "base8" else package) / "transformer"
    config = json.loads((transformer / "config.json").read_text())
    index = json.loads((transformer / "diffusion_pytorch_model.safetensors.index.json").read_text())["weight_map"]
    raw = {}
    for shard in sorted(set(index.values())):
        raw.update(load_file(transformer / shard))
    if raw.keys() != index.keys() or config["num_layers"] != (42 if flash else 50):
        raise ValueError("Unexpected transformer inventory")
    if variant == "base8":
        prepare_adapter(package, raw)

    state, branch = {}, {}
    quant = torch.tensor(list(b'{"format":"int8_tensorwise"}'), dtype=torch.uint8)
    for key in sorted(list(raw)):
        if key not in raw:
            continue
        value = raw.pop(key)
        dst = name(key)
        if dst.endswith((".projection_aux_out", ".flash_refiner_b", ".weight")) and ".mlp.fc1." in dst:
            value = torch.cat(value.chunk(2, 0)[::-1], 0)
        if dst.endswith((".projection_aux_in", ".projection_aux_out", ".flash_refiner_a", ".flash_refiner_b")):
            # Q, K and V have independent low-rank inputs. Keep each pair separate.
            branch[dst] = value
            continue
        if dst.endswith(".attn.to_k.weight"):
            prefix = key.removesuffix("k.weight")
            value = torch.cat((raw.pop(prefix + "q.weight"), value, raw.pop(prefix + "v.weight")))
            dst = dst.replace(".to_k.", ".qkv_proj.")
        if flash and dst.startswith("blocks.") and dst.endswith((
                "attn.qkv_proj.weight", "attn.out_proj.weight", "mlp.fc1.weight", "mlp.fc2.weight")):
            # The projection branch must stay BF16, outside the W8A8 matmul.
            out = torch.empty_like(value, dtype=torch.int8)
            scale = torch.empty((len(value), 1), dtype=torch.float32)
            for i, rows in enumerate(value.split(1024)):
                x = rows.bfloat16().float()
                s = x.abs().amax(-1, keepdim=True).clamp_min_(1e-8).mul_(1.0 / 127)
                scale[i*1024:i*1024+len(x)] = s
                out[i*1024:i*1024+len(x)] = x.div_(s).round_().clamp_(-127,127)
            state[dst + "_scale"] = scale
            state[dst.removesuffix("weight")+"comfy_quant"] = quant.clone()
            value = out
        state[dst] = value
    state["rope.inv_freq"] = config["rope_theta"] ** (-torch.arange(config["rope_freq_dim"], dtype=torch.float64) / config["rope_freq_dim"])
    state["rope.inv_freq"] = state["rope.inv_freq"].float()
    if len(state) != (455 + 2*42*4 if flash else 535) or len(branch) != (648 if flash else 736 if variant == "base8" else 0):
        raise ValueError((len(state),len(branch)))
    filename = "omni2_" + variant + ".safetensors"
    if branch:
        write(output / "lynnreal_projections" / filename, branch, variant)
    write(output / "diffusion_models" / filename, state, variant)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("models", type=Path)
    parser.add_argument("variants", nargs="+", choices=PACKAGES)
    args = parser.parse_args()
    for variant in args.variants:
        print("Converting", variant, flush=True)
        convert(args.release, args.models, variant)
