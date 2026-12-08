"""Validate and stage the alternate eight-step inference weights."""
import hashlib
import os
from pathlib import Path
import shutil
import tempfile

from .state import lock, read, write


def sources(options):
    if options and options.get("release"):
        from .distill_release import binding

        try:
            _, base, adapter, _, _ = binding(options)
        except (OSError, ValueError, KeyError, TypeError):
            return None
        return base, adapter.parent
    if not options or not options.get("base") or not options.get("adapter"):
        return None
    base, adapter = (Path(options[name]).resolve() for name in ("base", "adapter"))
    if not all(path.is_file() for path in (
        base / "transformer/export_receipt.json", base / "transformer/config.json",
        adapter / "export_receipt.json", adapter / "adapter_config.json", adapter / "adapter_model.safetensors",
    )):
        return None
    return base, adapter


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def file_stamp(path):
    details = path.stat()
    return [details.st_size, details.st_mtime_ns, details.st_ino, details.st_ctime_ns]


def describe(options):
    paths = sources(options)
    if paths is None:
        raise ValueError("The eight-step model requires its base and adapter")
    base, adapter = paths
    transformer = base / "transformer"
    base_receipt = transformer / "export_receipt.json"
    base_sha = digest(base_receipt)
    adapter_receipt = adapter / "export_receipt.json"
    receipt = read(adapter_receipt)
    rank = receipt["rank"]
    adapter_file = adapter / "adapter_model.safetensors"
    config = read(adapter / "adapter_config.json")
    if (receipt["base_receipt_sha256"] != base_sha or receipt["archived_sampling_forwards"] != 8
            or receipt["adapter_bytes"] != adapter_file.stat().st_size or receipt["dtype"] != "bfloat16"
            or rank != 400 or receipt["load_scale"] != 1.0 or config["r"] != rank or config["lora_alpha"] != rank
            or config["bias"] != "none" or len(config["target_modules"]) != 368
            or any(config.get(key) for key in ("use_dora", "use_rslora", "rank_pattern", "alpha_pattern", "fan_in_fan_out"))):
        raise ValueError("The eight-step checkpoint or adapter identity differs from its export")
    index = transformer / "diffusion_pytorch_model.safetensors.index.json"
    model_config = transformer / "config.json"
    metadata = read(base_receipt)
    if (digest(index) != metadata["index_sha256"] or digest(model_config) != metadata["config_sha256"]):
        raise ValueError("The eight-step DiT metadata differs from its export")
    shards = set(read(index)["weight_map"].values())
    if shards != set(metadata["output_sha256"]) or any(Path(name).name != name for name in shards):
        raise ValueError("The eight-step DiT shard list differs from its export")
    adapter_sha = receipt["adapter_sha256"]
    identity = base_sha, adapter_sha
    return base, adapter_file, rank, identity, metadata, shards


def stage(options, cache):
    if options and options.get("release"):
        from .distill_release import stage as stage_release

        return stage_release(options, cache)
    import torch
    from safetensors import safe_open
    from safetensors.torch import save_file
    from solarwm.backends.minimax_h3.optional import H3_FP32_PARAMETER_NAMES

    base, adapter_file, rank, identity, metadata, shards = describe(options)
    transformer = base / "transformer"
    index = transformer / "diffusion_pytorch_model.safetensors.index.json"
    model_config = transformer / "config.json"
    key = hashlib.sha256(repr(("bf16-diagonal-v1", identity, str(torch.__version__),
                              sorted(H3_FP32_PARAMETER_NAMES))).encode()).hexdigest()[:24]
    directory = Path(cache) / f"eight-step-{key}"
    current = {**{name: file_stamp(transformer / name) for name in sorted(shards)}, "adapter": file_stamp(adapter_file)}
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    stamp = directory / "verified.json"
    progress = directory / "staged-shards.json"
    packed = directory / "transformer"
    with lock(directory / ".stage.lock"):
        if stamp.is_file():
            try:
                cached = read(stamp)
            except (OSError, ValueError):
                cached = {}
            if (cached.get("source") == current and set(cached.get("weights", {})) == shards | {model_config.name, index.name}
                    and all((packed / name).is_file() and file_stamp(packed / name) == details
                            for name, details in cached["weights"].items())):
                return base, directory, adapter_file, rank, identity
        stamp.unlink(missing_ok=True)
        packed.mkdir(mode=0o700, exist_ok=True)
        if digest(adapter_file) != identity[1]:
            raise ValueError("The eight-step adapter failed SHA-256 verification")
        try:
            converted = read(progress)
        except (OSError, ValueError):
            converted = {}
        for number, name in enumerate(sorted(shards), 1):
            source = transformer / name
            target = packed / name
            if target.is_file() and converted.get(name) == [current[name], file_stamp(target)]:
                continue
            if digest(source) != metadata["output_sha256"][name]:
                raise ValueError("An eight-step DiT shard failed SHA-256 verification")
            with safe_open(str(source), framework="pt", device="cpu") as tensors:
                values = {key: tensors.get_tensor(key).to(
                    torch.float32 if key in H3_FP32_PARAMETER_NAMES else torch.bfloat16) for key in tensors.keys()}
                fd, temporary = tempfile.mkstemp(prefix=".cast-", dir=packed)
                try:
                    os.close(fd)
                    save_file(values, temporary)
                    Path(temporary).replace(target)
                finally:
                    Path(temporary).unlink(missing_ok=True)
                del values
            converted[name] = [current[name], file_stamp(target)]
            write(progress, converted)
            if number % 16 == 0:
                print(f"Eight-step DiT weight shards prepared: {number}/{len(shards)}", flush=True)
        shutil.copy2(model_config, packed / model_config.name)
        shutil.copy2(index, packed / index.name)
        write(stamp, {"source": current, "weights": {name: file_stamp(packed / name)
                     for name in (*sorted(shards), model_config.name, index.name)}})
        progress.unlink(missing_ok=True)
        print(f"Eight-step DiT staged from {len(shards)} verified weight shards", flush=True)
    return base, directory, adapter_file, rank, identity
