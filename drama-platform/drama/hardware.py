"""Identify the local inference topology from CUDA capabilities."""
from functools import lru_cache
from itertools import combinations
import os
import subprocess
import sys


def gpu_family(capability):
    major, minor = capability
    if major >= 10:
        return "blackwell"
    if major == 9:
        return "hopper"
    if (major, minor) == (8, 9):
        return "ada"
    return "generic"


@lru_cache(maxsize=1)
def local_gpu_families():
    """Read the cards visible to the worker before choosing a Python interpreter."""
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=index,uuid,compute_cap", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, check=True, timeout=10,
        )
        devices = []
        for line in result.stdout.splitlines():
            index, uuid, capability = (part.strip() for part in line.split(","))
            devices.append((index, uuid, gpu_family(tuple(map(int, capability.split("."))))))
        return tuple(devices)
    except (OSError, subprocess.SubprocessError, ValueError):
        return ()


def video_runtime(setting):
    choices = setting.get("runtime_by_gpu", {})
    if not choices:
        return setting
    cards = local_gpu_families()
    visible = setting.get("env", {}).get("CUDA_VISIBLE_DEVICES", os.environ.get("CUDA_VISIBLE_DEVICES"))
    if visible is not None:
        selected = []
        for device in visible.split(","):
            if not device:
                return setting
            matches = [card for card in cards if device == card[0] or card[1].startswith(device)]
            if len(matches) != 1:
                return setting
            selected.extend(matches)
        cards = selected
    families = {card[2] for card in cards}
    if len(families) != 1:
        return setting
    runtime = choices.get(families.pop())
    if runtime is None:
        return setting
    return dict(setting, python=runtime["python"], env=dict(setting.get("env", {}), **runtime.get("env", {})))


def use_native_attention_libraries():
    """Keep the archived Hopper extension out of the modern CUDA runtime."""
    for name in ("flash_attn_3", "flash_attn_interface", "xformers"):
        sys.modules.setdefault(name, None)


def tile_nvfp4_rows(layer):
    """Pad ragged captions to the native activation tile; discard padding after GEMM."""
    import torch.nn.functional as F

    original = layer.forward

    def forward(value):
        flat = value.reshape(-1, value.shape[-1])
        rows = flat.shape[0]
        padding = (-rows) % 128
        if padding:
            flat = F.pad(flat, (0, 0, 0, padding))
        output = original(flat)[:rows]
        return output.reshape(*value.shape[:-1], output.shape[-1])

    layer.forward = forward


def nvfp4_backend(family, device):
    if family == "blackwell":
        import torch

        try:
            from torchao.prototype.mx_formats import NVFP4DynamicActivationNVFP4WeightConfig
            from torchao.prototype.mx_formats.nvfp4_tensor import NVFP4Tensor
            from torchao.quantization import quantize_

            with torch.no_grad():
                sample = torch.nn.Sequential(
                    torch.nn.Linear(128, 128, device=device, dtype=torch.bfloat16, bias=False)
                ).requires_grad_(False)
                quantize_(sample, NVFP4DynamicActivationNVFP4WeightConfig())
                if not isinstance(sample[0].weight, NVFP4Tensor):
                    return "nvfp4-emulated"
                # H3 captions do not necessarily fill an activation tile.
                tile_nvfp4_rows(sample[0])
                probe = torch.ones(129, 128, device=device, dtype=torch.bfloat16)
                if not bool(torch.isfinite(sample(probe)).all()):
                    return "nvfp4-emulated"
        except torch.cuda.OutOfMemoryError:
            raise
        except (AssertionError, ImportError, OSError, RuntimeError, TypeError, ValueError):
            pass
        else:
            return "nvfp4"
    return "nvfp4-emulated"


def nvfp4_runtime_key(torch, device):
    from importlib.metadata import version

    return torch.cuda.get_device_capability(device), str(torch.__version__), version("torchao")


def sequence_devices(torch, request, item, heads, *, head_groups=None):
    """Distributed attention runs only within the process's assigned GPUs."""
    count = torch.cuda.device_count()
    if not count:
        raise RuntimeError("No CUDA device is assigned")
    if request != "auto":
        if type(request) is not int or not 1 <= request <= count or heads % request:
            raise ValueError("Sequence parallel size must divide the attention heads and fit assigned GPUs")
        return tuple(range(request))
    if not item.get("native_resolution"):
        return (0,)
    groups = []
    for name, (sizes, minimum_gib) in (head_groups or {}).items():
        matching = [
            index for index in range(count)
            if torch.cuda.get_device_name(index) == name
            and torch.cuda.get_device_properties(index).total_memory >= minimum_gib * 2**30
        ]
        groups.extend(tuple(matching[:size]) for size in sizes if 2 <= size <= len(matching) and not heads % size)
    if groups:
        return max(groups, key=len)
    width, height = item["native_resolution"]
    if width * height * item["frames"] < 1280 * 720 * 96:
        return (0,)
    # Large, peer-connected Hopper/Blackwell groups are useful for Ulysses.
    # Other PCIe-only RTX shapes can opt in explicitly for a paired measurement.
    eligible = {}
    for index in range(count):
        capability = torch.cuda.get_device_capability(index)
        if capability[0] >= 9:
            name = torch.cuda.get_device_name(index)
            eligible.setdefault((capability, name), []).append(index)
    largest_group = max(map(len, eligible.values()), default=1)
    for size in range(largest_group, 1, -1):
        if heads % size:
            continue
        for group in eligible.values():
            for devices in combinations(group, size):
                if all(torch.cuda.can_device_access_peer(a, b) and torch.cuda.can_device_access_peer(b, a)
                       for a, b in combinations(devices, 2)):
                    return devices
    return (0,)
