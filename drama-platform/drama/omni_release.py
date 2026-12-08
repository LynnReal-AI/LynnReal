"""Discover complete Omni 2 releases without loading model tensors."""

from pathlib import Path

from .state import DISTILL_MODEL, MODEL, read

FLASH_MODEL = "lynnreal-omni 2.0 flash"
BASE_BUNDLE = "LynnReal-Omni-2-base"
FLASH_BUNDLE = "Lynnreal-Omni-2-flash"
DISTILL_BUNDLE = "Lynnreal-Omni-2-8-step-distil-lora"
BUNDLES = {
    MODEL: (BASE_BUNDLE, "bf16", "standard", "base", 30),
    FLASH_MODEL: (FLASH_BUNDLE, "int8", "flash", "base", 30),
    DISTILL_MODEL: (DISTILL_BUNDLE, "bf16", "standard", "adapter", 8),
}
REPOSITORIES = {
    f"stdstu123/{folder}": {"name": name, "repo": f"stdstu123/{folder}", "precision": dtype, "steps": steps}
    for name, (folder, dtype, _, _, steps) in BUNDLES.items()
}
FULL_COMPONENTS = ("transformer", "text_encoder", "vae", "audio_vae")


def sibling_file(folder, name):
    return (isinstance(name, str) and Path(name).name == name
            and name.endswith(".safetensors") and (folder / name).is_file())


def component_complete(folder):
    if not (folder / "config.json").is_file():
        return False
    for index in folder.glob("*.safetensors.index.json"):
        weights = read(index)["weight_map"]
        return bool(weights) and all(sibling_file(folder, name) for name in set(weights.values()))
    return any(file.is_file() for file in folder.glob("*.safetensors"))


def inspect(path):
    try:
        recipe = read(path / "omni2_config.json")
        for name, (_, dtype, backend, mode, steps) in BUNDLES.items():
            if (recipe.get("backend"), recipe.get("mode"), recipe.get("steps")) != (backend, mode, steps):
                continue
            if mode == "base":
                if ((path / "modular_model_index.json").is_file()
                        and all(component_complete(path / part) for part in FULL_COMPONENTS)
                        and all((path / part / entry).is_file() for part, entry in (
                            ("processor", "tokenizer_config.json"), ("tokenizer", "tokenizer_config.json"),
                            ("scheduler", "scheduler_config.json"), ("audio_scheduler", "scheduler_config.json")))):
                    return name, dtype
            elif recipe.get("base_model") == BASE_BUNDLE and sibling_file(path, recipe.get("adapter")):
                manifest = path / "projection_state/projections.json"
                if recipe.get("projection_state") != manifest.relative_to(path).as_posix():
                    return None
                projections = read(manifest)["parameters"]
                if ((path / "adapter_config.json").is_file() and projections
                        and all(sibling_file(manifest.parent, item["file"]) for item in projections.values())):
                    return name, dtype
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return None


def packages(paths):
    found = {}
    adapter = None
    seen = set()
    for folder in map(Path, paths):
        options = [folder]
        try:
            options.extend(sorted(child for child in folder.iterdir()
                                  if not child.name.startswith(".") and child.is_dir()))
        except OSError:
            pass
        for path in options:
            key = path.resolve()
            if key not in seen and (path / "omni2_config.json").is_file():
                seen.add(key)
                if info := inspect(path):
                    name, dtype = info
                    if name == DISTILL_MODEL and adapter is None:
                        adapter = path
                    elif name != DISTILL_MODEL and name not in found:
                        found[name] = {"path": str(path), "precision": dtype}
    if adapter is not None:
        sibling = adapter.parent / BASE_BUNDLE
        base = sibling if inspect(sibling) == (MODEL, "bf16") else Path(found.get(MODEL, {}).get("path", "."))
        if base.name == BASE_BUNDLE:
            found[DISTILL_MODEL] = {"path": str(adapter), "base": str(base), "precision": "bf16"}
    return {name: found[name] for name in BUNDLES if name in found}
