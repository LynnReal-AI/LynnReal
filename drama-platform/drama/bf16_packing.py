"""Reversible BF16 storage for bandwidth-constrained weight transfers."""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import json

import torch
import triton
import triton.language as tl

from .quantized_cache import load_weight_cache, save_weight_cache


@triton.jit
def _restore_weights(M, E, OUT, count, exponent_base: tl.constexpr, block: tl.constexpr):
    index = tl.program_id(0) * block + tl.arange(0, block)
    mantissa = tl.load(M + index, index < count, other=0).to(tl.int32)
    pair = tl.load(E + index // 2, index < count, other=0).to(tl.int32)
    code = (pair >> ((index & 1) * 4)) & 15
    exponent = tl.where(code == 0, 0, code + exponent_base - 1)
    bits = ((mantissa & 128) << 8) | (exponent << 7) | (mantissa & 127)
    tl.store(OUT + index, bits.to(tl.int16), index < count)


@triton.jit
def _restore_outliers(IDX, VALUES, OUT, count, block: tl.constexpr):
    index = tl.program_id(0) * block + tl.arange(0, block)
    output_index = tl.load(IDX + index, index < count, other=0)
    value = tl.load(VALUES + index, index < count, other=0)
    tl.store(OUT + output_index, value, index < count)


@dataclass(frozen=True)
class PackedBF16:
    shape: torch.Size
    exponent_base: int
    mantissas: torch.Tensor
    exponent_pairs: torch.Tensor
    outlier_indices: torch.Tensor
    outlier_values: torch.Tensor

    @property
    def buffers(self):
        return self.mantissas, self.exponent_pairs, self.outlier_indices, self.outlier_values

    @property
    def nbytes(self):
        return sum(buffer.nbytes for buffer in self.buffers)

    def to(self, device, *, non_blocking=False):
        return PackedBF16(self.shape, self.exponent_base,
                          *(buffer.to(device, non_blocking=non_blocking) for buffer in self.buffers))

    def pin_memory(self):
        return PackedBF16(self.shape, self.exponent_base, *(buffer.pin_memory() for buffer in self.buffers))

    def unpack(self):
        raw = torch.empty(self.shape, device=self.mantissas.device, dtype=torch.int16)
        count = raw.numel()
        if not raw.is_cuda:
            exponents = self.exponent_pairs.repeat_interleave(2)[:count].to(torch.int32)
            exponents[1::2] >>= 4
            codes = exponents & 15
            exponents = torch.where(codes == 0, 0, codes + self.exponent_base - 1)
            mantissas = self.mantissas.to(torch.int32)
            values = ((mantissas & 128) << 8) | (exponents << 7) | (mantissas & 127)
            flat = raw.view(-1)
            flat.copy_(values.to(torch.int16))
            flat[self.outlier_indices.long()] = self.outlier_values
        else:
            with torch.cuda.device(raw.device):
                _restore_weights[(triton.cdiv(count, 1024),)](
                    self.mantissas, self.exponent_pairs, raw, count, self.exponent_base, 1024,
                )
                if self.outlier_indices.numel():
                    outliers = self.outlier_indices.numel()
                    _restore_outliers[(triton.cdiv(outliers, 256),)](
                        self.outlier_indices, self.outlier_values, raw, outliers, 256,
                    )
        return raw.reshape(-1).view(torch.bfloat16).reshape(self.shape)


def pack_bf16(weight):
    if weight.dtype != torch.bfloat16 or not 0 < weight.numel() < 2**31:
        raise ValueError("Weight packing requires a nonempty BF16 tensor addressable by int32")
    raw = weight.contiguous().reshape(-1).view(torch.int16)
    count = raw.numel()
    sample = (raw[::257].to(torch.int32) >> 7) & 255
    histogram = torch.bincount(sample, minlength=256)
    base = 1 + int(histogram[1:].unfold(0, 15, 1).sum(dim=-1).argmax())
    mantissas = torch.empty(count, device=raw.device, dtype=torch.uint8)
    exponents = torch.empty((count + 1) // 2, device=raw.device, dtype=torch.uint8)
    all_indices, all_outliers = [], []
    chunk = 1 << 22
    for start in range(0, count, chunk):
        stop = min(count, start + chunk)
        bits = raw[start:stop].to(torch.int32)
        mantissas[start:stop] = ((bits >> 8) & 128) | (bits & 127)
        exponent = (bits >> 7) & 255
        in_range = (exponent >= base) & (exponent < base + 15)
        codes = torch.where(in_range, exponent - base + 1, 0).to(torch.uint8)
        pairs = codes[::2].clone()
        high = codes[1::2]
        pairs[:high.numel()] |= high << 4
        exponents[start // 2:(stop + 1) // 2] = pairs
        unusual = (exponent.ne(0) & ~in_range).nonzero().flatten()
        all_indices.append((unusual + start).to(torch.int32))
        all_outliers.append(raw[start:stop].index_select(0, unusual))
    return PackedBF16(weight.shape, base, mantissas, exponents, torch.cat(all_indices), torch.cat(all_outliers))


class LosslessBF16Cache:
    def __init__(self, root, checkpoint):
        version = sha256(Path(__file__).read_bytes()).hexdigest()
        key = sha256(json.dumps((checkpoint, version), sort_keys=True).encode()).hexdigest()
        self.directory = Path(root) / "lossless-bf16" / key
        self.hits = 0
        self.writes = 0

    def load(self, name, weight):
        data = load_weight_cache(self.directory / (name + ".pt"), torch)
        if not isinstance(data, (tuple, list)) or len(data) != 6:
            return None
        shape, base, mantissas, exponents, indices, outliers = data
        count = weight.numel()
        if not isinstance(shape, (tuple, list)) or tuple(shape) != tuple(weight.shape) or type(base) is not int:
            return None
        if not 1 <= base <= 241 or any(not isinstance(tensor, torch.Tensor) or tensor.ndim != 1
                                      or not tensor.is_contiguous() for tensor in data[2:]):
            return None
        if (mantissas.dtype != torch.uint8 or mantissas.numel() != count or exponents.dtype != torch.uint8
                or exponents.numel() != (count + 1) // 2 or indices.dtype != torch.int32 or outliers.dtype != torch.int16
                or indices.shape != outliers.shape):
            return None
        if indices.numel() and (int(indices[0]) < 0 or int(indices[-1]) >= count
                               or not bool((indices[1:] > indices[:-1]).all())):
            return None
        self.hits += 1
        return PackedBF16(weight.shape, base, mantissas, exponents, indices, outliers)

    def save(self, name, packed):
        if save_weight_cache(self.directory / (name + ".pt"), (list(packed.shape), packed.exponent_base, *packed.buffers),
                             packed.nbytes, torch):
            self.writes += 1


class PackedBF16Linear(torch.nn.Module):
    def __init__(self, linear, packed):
        super().__init__()
        self.in_features = linear.in_features
        self.out_features = linear.out_features
        self.bias = linear.bias
        self.shape = packed.shape
        self.exponent_base = packed.exponent_base
        self.register_buffer("mantissas", packed.mantissas)
        self.register_buffer("exponent_pairs", packed.exponent_pairs)
        self.register_buffer("outlier_indices", packed.outlier_indices)
        self.register_buffer("outlier_values", packed.outlier_values)
        self.decoded_weight = None

    def forward(self, value):
        if self.decoded_weight is None:
            packed = PackedBF16(self.shape, self.exponent_base, self.mantissas, self.exponent_pairs,
                                self.outlier_indices, self.outlier_values)
            self.decoded_weight = packed.unpack()
        return torch.nn.functional.linear(value, self.decoded_weight, self.bias)


def pack_feed_forward(block, *, cache=None, index=None):
    """Keep decoded weights alive only for the current transformer block."""
    from peft.tuners.lora.layer import Linear as LoRALinear

    layers = []
    saved_bytes = restored_bytes = 0
    for path in ("ff.net.0.proj", "ff.net.2"):
        linear = block.get_submodule(path)
        if type(linear) is LoRALinear and not linear.merged and not any(linear.use_dora.values()):
            path += ".base_layer"
            linear = linear.base_layer
        if type(linear) is not torch.nn.Linear or linear.weight.dtype != torch.bfloat16:
            continue
        name = f"{index}.{path}"
        packed = cache.load(name, linear.weight) if cache is not None else None
        if packed is None:
            packed = pack_bf16(linear.weight.detach())
            if cache is not None and packed.nbytes < linear.weight.nbytes:
                cache.save(name, packed)
        original_size = linear.weight.nbytes
        if packed.nbytes >= original_size:
            continue
        replacement = PackedBF16Linear(linear, packed)
        block.set_submodule(path, replacement)
        layers.append(replacement)
        saved_bytes += original_size - packed.nbytes
        restored_bytes += original_size

    if layers:
        original = block.forward

        def forward(*args, **kwargs):
            try:
                return original(*args, **kwargs)
            finally:
                for layer in layers:
                    layer.decoded_weight = None

        block.forward = forward
    return saved_bytes, restored_bytes
