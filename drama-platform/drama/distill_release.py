"""Materialize the released eight-step adapter and its exact projection state."""
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from .state import lock, read, write


def binding(options):
    package = Path(options["release"]).resolve(strict=True)
    recipe = read(package / "omni2_config.json")
    if tuple(recipe.get(k) for k in ("backend", "mode", "steps", "video_shift", "audio_shift",
                                     "anyflow_gate", "target_time")) != ("standard", "adapter", 8, 12, 3, .25, "r=t"):
        raise ValueError("The release must use the standard eight-step Euler recipe")
    if any(len(Path(recipe[k]).parts) != 1 or Path(recipe[k]).name != recipe[k]
           for k in ("base_model", "adapter")):
        raise ValueError("The release must point to a sibling base and its local adapter")
    base = package.parent / recipe["base_model"]
    adapter = package / recipe["adapter"]
    manifest = (package / recipe["projection_state"]).resolve(strict=True)
    cfg = read(package / "adapter_config.json")
    base_cfg = read(base / "omni2_config.json")
    if (not manifest.is_relative_to(package) or base_cfg.get("mode") != "base"
            or base_cfg.get("backend") != "standard"
            or cfg["base_model_name_or_path"] != base.name or cfg["r"] != recipe["rank"]
            or cfg["lora_alpha"] != cfg["r"] or cfg["bias"] != "none" or len(cfg["target_modules"]) != 368
            or any(cfg.get(k) for k in ("use_dora", "use_rslora", "rank_pattern", "alpha_pattern", "fan_in_fan_out"))
            or not adapter.is_file()):
        raise ValueError("The release adapter and standard base do not match")
    return package, base, adapter, manifest, cfg


def stage(options, cache):
    from collections import defaultdict

    import torch
    from safetensors import safe_open
    from safetensors.torch import save_file

    from .distill import digest, file_stamp

    package, base, adapter, manifest, cfg = binding(options)
    script = package.parent / "model" / "projection_precision.py"
    spec = spec_from_file_location("_omni2_projection_precision", script)
    precision = module_from_spec(spec)
    spec.loader.exec_module(precision)
    rank, files = precision.projection_configuration(package, str(manifest.relative_to(package)), cfg["r"])
    transformer = base / "transformer"
    index = transformer / "diffusion_pytorch_model.safetensors.index.json"
    model_config = transformer / "config.json"
    projected = read(manifest)["parameters"]
    if len(projected) != len(cfg["target_modules"]):
        raise ValueError("The release projections do not cover every adapter target")
    keys_by_shard = defaultdict(list)
    for name, shard in read(index)["weight_map"].items():
        if Path(shard).name != shard:
            raise ValueError("Expected a sibling Safetensors base shard")
        keys_by_shard[shard].append(name)
    inputs = [adapter, manifest, index, model_config, script, *files, *(transformer / x for x in keys_by_shard)]
    source = {str(path.relative_to(package.parent)): file_stamp(path) for path in inputs}
    key = sha256(repr(sorted(source.items())).encode()).hexdigest()[:24]
    directory = Path(cache) / f"omni2-release-exact-{key}"
    packed = directory / "transformer"
    packed.mkdir(mode=0o700, parents=True, exist_ok=True)
    receipt = directory / "verified.json"
    progress = directory / "projection-progress.json"
    reduced = directory / "adapter_model.safetensors"
    names = [model_config.name, index.name, *sorted(keys_by_shard)]
    outputs = [reduced, *(packed / name for name in names)]
    with lock(directory / ".stage.lock"):
        if receipt.is_file():
            checked = read(receipt)
            if checked["source"] == source and all(path.is_file() and
                    file_stamp(path) == checked["outputs"][str(path.relative_to(directory))] for path in outputs):
                return base, directory, reduced, rank, tuple(checked["identity"])
        completed = {}
        try:
            previous = read(progress)
            if previous["source"] == source:
                completed = previous["shards"]
        except (OSError, KeyError, ValueError):
            pass
        delta_tensors = {}
        for path, rows in files.items():
            with safe_open(path, framework="pt", device="cpu") as deltas:
                expected = {name for name, _ in rows}
                if set(deltas.keys()) != expected:
                    raise ValueError("Unexpected tensors in a release projection shard")
                delta_tensors.update({name: path for name in expected})
        if set(delta_tensors) != set(projected) or not projected.keys() <= {n for ns in keys_by_shard.values() for n in ns}:
            raise ValueError("Exact projections are inconsistent with the base tensor index")
        for name, keys in keys_by_shard.items():
            path = transformer / name
            target = packed / name
            if not (projected.keys() & set(keys)):
                if not target.exists():
                    target.symlink_to(path.resolve())
                continue
            if target.is_file() and completed.get(name) == file_stamp(target):
                continue
            with safe_open(path, framework="pt", device="cpu") as tensors:
                if set(tensors.keys()) != set(keys):
                    raise ValueError("Base tensor names differ from the release index")
                values = {}
                for tensor_name in keys:
                    tensor = tensors.get_tensor(tensor_name)
                    if tensor_name in projected:
                        with safe_open(delta_tensors[tensor_name], framework="pt", device="cpu") as deltas:
                            tensor = precision.restore_projection(tensor, deltas.get_tensor(tensor_name),
                                                                  projected[tensor_name])
                    values[tensor_name] = tensor
                with TemporaryDirectory(dir=packed, prefix=".projected-") as staging:
                    pending = Path(staging) / name
                    save_file(values, pending)
                    pending.replace(target)
                del values
            completed[name] = file_stamp(target)
            write(progress, {"source": source, "shards": completed})
            if len(completed) % 8 == 0:
                print(f"Staged {len(completed)} eight-step projection shards", flush=True)
        expected = {f"base_model.model.{name.removesuffix('.weight')}.lora_{factor}.weight"
                    for name in projected for factor in ("A", "B")}
        with safe_open(adapter, framework="pt", device="cpu") as original:
            if set(original.keys()) != expected:
                raise ValueError("The adapter has different targets than the exact projections")
            sliced = {}
            for name in sorted(expected):
                tensor = original.get_slice(name)
                axis = 0 if ".lora_A." in name else 1
                if tensor.get_dtype() != "BF16" or tensor.get_shape()[axis] != cfg["r"]:
                    raise ValueError("Unexpected dtype or rank in the released adapter")
                sliced[name] = (tensor[:rank] if axis == 0 else tensor[:, :rank]).contiguous()
            with TemporaryDirectory(dir=directory, prefix=".adapter-") as staging:
                pending = Path(staging) / reduced.name
                save_file(sliced, pending)
                pending.replace(reduced)
            del sliced
        shutil.copyfile(model_config, packed / model_config.name)
        shutil.copyfile(index, packed / index.name)
        if any(file_stamp(path) != source[str(path.relative_to(package.parent))] for path in inputs):
            raise ValueError("A release source changed during weight staging")
        identity = [sha256(f"{digest(index)}:{digest(manifest)}:{key}".encode()).hexdigest(), digest(reduced)]
        write(receipt, {"source": source, "rank": rank, "identity": identity,
                        "outputs": {str(path.relative_to(directory)): file_stamp(path) for path in outputs}})
        progress.unlink(missing_ok=True)
    return base, directory, reduced, rank, tuple(identity)
