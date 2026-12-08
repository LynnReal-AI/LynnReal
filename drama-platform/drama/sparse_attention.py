from math import ceil

import torch
import torch.nn.functional as F
from torch.nn.attention.flex_attention import BlockMask, flex_attention

from .state import write


BLOCK = 128


def mix_partitions(fine, fine_lse, coarse, coarse_lse):
    coarse_weight = torch.sigmoid(coarse_lse - fine_lse).unsqueeze(-1)
    return torch.lerp(fine.float(), coarse.float(), coarse_weight).to(fine.dtype)


class TileAttention:
    def __init__(self, protected_tokens, keep_fraction, *, compile_kernel=True, compensate=False):
        if protected_tokens.ndim != 1 or protected_tokens.dtype != torch.bool or not len(protected_tokens):
            raise ValueError("A boolean mask must cover the complete packed sequence")
        if not 0 < keep_fraction <= 1:
            raise ValueError("Tile density must be in (0, 1]")
        device = protected_tokens.device
        self.tokens = len(protected_tokens)
        self.blocks = ceil(self.tokens / BLOCK)
        self.padding = self.blocks * BLOCK - self.tokens
        tiles = torch.arange(self.blocks, device=device)
        self.protected = F.pad(protected_tokens, (0, self.padding)).view(self.blocks, BLOCK).any(-1)
        self.mandatory = (tiles[:, None] - tiles[None, :]).abs() <= 1
        self.mandatory |= self.protected[None, :]
        self.keep = min(self.blocks, max(ceil(keep_fraction * self.blocks), int(self.mandatory.sum(-1).max())))
        self.block_ids = tiles.to(torch.int32)
        self.counts = torch.where(self.protected, self.blocks, self.keep).to(torch.int32)
        self.log_lengths = (self.tokens - tiles * BLOCK).clamp_max(BLOCK).float().log()
        self.complete = self.tokens // BLOCK * BLOCK
        self.compiled = compile_kernel
        self.compensate = compensate and self.keep < self.blocks
        self.kernel = torch.compile(flex_attention, fullgraph=True) if compile_kernel else flex_attention
        self.mix = torch.compile(mix_partitions, fullgraph=True) if self.compensate and compile_kernel else mix_partitions
        self.coarse_options = None
        if self.compensate and device.type == "cuda" and torch.cuda.get_device_capability(device)[0] not in {9, 10}:
            self.coarse_options = {"BLOCK_M": 64, "BLOCK_N": 32, "num_stages": 1}

    def centres(self, tensor):
        full = tensor[..., :self.complete, :].unflatten(-2, (self.complete // BLOCK, BLOCK))
        centres = full.mean(dim=-2, dtype=torch.float32).to(tensor.dtype)
        if self.complete != self.tokens:
            tail = tensor[..., self.complete:, :].mean(dim=-2, keepdim=True, dtype=torch.float32).to(tensor.dtype)
            centres = torch.cat((centres, tail), dim=-2)
        return centres

    def select(self, q, k):
        scores = self.centres(q) @ self.centres(k).transpose(-1, -2)
        scores.masked_fill_(self.mandatory, torch.inf)
        indices = scores.topk(self.keep, dim=-1).indices.sort(dim=-1).values.to(torch.int32)
        return indices

    def mask(self, q, k, *, with_selection=False):
        if q.shape != k.shape or q.shape[-2] != self.tokens:
            raise ValueError("Tile attention requires matching full packed query and key tensors")
        batch, heads = q.shape[:2]
        indices = self.block_ids.expand(batch, heads, self.blocks, self.blocks).clone()
        mask_mod = None
        allowed = None
        if self.keep < self.blocks:
            selected = self.select(q, k)
            keep = indices[..., :self.keep]
            keep.copy_(torch.where(self.protected[:, None], keep, selected))
            if with_selection or not self.compiled:
                allowed = torch.zeros_like(indices, dtype=torch.bool)
                allowed.scatter_(-1, selected.long(), True)
                allowed |= self.protected[:, None]

            if not self.compiled:
                # The eager path uses the mask function directly.
                def mask_mod(b, h, query, key):
                    return allowed[b, h, query // BLOCK, key // BLOCK]
        counts = self.counts.expand(batch, heads, self.blocks).contiguous()
        mask = BlockMask.from_kv_blocks(counts, indices, BLOCK_SIZE=BLOCK,
                                        mask_mod=mask_mod, seq_lengths=(self.tokens, self.tokens))
        return (mask, allowed) if with_selection else mask

    def __call__(self, q, k, v, *, scale=None):
        if not self.compensate:
            return self.kernel(q, k, v, block_mask=self.mask(q, k), scale=scale)
        mask, allowed = self.mask(q, k, with_selection=True)
        fine, fine_lse = self.kernel(q, k, v, block_mask=mask, scale=scale, return_lse=True)
        log_lengths = self.log_lengths

        def missing_tiles(score, b, h, query, key):
            return torch.where(allowed[b, h, query // BLOCK, key], -torch.inf, score + log_lengths[key])

        coarse, coarse_lse = self.kernel(q, self.centres(k), self.centres(v), score_mod=missing_tiles,
                                         scale=scale, return_lse=True, kernel_options=self.coarse_options)
        return self.mix(fine, fine_lse, coarse, coarse_lse)


def scoped_dispatch(core, tdm, blocks, action):
    from solarwm.backends.minimax_h3 import model as solar_model

    reference = tdm.h3.dispatch_attention_fn
    active = None

    def observe(index, original):
        def forward(*args, **kwargs):
            nonlocal active
            previous, active = active, index
            try:
                return original(*args, **kwargs)
            finally:
                active = previous

        return forward

    for index in blocks:
        attn = core.transformer_blocks[index].attn
        attn.forward = observe(index, attn.forward)

    def dispatch(q, k, v, **kwargs):
        if active is None:
            return reference(q, k, v, **kwargs)
        return action(reference, active, q, k, v, kwargs)

    tdm.h3.dispatch_attention_fn = solar_model.dispatch_attention_fn = dispatch


def scoped_indices(core, options):
    blocks = set(options["blocks"])
    steps = set(options["steps"])
    if (not blocks or any(type(index) is not int or not 0 <= index < len(core.transformer_blocks) for index in blocks)
            or not steps or any(type(step) is not int or not 0 <= step < 30 for step in steps)):
        raise ValueError("Invalid sparse attention blocks or steps")
    return blocks, steps


def packed_attention(q, k, v, tokens, heads, kwargs):
    return (q.ndim == 4 and q.dtype == k.dtype == v.dtype == torch.bfloat16
            and q.shape == k.shape == v.shape and q.shape[1:3] == (tokens, heads)
            and kwargs.get("attn_mask") is None and not kwargs.get("is_causal")
            and not kwargs.get("dropout_p") and kwargs.get("parallel_config") is None)


def install_sparse_attention(core, tdm, cursor, protected, options):
    blocks, steps = scoped_indices(core, options)
    heads = core.config.num_attention_heads
    candidate = TileAttention(protected, options["fraction"], compensate=options.get("compensate", False))
    protected_queries = protected.nonzero().flatten()
    calls = [0]

    def dispatch(reference, index, q, k, v, kwargs):
        if cursor.step not in steps or not packed_attention(q, k, v, protected.numel(), heads, kwargs):
            return reference(q, k, v, **kwargs)
        output = candidate(*(value.transpose(1, 2) for value in (q, k, v)), scale=kwargs.get("scale"))
        output = output.transpose(1, 2).contiguous()
        if protected_queries.numel():
            exact = reference(q.index_select(1, protected_queries), k, v, **kwargs)
            output.index_copy_(1, protected_queries, exact)
        calls[0] += 1
        return output

    scoped_dispatch(core, tdm, blocks, dispatch)
    return calls


def audit_sparse_attention(core, tdm, cursor, protected, options, path):
    """Measure sparse alternatives on real Q/K/V while returning the dense result."""
    blocks, steps = scoped_indices(core, options)
    selected_heads = options["heads"]
    fractions = options["fractions"]
    heads = core.config.num_attention_heads
    if (not fractions or not selected_heads or sorted(set(selected_heads)) != selected_heads
            or any(type(index) is not int or not 0 <= index < heads for index in selected_heads)):
        raise ValueError("Invalid sparse attention audit densities or heads")
    candidates = [(density, TileAttention(protected, density)) for density in fractions]
    head_ids = torch.tensor(selected_heads, device=protected.device)
    reports = []

    def dispatch(reference, active, q, k, v, kwargs):
        output = reference(q, k, v, **kwargs)
        if cursor.step not in steps or not packed_attention(q, k, v, protected.numel(), heads, kwargs):
            return output
        qs, ks, vs, exact = (value.index_select(2, head_ids).transpose(1, 2).contiguous()
                            for value in (q, k, v, output))
        protected_tiles = candidates[0][1].protected.repeat_interleave(BLOCK)[:q.shape[1]]
        row = {"step": cursor.step, "block": active, "heads": selected_heads, "tokens": q.shape[1], "density": []}
        for density, candidate in candidates:
            approximate = candidate(qs, ks, vs, scale=kwargs.get("scale"))
            error = {}
            for name, mask in (("global", protected_tiles), ("sparse", ~protected_tiles)):
                target, predicted = (tensor[:, :, mask].float() for tensor in (exact, approximate))
                target, predicted = (tensor.flatten(2) for tensor in (target, predicted))
                normalized = (target - predicted).norm(dim=-1) / target.norm(dim=-1).clamp_min(1e-8)
                error[name] = normalized[0].cpu().tolist()
            row["density"].append({"fraction": density, "relative_error": error})
        reports.append(row)
        write(path, reports)
        return output

    scoped_dispatch(core, tdm, blocks, dispatch)
