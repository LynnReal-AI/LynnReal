"""Native H3 inference operators."""

from __future__ import annotations

import torch


import triton


import triton.language as tl


from triton.language.extra.cuda import libdevice


@triton.jit
def _quant(X, Q, S, K: tl.constexpr, B: tl.constexpr):
    row = tl.program_id(0).to(tl.int64)
    col = tl.arange(0, B)
    x = tl.load(X + row * K + col, col < K, other=0).to(tl.float32)
    scale = tl.maximum(tl.max(tl.abs(x), 0), 1.0e-8) * (1.0 / 127.0)
    q = libdevice.nearbyint(tl.div_rn(x, scale))
    q = tl.minimum(tl.maximum(q, -127.0), 127.0).to(tl.int8)
    tl.store(Q + row * K + col, q, col < K)
    tl.store(S + row, scale)


@triton.jit
def _epilogue(A, XS, WS, BIAS, OUT, N: tl.constexpr, TOTAL: tl.constexpr,
              HAS_BIAS: tl.constexpr, BLOCK: tl.constexpr):
    i = tl.program_id(0).to(tl.int64) * BLOCK + tl.arange(0, BLOCK)
    valid = i < TOTAL
    a = tl.load(A + i, valid, other=0).to(tl.float32)
    xs = tl.load(XS + i // N, valid, other=0)
    ws = tl.load(WS + i % N, valid, other=0)
    y = (a * xs) * ws
    if HAS_BIAS:
        y = y + tl.load(BIAS + i % N, valid, other=0).to(tl.float32)
    tl.store(OUT + i, y, valid)


def quantize(x):
    x = x.contiguous()
    k = x.shape[-1]
    rows = x.numel() // k
    q = torch.empty_like(x, dtype=torch.int8)
    s = torch.empty((*x.shape[:-1], 1), device=x.device, dtype=torch.float32)
    _quant[(rows,)](x, q, s, k, triton.next_power_of_2(k), num_warps=8, enable_fp_fusion=False)
    return q, s


def epilogue(acc, xs, ws, bias):
    if not acc.is_contiguous():
        raise ValueError('INT32 GEMM accumulator must be row-contiguous')
    y = torch.empty(acc.shape, device=acc.device, dtype=torch.bfloat16)
    _epilogue[(triton.cdiv(y.numel(), 1024),)](
        acc, xs, ws, bias if bias is not None else y, y, y.shape[-1], y.numel(),
        bias is not None, 1024, enable_fp_fusion=False)
    return y

