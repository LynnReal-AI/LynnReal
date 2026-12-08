"""Worker-local cache for deterministic DiT weight quantization."""
from hashlib import sha256
import json
import os
from pathlib import Path
import pickle
import shutil
import tempfile


def load_weight_cache(path, torch):
    try:
        return torch.load(path, map_location="cpu", weights_only=True, mmap=True)
    except (EOFError, OSError, RuntimeError, TypeError, ValueError, pickle.UnpicklingError):
        return None


def save_weight_cache(path, values, size, torch):
    temporary = None
    try:
        directory = path.parent
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if shutil.disk_usage(directory).free < size + 2**30:
            return False
        fd, temporary = tempfile.mkstemp(dir=directory, prefix=".projection-")
        with os.fdopen(fd, "wb") as output:
            torch.save(values, output)
        os.replace(temporary, path)
        return True
    except (OSError, RuntimeError):
        return False
    finally:
        if temporary is not None:
            Path(temporary).unlink(missing_ok=True)


class QuantizedWeightCache:
    def __init__(self, root, checkpoint, precision, quantize_on, torch, *, correct, use_sgl, weight_group):
        implementation = Path(__file__).with_name("quantization.py")
        runtime = {
            "source": sha256(implementation.read_bytes()).hexdigest(),
            "torch": str(torch.__version__),
            "checkpoint": checkpoint,
            "precision": precision,
            "correct": correct,
            "channelwise": use_sgl,
            "group": weight_group,
        }
        if quantize_on is not None:
            runtime["gpu"] = torch.cuda.get_device_name(quantize_on)
            runtime["capability"] = torch.cuda.get_device_capability(quantize_on)
        key = sha256(json.dumps(runtime, sort_keys=True).encode()).hexdigest()
        self.directory = Path(root) / "quantized-dit" / key
        self.torch = torch
        self.code_dtype = torch.int8 if precision == "int8" else torch.float8_e4m3fn
        self.channelwise = precision == "int8" or use_sgl
        self.weight_group = weight_group
        self.hits = 0
        self.writes = 0

    def load(self, name, linear):
        torch = self.torch
        cache = load_weight_cache(self.directory / (name + ".pt"), torch)
        if not isinstance(cache, (tuple, list)) or len(cache) != 2:
            return None
        codes, scales = cache
        inputs, outputs = linear.in_features, linear.out_features
        if self.weight_group:
            shape = (inputs // self.weight_group, outputs)
        else:
            shape = (outputs,) if self.channelwise else ()
        if (not isinstance(codes, torch.Tensor) or not isinstance(scales, torch.Tensor)
                or codes.shape != (inputs, outputs) or codes.stride() != (1, inputs)
                or codes.dtype != self.code_dtype or scales.dtype != torch.float32
                or scales.shape != shape or not scales.is_contiguous()):
            return None
        self.hits += 1
        return codes, scales

    def save(self, name, layer, *, remap=False):
        path = self.directory / (name + ".pt")
        if save_weight_cache(path, (layer.codes, layer.scales), layer.codes.nbytes + layer.scales.nbytes, self.torch):
            self.writes += 1
            if remap:
                mapped = load_weight_cache(path, self.torch)
                if mapped is None:
                    raise OSError("Could not memory-map the packed DiT weight cache")
                layer.codes, layer.scales = mapped
        elif remap:
            raise OSError("Worker-local storage cannot hold the packed DiT weight cache")
