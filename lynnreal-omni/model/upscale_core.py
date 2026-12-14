"""Shared 1080p latent lift, text conditioning and shifted schedule."""
import hashlib
import json
from pathlib import Path
import re

import torch
from safetensors.torch import load_file

VIDEO_SHIFT = 12


@torch.no_grad()
def lift_latent(latent, target, folder):
    if __package__:
        from . import lbh_backbone as backbone
    else:
        import lbh_backbone as backbone

    record = json.loads((folder / "provenance.json").read_text())
    source = folder / Path(record["filename"]).name
    with source.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if not record["verified"] or digest != record["sha256"]:
        raise ValueError("The frozen LBH upsampler does not match its source")
    weights = backbone._extract_upscaler_sd(load_file(source, device="cpu"))
    architecture = backbone._detect_arch(weights)
    if architecture["in_channels"] != 24 or latent.ndim != 5 or latent.shape[1] != 24:
        raise ValueError("Expected 24-channel H3 pipeline latents")
    with torch.device("meta"):
        model = backbone.LatentResizer3D(**architecture)
    model.load_state_dict(weights, strict=True, assign=True)
    model = model.to(device=latent.device, dtype=torch.bfloat16).eval().requires_grad_(False)
    height, width = target
    scale = (height / latent.shape[-2] + width / latent.shape[-1]) / 2
    normalized = latent.to(dtype=torch.bfloat16)
    mean = normalized.new_tensor(backbone.LATENTS_MEAN).view(1, 24, 1, 1, 1)
    std = normalized.new_tensor(backbone.LATENTS_STD).view(1, 24, 1, 1, 1)
    lifted = model((normalized - mean) / std, scale=scale,
                   target_size=(latent.shape[2], height, width), enable_chunking=False)
    return (lifted * std + mean).to(latent)


def repair_caption(prompt):
    sections = re.split(r"(?im)^\s*(integrated_multimodal_description|detailed_description|"
                        r"subject_definitions|overall_soundscape|non_diegetic_music):\s*", prompt)
    fields = dict(zip(sections[1::2], sections[2::2]))
    content = fields.get("integrated_multimodal_description") or fields.get("detailed_description") or prompt
    content = re.sub(r"<(?:Picture|Video|Audio|Subject)\s+\d+>", "", content, flags=re.I).strip()
    return ("integrated_multimodal_description: " + content +
            " Restore coherent geometry, finished materials and natural detail while preserving scene "
            "motion, identities, subject count and camera trajectory.\n\n"
            "overall_soundscape: N/A\n\nnon_diegetic_music: N/A")


def white_regeneration_caption(prompt):
    sections = re.split(r"(?im)^\s*(integrated_multimodal_description|subject_definitions|summary|"
                        r"retention_analysis|detailed_description|overall_soundscape|non_diegetic_music):\s*",
                        prompt)
    fields = {key.lower(): text.strip() for key, text in zip(sections[1::2], sections[2::2])}
    if "integrated_multimodal_description" in fields and not re.search(
        r"<(?:Picture|Video|Audio|Subject)\s+\d+>", prompt, flags=re.I
    ):
        return prompt
    definitions = fields.get("subject_definitions", "")
    subject = re.search(r"<Subject\s+\d+>", definitions, flags=re.I)
    appearance = definitions[subject.start():] if subject else ""
    action = (fields.get("integrated_multimodal_description") or fields.get("detailed_description")
              or fields.get("summary") or prompt)
    text = "\n".join(part for part in (appearance, action) if part)
    text = re.sub(r"<(Subject\s+\d+)>", r"\1", text, flags=re.I)
    text = re.sub(r"<(?:Picture|Video|Audio)\s+\d+>", "the existing shot", text, flags=re.I)
    return ("integrated_multimodal_description: " + text.strip() +
            " Preserve the framing, motion and contacts. Render continuous finished materials and natural detail.\n\n"
            "overall_soundscape: N/A\n\nnon_diegetic_music: N/A")


REGENERATION_STEPS = (3, 4, 6, 8)


def shifted_sigma(strength):
    """Map a fraction of the unshifted schedule to the actual latent noise coefficient."""
    if not 0 < strength <= 1:
        raise ValueError("Base noise strength must be in (0, 1]")
    return VIDEO_SHIFT * strength / (1 + (VIDEO_SHIFT - 1) * strength)


def schedule(sigma, steps=3, kind="respace"):
    """Return the shifted video sigmas used with the diagonal Euler update."""
    if not 0 < sigma <= 1:
        raise ValueError("Regeneration sigma must be in (0, 1]")
    if steps not in REGENERATION_STEPS:
        raise ValueError(f"Regeneration forwards must be one of {REGENERATION_STEPS}")
    if kind == "native-tail":
        interior = [shifted_sigma(i / 8) for i in range(7, 0, -1)]
        available = [point for point in interior if point < sigma - 1e-6]
        if len(available) < steps - 1:
            raise ValueError(f"The native 8-step grid has only {len(available)+1} forwards available at sigma {sigma:.4f}")
        return (sigma, *available[-(steps-1):], 0.)
    if kind != "respace":
        raise ValueError(f"Unknown regeneration schedule {kind}")
    raw = sigma / (VIDEO_SHIFT - (VIDEO_SHIFT - 1) * sigma)
    return tuple(shifted_sigma(raw * remaining / steps) if remaining else 0.
                 for remaining in range(steps, -1, -1))
