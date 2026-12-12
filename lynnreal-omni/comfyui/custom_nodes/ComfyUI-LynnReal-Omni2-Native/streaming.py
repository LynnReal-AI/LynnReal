"""Bound temporary activations without pruning attention keys or changing the FFN."""
from contextlib import contextmanager

import torch
import torch.nn.functional as F
import comfy.ops
import comfy.model_management as mm
from comfy.ldm.minimax.model import _mod_scale_shift, _mod_gate
from comfy.quant_ops import ck

ROWS = 8192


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


def windows(segments, length):
    for first in range(0, length, ROWS):
        stop = min(first + ROWS, length)
        local = []
        for a,b,idx in segments:
            lo, hi = max(a,first), min(b,stop)
            if lo < hi:
                if isinstance(idx, torch.Tensor):
                    idx = idx[lo-a:hi-a]
                local.append((lo-first,hi-first,idx))
        yield slice(first,stop), local


def streamed_block(block, pairs):
    """Pack QKV in tiles. Read all keys/values for each query tile, then update the residual."""
    attn = block.attn

    def forward(x, t_emb, mod_segments, rope_freqs, transformer_options=None, attention=None):
        if attention is not None:
            raise ValueError("Use the full workflow for external attention replacements")
        sa, ca, ga, sm, cm, gm = block.adaln_proj(t_emb)
        spans = list(windows(mod_segments,len(x)))
        h, d = attn.heads, attn.head_dim
        qkv = x.new_empty((len(x),3,h,d))
        qw = mm.cast_to(attn.q_norm.weight, device=x.device)
        kw = mm.cast_to(attn.k_norm.weight, device=x.device)
        with staged(attn.qkv_proj, x, pairs.get("attn.qkv_proj",())) as project:
            for span, seg in spans:
                z = _mod_scale_shift(block.norm1(x[span]), sa, ca, seg)
                buf = project(z).view(-1,3,h,d)
                q,k,_ = buf.unbind(1)
                ck.rms_rope_split_half_(q[None], k[None], rope_freqs[:,span], qw, kw,
                                        epsilon=attn.q_norm.eps, rot_dim=rope_freqs.shape[-3]*2)
                qkv[span].copy_(buf)
                del buf,q,k,_,z
        del project
        # Avoid an S x S score matrix and a second full QKV allocation.
        q,k,v = [part.transpose(0,1)[None] for part in qkv.unbind(1)]
        with staged(attn.out_proj, x, pairs.get("attn.out_proj",())) as project:
            for span, seg in spans:
                if x.is_cuda:
                    from torch.nn.attention import SDPBackend, sdpa_kernel
                    with sdpa_kernel([SDPBackend.FLASH_ATTENTION, SDPBackend.EFFICIENT_ATTENTION]):
                        o = F.scaled_dot_product_attention(q[:,:,span], k, v)
                else:
                    o = F.scaled_dot_product_attention(q[:,:,span], k, v)
                _mod_gate(x[span], ga, project(o.transpose(1,2).reshape(-1,h*d)), seg)
                del o
        del q,k,v,qkv,project
        with staged(block.mlp.fc1, x, pairs.get("mlp.fc1",())) as up, \
             staged(block.mlp.fc2, x, pairs.get("mlp.fc2",())) as down:
            for span, seg in spans:
                z = _mod_scale_shift(block.norm2(x[span]), sm, cm, seg)
                gate, value = up(z).chunk(2,dim=-1)
                _mod_gate(x[span], gm, down(F.silu(gate).mul_(value)), seg)
                del gate,value,z
        return x
    return forward
