"""Evaluate audio and text rows on steps that reuse the video velocity."""
from math import prod

import torch

from .kernels import indexed_ada
from .placement import GIB, free_ram
from .sparse_attention import packed_attention, scoped_dispatch


class HostAttentionCache:
    def __init__(self, device, blocks):
        self.device = device
        self.blocks = blocks
        self.stream = torch.cuda.Stream(device=device)
        self.pinned = {}
        self.pending = None

    def store(self, index, keys, values):
        if index not in self.pinned:
            self.pinned[index] = tuple(torch.empty(value.shape, dtype=value.dtype, device="cpu", pin_memory=True)
                                       for value in (keys, values))
        self.stream.wait_stream(torch.cuda.current_stream(self.device))
        with torch.cuda.stream(self.stream):
            for host, value in zip(self.pinned[index], (keys, values), strict=True):
                host.copy_(value, non_blocking=True)
                value.record_stream(self.stream)

    def prefetch(self, index):
        with torch.cuda.stream(self.stream):
            buffers = tuple(host.to(self.device, non_blocking=True) for host in self.pinned[index])
            ready = self.stream.record_event()
        self.pending = (index, buffers, ready)

    def get(self, index):
        expected, buffers, ready = self.pending
        if expected != index:
            raise RuntimeError("Attention cache received blocks out of order")
        self.pending = None
        if index + 1 < self.blocks:
            self.prefetch(index + 1)
        stream = torch.cuda.current_stream(self.device)
        stream.wait_event(ready)
        for value in buffers:
            value.record_stream(stream)
        return buffers

    def close(self):
        self.stream.synchronize()
        self.pinned.clear()


class AudioReuse:
    def __init__(self, core, cursor, plan, reuse):
        self.cursor = cursor
        self.steps = frozenset(reuse)
        self.capture_steps = {index - 1 for index in reuse if index - 1 not in reuse}
        self.kv = {}
        self.host = None
        self.blocks = len(core.transformer_blocks)
        self.calls = 0
        first = plan.forwards[0]
        self.tokens = first["position_ids"].shape[0]
        self.heads = core.config.num_attention_heads
        self.width = core.config.attention_head_dim
        active = torch.ones(self.tokens, dtype=torch.bool, device=plan.indices.device)
        active[plan.indices] = False
        self.rows = active.nonzero(as_tuple=True)[0]
        self.rotary = None

    def install(self, core, tdm):
        def capture(reference, block, q, k, v, kwargs):
            output = reference(q, k, v, **kwargs)
            if self.cursor.step in self.capture_steps:
                if not packed_attention(q, k, v, self.tokens, self.heads, kwargs):
                    raise ValueError("Audio reuse requires dense unmasked H3 attention")
                if self.host is None:
                    self.kv[block] = (k, v)
                else:
                    self.host.store(block, k, v)
            return output

        scoped_dispatch(core, tdm, range(self.blocks), capture)
        for index, block in enumerate(core.transformer_blocks):
            self.install_block(block, index, tdm)

    def assign_cache(self, policy):
        device = self.rows.device
        bytes_required = prod((self.tokens, self.heads, self.width)) * 4 * self.blocks
        available, _ = torch.cuda.mem_get_info(device)
        reclaimable = torch.cuda.memory_reserved(device) - torch.cuda.memory_allocated(device)
        if policy == "auto" and bytes_required + 3 * GIB <= available + reclaimable:
            return "device"
        if policy not in ("auto", "host"):
            raise ValueError("Unknown audio reuse cache policy")
        if bytes_required + 16 * GIB > free_ram():
            raise ValueError("Audio reuse requires more RAM for the pinned attention cache")
        self.host = HostAttentionCache(device, self.blocks)
        return "host"

    def install_block(self, block, index, tdm):
        original = block.forward
        attn = block.attn
        rows = self.rows

        def forward(hidden, temb, indices, rotary, attention_mask=None, adaln_table=None):
            if self.cursor.step not in self.steps:
                return original(hidden, temb, indices, rotary, attention_mask, adaln_table)
            if attention_mask is not None or adaln_table is not None or attn.fused_projections:
                raise ValueError("Audio reuse cannot apply the selected attention or AdaLN layout")
            if self.rotary is None:
                self.rotary = tuple(value.index_select(0, rows) for value in rotary)

            states = hidden.index_select(1, rows)
            clocks = indices.index_select(0, rows)
            shift_attn, scale_attn, gate_attn, shift_ff, scale_ff, gate_ff = block.adaln_proj(temb)
            norm = indexed_ada(block.norm1(states), scale_attn, shift_attn, clocks)
            query = attn.norm_q(attn.to_q(norm).unflatten(-1, (self.heads, self.width)))
            key = attn.norm_k(attn.to_k(norm).unflatten(-1, (self.heads, self.width)))
            value = attn.to_v(norm).unflatten(-1, (self.heads, self.width))
            query = tdm.h3._apply_rotary_emb(query, *self.rotary)
            key = tdm.h3._apply_rotary_emb(key, *self.rotary)
            packed_key, packed_value = self.host.get(index) if self.host is not None else self.kv[index]
            packed_key.index_copy_(1, rows, key)
            packed_value.index_copy_(1, rows, value)
            attended = tdm.h3.dispatch_attention_fn(query, packed_key, packed_value,
                                                    backend=getattr(attn.processor, "_attention_backend", None))
            output = attn.to_out[1](attn.to_out[0](attended.flatten(-2).to(query.dtype)))
            residual = indexed_ada(states, gate_attn, output, clocks, gate=True)
            norm = indexed_ada(block.norm2(residual), scale_ff, shift_ff, clocks)
            output = indexed_ada(residual, gate_ff, block.ff(norm), clocks, gate=True)
            self.calls += 1
            return hidden.index_copy_(1, rows, output)

        block.forward = forward

    def begin_step(self):
        if self.host is not None:
            self.host.prefetch(0)

    def finish_step(self, index):
        if index in self.steps and index + 1 not in self.steps:
            self.kv.clear()
        if self.host is not None and index == max(self.steps):
            self.host.close()
