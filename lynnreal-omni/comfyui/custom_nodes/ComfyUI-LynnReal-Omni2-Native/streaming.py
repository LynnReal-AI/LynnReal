"""Bound temporary activations without pruning attention keys or changing the FFN."""
from contextlib import contextmanager
import logging

import torch
import torch.nn.functional as F
import comfy.ops
import comfy.model_management as mm
from comfy.ldm.minimax.model import _mod_scale_shift, _mod_gate
from comfy.quant_ops import ck

ROWS = 8192
GIB = 1 << 30


def full_query_budget(total, available, output_bytes):
    # Reserve room for the attention output, kernel workspace and the next
    # projection. A 24 GiB card always stays on the bounded path.
    return total > 24 * GIB and available >= 2 * output_bytes + 3 * GIB


def dense_attention(q, k, v):
    if q.is_cuda:
        from torch.nn.attention import SDPBackend, sdpa_kernel
        with sdpa_kernel([SDPBackend.FLASH_ATTENTION, SDPBackend.EFFICIENT_ATTENTION]):
            return F.scaled_dot_product_attention(q, k, v)
    return F.scaled_dot_product_attention(q, k, v)


def attention_output(q, k, v):
    if not q.is_cuda or q.shape[2] <= ROWS:
        return None
    total = mm.get_total_memory(q.device)
    if total <= 24 * GIB:
        return None
    free = mm.get_free_memory(q.device) - mm.extra_reserved_memory()
    if full_query_budget(total, free, q.numel() * q.element_size()):
        try:
            return dense_attention(q, k, v)
        except torch.cuda.OutOfMemoryError:
            logging.info("Omni 2: retrying attention with tiled queries")
    return None


@contextmanager
def staged(layer, x, branches):
    """Cast once per block, including offloaded W8A8 rows. Reuse across all chunks."""
    kw = dict(offloadable=True, compute_dtype=x.dtype)
    if getattr(layer, "quant_format", None) == "int8_tensorwise":
        kw.update(input=None, device=x.device, dtype=layer.weight.dtype,
                  bias_dtype=x.dtype, want_requant=True)
    else:
        kw.update(input=x)
    with comfy.ops.CastBiasWeightContext(layer, **kw) as (weight, bias):
        weight = weight.to(dtype=x.dtype)
        pairs = [(i, a.to(x.device), b.to(x.device)) for i,a,b in branches]

        def apply(z):
            y = F.linear(z, weight, bias)
            for part, a, b in pairs:
                target = y if part is None else y.chunk(3, dim=-1)[part]
                target.add_(F.linear(F.linear(z.to(a.dtype), a), b).to(y.dtype))
            return y
        yield apply


def projection_rows(total, available, length, hidden, width, element_size):
    """Size projection and SwiGLU tiles independently of the attention backend."""
    if total <= 24 * GIB:
        return ROWS
    # Leave room for the persistent QKV buffer, cast weights and workspaces.
    room = available - 3 * length * hidden * element_size - 3 * GIB
    # Include both branches of the low-rank update and the gated intermediate.
    per_row = (3 * width + 4 * hidden) * element_size
    limit = min(room // per_row, (2**31 - 1) // width)
    size = ROWS
    while size < length and size * 2 <= limit:
        size *= 2
    return size


def windows(segments, length, rows):
    for first in range(0, length, rows):
        stop = min(first + rows, length)
        local = []
        for a,b,idx in segments:
            lo, hi = max(a,first), min(b,stop)
            if lo < hi:
                if isinstance(idx, torch.Tensor):
                    idx = idx[lo-a:hi-a]
                local.append((lo-first,hi-first,idx))
        yield slice(first,stop), local


def streamed_block(block, pairs, trace=False):
    """Pack QKV in tiles. Read all keys/values for each query tile, then update the residual."""
    attn = block.attn

    def forward(x, t_emb, mod_segments, rope_freqs, transformer_options=None, attention=None):
        if attention is not None:
            raise ValueError("Use the full workflow for external attention replacements")
        sa, ca, ga, sm, cm, gm = block.adaln_proj(t_emb)
        rows = ROWS
        if x.is_cuda and len(x) > ROWS:
            total = mm.get_total_memory(x.device)
            if total > 24 * GIB:
                free = mm.get_free_memory(x.device) - mm.extra_reserved_memory()
                width = max(block.mlp.fc1.out_features, attn.qkv_proj.out_features)
                rows = projection_rows(total, free, len(x), x.shape[1], width, x.element_size())
        spans = list(windows(mod_segments,len(x),rows))
        h, d = attn.heads, attn.head_dim
        qkv = x.new_empty((len(x),3,h,d)) if len(spans) > 1 else None
        qw = mm.cast_to(attn.q_norm.weight, device=x.device)
        kw = mm.cast_to(attn.k_norm.weight, device=x.device)
        with staged(attn.qkv_proj, x, pairs.get("attn.qkv_proj",())) as project:
            for span, seg in spans:
                z = _mod_scale_shift(block.norm1(x[span]), sa, ca, seg)
                buf = project(z).view(-1,3,h,d)
                q,k,_ = buf.unbind(1)
                ck.rms_rope_split_half_(q[None], k[None], rope_freqs[:,span], qw, kw,
                                        epsilon=attn.q_norm.eps, rot_dim=rope_freqs.shape[-3]*2)
                if qkv is None:
                    qkv = buf
                else:
                    qkv[span].copy_(buf)
                del buf,q,k,_,z
        del project
        # Avoid an S x S score matrix and a second full QKV allocation.
        q,k,v = [part.transpose(0,1)[None] for part in qkv.unbind(1)]
        with staged(attn.out_proj, x, pairs.get("attn.out_proj",())) as project:
            full = attention_output(q, k, v)
            if trace:
                logging.info("Omni 2: %d tokens, query rows %d, projection rows %d", len(x),
                             len(x) if full is not None else min(ROWS,len(x)), min(rows,len(x)))
            outputs = windows(mod_segments,len(x),ROWS) if full is None and rows > ROWS else spans
            for span, seg in outputs:
                o = full[:,:,span] if full is not None else dense_attention(q[:,:,span],k,v)
                _mod_gate(x[span], ga, project(o.transpose(1,2).reshape(-1,h*d)), seg)
                del o
        del q,k,v,qkv,project,full
        with staged(block.mlp.fc1, x, pairs.get("mlp.fc1",())) as up, \
             staged(block.mlp.fc2, x, pairs.get("mlp.fc2",())) as down:
            for span, seg in spans:
                z = _mod_scale_shift(block.norm2(x[span]), sm, cm, seg)
                gate, value = up(z).chunk(2,dim=-1)
                _mod_gate(x[span], gm, down(F.silu(gate).mul_(value)), seg)
                del gate,value,z
        return x
    return forward
