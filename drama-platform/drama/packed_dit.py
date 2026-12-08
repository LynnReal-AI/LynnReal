"""Export prequantized DiT weights and read them without a BF16 projection copy."""

from collections import defaultdict
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from .distill import digest, stage
from .state import lock, read, write


def shard_keys(checkpoint):
    index = checkpoint / "transformer/diffusion_pytorch_model.safetensors.index.json"
    by_shard = defaultdict(set)
    for key, shard in read(index)["weight_map"].items():
        if Path(shard).name != shard or not shard.endswith(".safetensors"):
            raise ValueError("Invalid DiT shard name")
        by_shard[shard].add(key)
    return by_shard


def export(options, local, output, precision, device, *, fraction=.81):
    import torch
    from safetensors import safe_open
    from safetensors.torch import save_file

    from .quantization import QuantizedLinear, dit_projection_order, select_weight_bytes
    from .temporal import is_temporal

    if precision not in {"int8", "fp8"}:
        raise ValueError("Packed DiT precision must be INT8 or FP8")
    output = Path(output)
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    _, staged, adapter, _, identity = stage(options, local)
    with lock(output.with_suffix(".lock")), torch.inference_mode():
        if output.is_dir():
            receipt = PackedDiT(output, identity, precision).receipt
            if receipt["target_fraction"] != fraction:
                raise ValueError("Existing packed DiT uses a different weight coverage")
            return receipt
        directory = staged / "transformer"
        active = {name: keys - {key for key in keys if is_temporal(key)}
                  for name, keys in shard_keys(staged).items()}
        shapes = {}
        source_bytes = {}
        for name, keys in active.items():
            if not keys:
                continue
            with safe_open(str(directory / name), framework="pt", device="cpu") as file:
                for key in keys:
                    value = file.get_tensor(key)
                    shapes[key] = value.shape
                    source_bytes[key] = value.nbytes
        with safe_open(str(adapter), framework="pt", device="cpu") as file:
            adapter_bytes = sum(file.get_tensor(key).nbytes for key in file.keys()
                                if not is_temporal(key.removeprefix("base_model.model.")))
        total = sum(source_bytes.values()) + adapter_bytes
        count = read(directory / "config.json")["num_layers"]
        candidates = ((name, source_bytes[f"{name}.weight"]) for name in dit_projection_order(count)
                      if all(size % 32 == 0 for size in shapes[f"{name}.weight"]))
        selected, _, quantized_bytes = select_weight_bytes(candidates, total, fraction)
        quantized_keys = {f"{name}.weight" for name in selected}
        files = {}
        with TemporaryDirectory(prefix=".packed-dit-", dir=output.parent) as temp:
            packed = Path(temp) / "weights"
            packed.mkdir(mode=0o700)
            for name, keys in active.items():
                if not keys:
                    continue
                with safe_open(str(directory / name), framework="pt", device="cpu") as file:
                    tensors = {}
                    for key in sorted(keys):
                        weight = file.get_tensor(key)
                        if key not in quantized_keys:
                            tensors[key] = weight
                            continue
                        outputs, inputs = weight.shape
                        linear = torch.nn.Linear(inputs, outputs, bias=False, device="meta", dtype=weight.dtype)
                        linear.weight = torch.nn.Parameter(weight, requires_grad=False)
                        layer = QuantizedLinear(linear, precision, False, use_sgl=True, quantize_on=device)
                        tensors[key] = layer.codes.t()
                        tensors[f"{key}.scale"] = layer.scales.view(-1, 1)
                    destination = packed / name
                    save_file(tensors, destination, metadata={"format": f"{precision}_tensorwise"})
                    files[name] = {"bytes": destination.stat().st_size, "sha256": digest(destination)}
                    del tensors
                if len(files) % 16 == 0:
                    print(f"Packed {precision} DiT shards: {len(files)}", flush=True)
            receipt = dict(format=1, checkpoint=identity, precision=precision, projections=selected,
                           shards=files, bf16_bytes=total, quantized_source_bytes=quantized_bytes,
                           target_fraction=fraction, non_temporal_adapter_bytes=adapter_bytes,
                           packed_bytes=sum(row["bytes"] for row in files.values()))
            write(packed / "packed-dit.json", receipt)
            packed.rename(output)
        return receipt


