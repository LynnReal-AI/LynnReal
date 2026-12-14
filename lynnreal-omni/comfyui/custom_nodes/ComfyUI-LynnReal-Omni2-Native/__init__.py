"""Native ComfyUI helpers for Omni 2. All sampling stays in the host graph."""
from pathlib import Path
from collections import defaultdict

import torch
import torch.nn.functional as F
import folder_paths
from safetensors import safe_open

from .flash import FlashCompression


def chunked(fn, x):
    # Keep each W8A8 activation and output below the kernel's 32-bit index limit.
    if x.ndim != 2 or x.size(0) <= 16384:
        return fn(x)
    out = None
    for i, part in enumerate(x.split(16384)):
        y = fn(part)
        if out is None:
            out = y.new_empty(x.size(0), y.size(-1))
        out[i*16384:i*16384+len(part)] = y
    return out


def projected(original, branches):
    def forward(x):
        # Independent Q/K/V updates target slices of ComfyUI's fused projection.
        pairs = [(part, a.to(x.device), b.to(x.device)) for part, a, b in branches]

        def run(z):
            y = original(z)
            low = z.to(torch.bfloat16)
            for part, a, b in pairs:
                target = y if part is None else y.tensor_split(3, dim=-1)[part]
                target.add_(F.linear(F.linear(low, a), b).to(y.dtype))
            return y
        return chunked(run, x)
    return forward


def mlp_forward(mlp):
    def run(x):
        # linear_input_act would fuse the activation into the INT8 quantizer and
        # skip fc2.forward, including the full-precision low-rank branch.
        gate, up = mlp.fc1(x).chunk(2, -1)
        return mlp.fc2(F.silu(gate).mul_(up))

    def forward(x):
        return chunked(run, x)
    return forward


def read_pairs(path, variant):
    with safe_open(path, framework="pt", device="cpu") as f:
        if f.metadata().get("omni2") != variant:
            raise ValueError("Mismatched Omni 2 projection weights")
        return group_pairs({key: f.get_tensor(key) for key in f.keys()})


def group_pairs(tensors):
    pairs = defaultdict(list)
    keys = set(tensors)
    for key in sorted(tensors):
        if key not in keys:
            continue
        owner, suffix = key.rsplit(".", 1)
        left, right = (("flash_refiner_a", "flash_refiner_b") if suffix.startswith("flash_refiner")
                       else ("projection_aux_in", "projection_aux_out"))
        a, b = owner + "." + left, owner + "." + right
        keys.remove(a)
        keys.remove(b)
        part = None
        if owner.endswith((".to_q", ".to_k", ".to_v")):
            part = "qkv".index(owner[-1])
            owner = owner[:-4] + "qkv_proj"
        pairs[owner].append((part, tensors[a], tensors[b]))
    return pairs


class Projections:
    CATEGORY = "LynnReal/Omni 2"
    RETURN_TYPES = ("MODEL",)
    FUNCTION = "apply"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"model": ("MODEL",), "variant": (["flash3", "flash30", "base8"],)}}

    def apply(self, model, variant):
        core = model.model.diffusion_model
        if len(core.blocks) != (50 if variant == "base8" else 42):
            raise ValueError("Select the matching Omni 2 diffusion model and projections")
        path = Path(folder_paths.models_dir) / "lynnreal_projections" / ("omni2_" + variant + ".safetensors")
        patches = read_pairs(path, variant)
        patched = model.clone()
        for owner, pairs in patches.items():
            layer = core.get_submodule(owner)
            for part, a, b in pairs:
                if (a.shape[1], b.shape[0] * (1 if part is None else 3)) != (layer.in_features, layer.out_features):
                    raise ValueError(f"Projection shape mismatch at {owner}")
            patched.add_object_patch("diffusion_model." + owner + ".forward", projected(layer.forward, pairs))
        for i, block in enumerate(core.blocks):
            patched.add_object_patch(f"diffusion_model.blocks.{i}.mlp.forward", mlp_forward(block.mlp))
        return (patched,)


class TrimAV:
    CATEGORY = "LynnReal/Omni 2"
    RETURN_TYPES = ("IMAGE", "AUDIO")
    FUNCTION = "trim"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"images": ("IMAGE",), "audio": ("AUDIO",),
                             "seconds": ("FLOAT", {"default": 15., "min": 0.21, "max": 150., "forceInput": True})}}

    def trim(self, images, audio, seconds):
        frames = round(seconds * 24)
        n = round(frames * audio["sample_rate"] / 24)
        if len(images) < frames or audio["waveform"].size(-1) < n:
            raise ValueError("Decoded audio or video shorter than requested duration")
        return images[:frames], dict(audio, waveform=audio["waveform"][..., :n])


from .lite import LiteLoader, LightVAELoader
from .whitebox import FirstFrameStructure, StructureFrames, StructureCondition, StructureNoise

NODE_CLASS_MAPPINGS = {
    "LynnRealOmni2FirstFrameStructure": FirstFrameStructure,
    "LynnRealOmni2StructureFrames": StructureFrames,
    "LynnRealOmni2StructureCondition": StructureCondition,
    "LynnRealOmni2StructureNoise": StructureNoise,
    "LynnRealOmni2LiteLoader": LiteLoader,
    "LynnRealOmni2LightVAE": LightVAELoader,
    "LynnRealOmni2Projections": Projections,
    "LynnRealOmni2FlashCompression": FlashCompression,
    "LynnRealOmni2TrimAV": TrimAV,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "LynnRealOmni2FirstFrameStructure": "Omni 2 · First frame + whitebox",
    "LynnRealOmni2StructureFrames": "Omni 2 · Whitebox frames (24 fps)",
    "LynnRealOmni2StructureCondition": "Omni 2 · Whitebox conditioning",
    "LynnRealOmni2StructureNoise": "Omni 2 · Whitebox noise",
    "LynnRealOmni2LiteLoader": "Omni 2 · Lite diffusion model",
    "LynnRealOmni2LightVAE": "Omni 2 · Light VAE",
    "LynnRealOmni2Projections": "Omni 2 · LoRA / Flash projections",
    "LynnRealOmni2FlashCompression": "Omni 2 · Flash token compression",
    "LynnRealOmni2TrimAV": "Omni 2 · Trim video & audio (24 fps)",
}

# Source checkout shares the original inference helpers. ZIPs bundle them locally.
if not (Path(__file__).parent / "upscale_core.py").is_file():
    __path__.append(str(Path(__file__).resolve().parents[3] / "model"))

from .refiner import Toggle, SecondToggle, Refiner, SecondPass, Crop1080

WEB_DIRECTORY = "./web"
for cls, title in (
    (Toggle, "1080p Refiner switch"), (SecondToggle, "Second pass switch"),
    (Refiner, "1080p Refiner · 1 step"), (SecondPass, "Whitebox second pass · 3 steps"),
    (Crop1080, "1080p canvas crop"),
):
    key = "LynnRealOmni2" + cls.__name__
    NODE_CLASS_MAPPINGS[key] = cls
    NODE_DISPLAY_NAME_MAPPINGS[key] = "Omni 2 · " + title
