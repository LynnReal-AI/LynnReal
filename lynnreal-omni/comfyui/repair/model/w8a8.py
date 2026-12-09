"""Native H3 inference operators."""

from __future__ import annotations

import torch


from torch import nn


from w8a8_cpu import quantize_rows as cpu_quantize_rows, packed_forward as cpu_packed_forward


def quantize_rows(x):
    if x.is_cuda:
        from w8a8_kernels import quantize
        return quantize(x)
    return cpu_quantize_rows(x)


def packed_forward(x, q, scale, bias=None):
    if not x.is_cuda:
        return cpu_packed_forward(x, q, scale, bias)
    from w8a8_kernels import epilogue
    flat = x.reshape(-1, x.shape[-1]).contiguous()
    aq, asc = quantize_rows(flat)
    rows = flat.shape[0]
    pad = max(32, ((rows + 7) // 8) * 8) - rows
    if pad:
        aq = torch.nn.functional.pad(aq, (0, 0, 0, pad))
    acc = torch._int_mm(aq.contiguous(), q.t())[:rows]
    return epilogue(acc, asc, scale, bias).reshape(*x.shape[:-1], q.shape[0])


class PackedLinear(nn.Module):
    def __init__(self, q, scale, bias=None):
        super().__init__()
        self.register_buffer('weight_int8', q)
        self.register_buffer('weight_scale', scale)
        self.register_buffer('bias', bias)
        self.register_buffer('_dtype_token', torch.empty(0, dtype=torch.bfloat16,
                                                       device=q.device), persistent=False)
        self.out_features, self.in_features = q.shape

    @property
    def weight(self):
        return self._dtype_token

    def forward(self, x):
        return packed_forward(x, self.weight_int8, self.weight_scale, self.bias)



TARGETS = ("attn.to_q", "attn.to_k", "attn.to_v", "attn.to_out.0", "ff.net.0.proj", "ff.net.2")


def weight_quant(value):
    return quantize_rows(value.bfloat16().float())