class PackedDiT:
    def __init__(self, directory, identity, precision):
        self.directory = Path(directory)
        self.receipt = read(self.directory / "packed-dit.json")
        if (self.receipt["format"] != 1 or tuple(self.receipt["checkpoint"]) != identity
                or self.receipt["precision"] != precision or precision not in {"int8", "fp8"}):
            raise ValueError("Packed DiT does not match the selected model and precision")
        self.projections = tuple(self.receipt["projections"])
        self.keys = {f"{name}.weight" for name in self.projections}
        self.weights = {}
        for name, record in self.receipt["shards"].items():
            if (Path(name).name != name or not name.endswith(".safetensors")
                    or (self.directory / name).stat().st_size != record["bytes"]):
                raise ValueError("Packed DiT shard differs from its receipt")

    def stage_local(self, cache):
        """Reuse one verified sequential copy when weights are on a remote filesystem."""
        from .pruned_weights import copy_shard

        cache = Path(cache) / "packed-dit"
        cache.mkdir(mode=0o700, parents=True, exist_ok=True)
        if cache.stat().st_dev == self.directory.stat().st_dev:
            return self
        manifest = self.directory / "packed-dit.json"
        target = cache / digest(manifest)
        identity = tuple(self.receipt["checkpoint"])
        precision = self.receipt["precision"]
        with lock(target.with_suffix(".lock")):
            if target.is_dir():
                return PackedDiT(target, identity, precision)
            if shutil.disk_usage(cache).free < self.receipt["packed_bytes"] + 2**31:
                return self
            with TemporaryDirectory(prefix=".staging-", dir=cache) as temp:
                folder = Path(temp) / "weights"
                folder.mkdir(mode=0o700)
                for name, record in self.receipt["shards"].items():
                    copy_shard(self.directory / name, folder / name, record)
                shutil.copy2(manifest, folder / manifest.name)
                folder.rename(target)
        return PackedDiT(target, identity, precision)

    def load_shard(self, name, active, expected, values, torch, fp32_parameters):
        from safetensors import safe_open

        selected = active & self.keys
        codes_dtype = torch.int8 if self.receipt["precision"] == "int8" else torch.float8_e4m3fn
        with safe_open(str(self.directory / name), framework="pt", device="cpu") as file:
            if set(file.keys()) != active | {f"{key}.scale" for key in selected}:
                raise ValueError("Packed DiT shard keys differ from the checkpoint")
            for key in active:
                tensor = file.get_tensor(key)
                dtype = torch.float32 if key in fp32_parameters else torch.bfloat16
                if tensor.shape != expected[key].shape or tensor.dtype != (codes_dtype if key in selected else dtype):
                    raise ValueError(f"Invalid packed DiT tensor: {key}")
                if key not in selected:
                    values[key] = tensor
                    continue
                scales = file.get_tensor(f"{key}.scale")
                if scales.shape != (tensor.shape[0], 1) or scales.dtype != torch.float32:
                    raise ValueError(f"Invalid packed DiT scale: {key}")
                values[key] = expected[key].to(dtype=dtype)
                self.weights[key.removesuffix(".weight")] = (tensor.t(), scales.flatten())


def main():
    import argparse
    import torch

    from .state import config

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--local-weight-cache", type=Path, required=True)
    parser.add_argument("--precision", choices=("int8", "fp8"), required=True)
    parser.add_argument("--device", default="cuda:0")
    args = parser.parse_args()
    export(config(args.config)["video"]["distill"], args.local_weight_cache,
           args.output, args.precision, torch.device(args.device))


if __name__ == "__main__":
    main()
