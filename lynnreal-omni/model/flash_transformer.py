"""Native Flash H3 transformer and its inference-only W8A8 projections."""

from types import MethodType

import torch
from torch import nn
from torch.utils.checkpoint import checkpoint
from diffusers.models.transformers.transformer_minimax_h3 import (
    MINIMAX_H3_MODALITY_NUM, MiniMaxH3RotaryPosEmbed, MiniMaxH3TransformerOutput,
)
import diffusers.models.transformers.transformer_minimax_h3 as h3
from diffusers.models.modeling_utils import get_parameter_dtype

# SolarWM looks up this helper during import.
if not hasattr(h3, "get_parameter_dtype"):
    h3.get_parameter_dtype = get_parameter_dtype

from solarwm.backends.minimax_h3.model import MiniMaxH3TransformerBlock, SolarMiniMaxH3Transformer3DModel
from solarwm.backends.minimax_h3.optional import H3_FP32_PARAMETER_NAMES

from w8a8 import TARGETS, packed_forward, weight_quant

BLOCKS = 42
FP32_OWNERS = tuple(sorted({name.rsplit(".", 1)[0] for name in H3_FP32_PARAMETER_NAMES}))
PREFIX, SUFFIX, STRIDE = 2, 14, 2


def flash_quantized_forward(self, rows):
    quantized, scale = weight_quant(self.weight.float())
    return packed_forward(rows, quantized, scale)


def condition_safe_compression_layout(position_ids, video_indices, stride=2):
    """Select true latent-video rows per rotary frame, never Qwen image rows.

    Modality tags are NOT sequence ownership: Qwen image embeddings inside
    text_indices also have tag 0. Preserve every non-video row exactly. This
    helper does not alter positions, tags, weights or the running model.
    """
    import torch
    if stride < 2 or position_ids.ndim != 2 or video_indices.ndim != 1:
        raise ValueError("invalid compression layout/stride")
    count = len(position_ids)
    keep = torch.ones(count, dtype=torch.bool, device=position_ids.device)
    keep[video_indices] = False
    mapped = torch.arange(count, device=position_ids.device)
    times = position_ids.index_select(0, video_indices)[:, 0]
    for time in torch.unique(times):
        rows = video_indices[times == time]
        coords = position_ids.index_select(0, rows)
        h, hi = torch.unique(coords[:, 1], sorted=True, return_inverse=True)
        w, wi = torch.unique(coords[:, 2], sorted=True, return_inverse=True)
        cells = hi * len(w) + wi
        if len(rows) != len(h) * len(w) or torch.unique(cells).numel() != len(rows):
            # A time slice that is not a full spatial grid (for example the single
            # native-keyframe frame of a ti2v request) has no well-defined stride
            # selection, so keep every row of that slice untouched instead of
            # failing the request.
            keep[rows] = True
            continue
        hk = torch.unique(torch.cat((torch.arange(0, len(h), stride, device=h.device),
                                    torch.tensor([len(h)-1], device=h.device))))
        wk = torch.unique(torch.cat((torch.arange(0, len(w), stride, device=w.device),
                                    torch.tensor([len(w)-1], device=w.device))))
        selected = torch.isin(hi, hk) & torch.isin(wi, wk)
        keep[rows[selected]] = True
        grid = torch.empty(len(rows), dtype=torch.long, device=rows.device)
        grid[cells] = rows
        nearest_h = hk[(h[:, None] - h[hk][None, :]).abs().argmin(dim=1)]
        nearest_w = wk[(w[:, None] - w[wk][None, :]).abs().argmin(dim=1)]
        mapped[rows] = grid[nearest_h[hi] * len(w) + nearest_w[wi]]
    indices = keep.nonzero(as_tuple=False).flatten()
    offsets = torch.full((count,), -1, dtype=torch.long, device=position_ids.device)
    offsets[indices] = torch.arange(len(indices), device=position_ids.device)
    inverse = offsets[mapped]
    if bool((inverse < 0).any()):
        raise ValueError("compressed mapping refers to a dropped anchor")
    return indices, inverse, None, None


def frozen_refiner_forward(self, rows):
    base = torch.nn.functional.linear(rows, self.weight, self.bias)
    delta = torch.nn.functional.linear(rows, self.flash_refiner_a)
    return base + torch.nn.functional.linear(delta, self.flash_refiner_b)


def run_blocks(blocks, start, end, size, states, *conditioning):
    for first in range(start, end, size):
        group = tuple(blocks[index] for index in range(first, min(first + size, end)))
        if len(group) == 1:
            states = group[0](states, *conditioning)
            continue

        def run(value, *context, group=group):
            for block in group:
                value = block(value, *context)
            return value

        states = checkpoint(run, states, *conditioning, use_reentrant=False)
    return states


