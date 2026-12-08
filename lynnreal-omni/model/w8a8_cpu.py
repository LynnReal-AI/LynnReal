"""Native H3 inference operators."""

from __future__ import annotations

import torch


def quantize_rows(x):
    if x.is_cuda:
        from dmd_int8_kernels import quantize
        return quantize(x)
    x = x.float()
    scale = x.abs().amax(-1, keepdim=True).clamp_min(1e-8) / 127.0
    return torch.round(x / scale).clamp(-127, 127).to(torch.int8), scale


def packed_forward(x, q, scale, bias=None):
    flat = x.reshape(-1, x.shape[-1]).contiguous()
    aq, asc = quantize_rows(flat)
    rows = flat.shape[0]
    # CUDA int_mm needs aligned M; padding never changes visible rows.
    pad = max(32, ((rows + 7) // 8) * 8) - rows
    if pad:
        aq = torch.nn.functional.pad(aq, (0, 0, 0, pad))
    if x.is_cuda:
        acc = torch._int_mm(aq.contiguous(), q.t())[:rows]
        from dmd_int8_kernels import epilogue
        return epilogue(acc, asc, scale, bias).reshape(*x.shape[:-1], q.shape[0])
    else:
        # CPU numerical oracle only, not a claimed accelerated backend.
        acc = (aq.to(torch.int32) @ q.t().to(torch.int32))[:rows]
    y = acc.float() * asc * scale.t()
    if bias is not None:
        y = y + bias.float()
    return y.to(torch.bfloat16).reshape(*x.shape[:-1], q.shape[0])

