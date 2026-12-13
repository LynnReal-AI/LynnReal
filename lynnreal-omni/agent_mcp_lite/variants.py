"""One diffusion checkpoint, fixed schedule and resident process per installation."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
STEPS = {"base8": 8, "flash3": 3, "flash30": 30}
DEFAULT = (
    (HERE / "default_variant.txt").read_text().strip()
    if (HERE / "default_variant.txt").exists()
    else "base8"
)


def variant(cfg):
    name = cfg.get("variant", "base8")
    if name not in STEPS:
        raise ValueError(f"Unknown Lite variant: {name}")
    return name


def weights(name):
    files = json.loads((HERE / "weights.json").read_text())
    dit = f"diffusion_models/omni2_{name}_lite.safetensors"
    if dit not in files:
        raise ValueError(f"Use the {name} starter for this model")
    return {
        dit: files[dit],
        **{k: v for k, v in files.items() if not k.startswith("diffusion_models/")},
    }


def home_for(name):
    return Path.home() / ".lynnreal" / f"{name}-lite"