class FlashTDMTransformer(SolarMiniMaxH3Transformer3DModel):
    """The packed H3/AnyFlow ABI with Flash's three spatial resolution stages."""

    def spatial_layout(self, positions, videos):
        try:
            versions = (positions._version, videos._version)
        except RuntimeError:
            return condition_safe_compression_layout(positions, videos, STRIDE)[:2]
        cached = getattr(self, "_flash_tdm_layout", None)
        if cached is not None and positions is cached[0] and videos is cached[1] and versions == cached[2]:
            return cached[3]
        layout = condition_safe_compression_layout(positions, videos, STRIDE)[:2]
        self._flash_tdm_layout = (positions, videos, versions, layout)
        return layout

    def forward(
        self, hidden_states, audio_hidden_states, encoder_hidden_states,
        timestep, timestep_indices, token_tags, position_ids, video_indices,
        audio_indices, text_indices, attention_kwargs=None, return_dict=True, *,
        r_timestep=None, attention_mask=None, fused_prope=None,
    ):
        from solarwm.backends.minimax_h3.distributed import is_sequence_parallel_enabled
        from solarwm.backends.minimax_h3.model import get_parameter_dtype

        if (
            position_ids.ndim != 2 or position_ids.shape[1] != 3
            or token_tags.shape != position_ids.shape[:1]
            or timestep_indices.shape != token_tags.shape
            or is_sequence_parallel_enabled() or fused_prope not in (None, False)
            or attention_kwargs
        ):
            raise ValueError("Flash TDM requires a shared packed layout and the existing SP1 conditioning")
        if attention_mask is not None:
            raise ValueError("Flash TDM requires the existing full-KV preset")
        if not getattr(self, "assume_padless_inference", False):
            padding = token_tags < 0
            if bool(padding.any()):
                attention_mask = (~padding)[None, None, :]

        video = self.proj_in(hidden_states.to(get_parameter_dtype(self.proj_in)))
        audio = self.audio_proj_in(audio_hidden_states.to(get_parameter_dtype(self.audio_proj_in)))
        text = self.context_embedder(encoder_hidden_states.to(get_parameter_dtype(self.context_embedder)))
        if text.shape[1]:
            text = self.token_refiner(text)
        packed = text.new_zeros((text.shape[0], len(position_ids), text.shape[-1]))
        packed = packed.index_copy(1, text_indices, text)
        packed = packed.index_copy(1, video_indices, video.to(text.dtype))
        packed = packed.index_copy(1, audio_indices, audio.to(text.dtype))

        with torch.autocast(timestep.device.type, enabled=False):
            temb = self._time_condition(timestep, r_timestep, parameter_dtype=get_parameter_dtype)
        adaln = timestep_indices * MINIMAX_H3_MODALITY_NUM + token_tags.clamp_min(0)
        rotary = self.rope(position_ids)
        blocks = self.transformer_blocks
        size = getattr(blocks, "active_group_size", 1) if torch.is_grad_enabled() else 1
        boundary = len(blocks) - SUFFIX
        packed = run_blocks(blocks, 0, PREFIX, size, packed, temb, adaln, rotary, attention_mask)
        keep, inverse = self.spatial_layout(position_ids, video_indices)
        compact = packed.index_select(1, keep)
        compact_rotary = tuple(value.index_select(-2, keep) for value in rotary)
        compact_mask = None if attention_mask is None else attention_mask.index_select(-1, keep)
        compact_result = run_blocks(
            blocks, PREFIX, boundary, size, compact, temb,
            adaln.index_select(0, keep), compact_rotary, compact_mask,
        )
        packed = packed + (compact_result - compact).index_select(1, inverse)
        packed = run_blocks(blocks, boundary, len(blocks), size, packed, temb, adaln, rotary, attention_mask)

        packed = self.norm_out(packed, temb, timestep_indices).to(get_parameter_dtype(self.proj_out))
        video = self.proj_out(packed).index_select(1, video_indices)
        audio = self.audio_proj_out(packed).index_select(1, audio_indices)
        return MiniMaxH3TransformerOutput(sample=video, audio_sample=audio) if return_dict else (video, audio)


def construct_meta(config):
    with torch.device("meta"):
        model = FlashTDMTransformer.from_config(config)
        modules = tuple(model.named_modules())
        adapted = 0
        for name, layer in modules:
            if not name.startswith("token_refiner.refiner_blocks.") or not isinstance(layer, nn.Linear):
                continue
            layer.register_parameter("flash_refiner_a", nn.Parameter(torch.empty(32, layer.in_features)))
            layer.register_parameter("flash_refiner_b", nn.Parameter(torch.empty(layer.out_features, 32)))
            layer.forward = MethodType(frozen_refiner_forward, layer)
            adapted += 1
    if adapted != 12 or len(model.transformer_blocks) != BLOCKS or len(TARGETS) != 6:
        raise ValueError("Unexpected Flash block, quantization or refiner topology")
    for index in range(BLOCKS):
        for target in TARGETS:
            layer = model.get_submodule(f"transformer_blocks.{index}.{target}")
            if type(layer) is not nn.Linear or layer.bias is not None or layer.in_features % 8 or layer.out_features % 8:
                raise ValueError("Unexpected Flash W8A8 matrix")
            layer.forward = MethodType(flash_quantized_forward, layer)
    model.rope = MiniMaxH3RotaryPosEmbed(config["rope_freq_dim"], config["rope_theta"])
    return model
