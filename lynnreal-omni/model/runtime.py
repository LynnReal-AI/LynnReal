"""Native H3 inference operators."""

from __future__ import annotations

import ctypes


from functools import partial, wraps


from contextlib import contextmanager, nullcontext


from pathlib import Path


from types import MethodType, SimpleNamespace


import gc


import hashlib


import json


import os


import sys


import tempfile


import time


import numpy as np


from PIL import Image, ImageOps


import torch


from torch import nn


import torch.nn.functional as F


from torch.utils.checkpoint import checkpoint


from diffusers.modular_pipelines.minimax_h3.packing import (
    MINIMAX_H3_KEYFRAME_NOISE_AUG,
    MINIMAX_H3_PIXEL_MEAN,
    MINIMAX_H3_PIXEL_STD,
    MINIMAX_H3_TEXT_TAG,
    build_row_timesteps,
    build_packed_sequence,
    patchify_video_latents,
    unpatchify_video_tokens,
    _temporal_position_grid,
    _ROPE_FRAME_RESCALE,
)


import diffusers.models.transformers.transformer_minimax_h3 as h3


from diffusers import ComponentsManager


from diffusers.modular_pipelines.minimax_h3 import before_encoder, MiniMaxH3Reference


from diffusers.modular_pipelines.minimax_h3.encoders import MiniMaxH3TextEncoderStep, MINIMAX_H3_TEXT_ENCODER_LAYER


from diffusers.modular_pipelines.minimax_h3.modular_blocks_minimax_h3 import MiniMaxH3Blocks, MiniMaxH3Ref2VABlocks


from diffusers.modular_pipelines.minimax_h3.before_encoder import MiniMaxH3Ref2VASetupStep


from diffusers.modular_pipelines.minimax_h3.before_denoise import MiniMaxH3Ref2VAPrepareLayoutStep


from diffusers.modular_pipelines.minimax_h3.packing_ref2va import (
    reference_media_to_uint8,
    resample_reference_frames,
    prepare_reference_image,
)


LORA_TARGETS = ("to_q", "to_k", "to_v", "to_out.0", "ff.net.0.proj", "ff.net.2",
                "adaln_proj.linear", "norm_out.linear", "proj_in", "audio_proj_in",
                "context_embedder", "proj_out", "audio_proj_out")


VIDEO_PATCH_DIM, AUDIO_CHANNELS = (96, 32)


WEIGHTS = Path("LynnReal-Omni-2-base")


IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def scale_noise(sample: torch.Tensor, timestep: float, noise: torch.Tensor) -> torch.Tensor:
    """Rectified-flow forward process `x_t = t*x_0 + (1 - t)*noise` (== `MiniMaxH3Scheduler.scale_noise`)."""
    return timestep * sample + (1.0 - timestep) * noise


class NativeTrajectory:
    """Native cached conditioning, fixed reference rows and seeded video/audio noise."""

    def __init__(self, condition_iter, device):
        self.condition_iter = condition_iter
        self.device = device
        self.index = None

    def reset(self, entry=None, generator=None):
        """Draw a fresh conditioning entry and fresh target noise; park the grid index at 0.

        `entry`/`generator` are the deterministic-validation escape hatches: sampling passes
        a fixed entry and a seeded generator so the student and the teacher share one noise
        draw and every rank reproduces the same trajectory. Training leaves both `None`.
        """
        if entry is None:
            entry = next(self.condition_iter)
        self.entry = entry
        self.layout = entry["layout"]
        self.prompt_embeds = entry["prompt"].to(self.device)
        self.indices = {
            name: getattr(self.layout, name).to(self.device)
            for name in ("token_tags", "position_ids", "video_indices", "audio_indices", "text_indices")
        }
        self.num_condition_video_rows = int(self.layout.num_condition_video_rows)
        self.num_condition_audio_rows = int(self.layout.num_condition_audio_rows)
        num_target_video_rows = int(self.layout.video_indices.shape[0]) - self.num_condition_video_rows
        num_target_audio_rows = int(self.layout.audio_indices.shape[0]) - self.num_condition_audio_rows
        if self.num_condition_video_rows > 0:
            condition = entry["clean_condition"].to(self.device, torch.float32)
            if condition.shape[0] != self.num_condition_video_rows:
                raise RuntimeError(
                    f"clean_condition rows {condition.shape[0]} != layout condition rows {self.num_condition_video_rows}"
                )
            # Extra clean sink rows never need noise. Preserve the original one-sink
            # RNG stream for the Pose reference, target video and stereo audio.
            extra = entry.get("extra_clean_sink_rows", 0)
            condition_noise = torch.randn(condition[extra:].shape, generator=generator, device="cpu", dtype=torch.float32).to(
                self.device
            )
            condition_rows = scale_noise(condition[extra:], MINIMAX_H3_KEYFRAME_NOISE_AUG, condition_noise)
            if extra:
                condition_rows = torch.cat((condition[:extra], condition_rows))
        else:
            condition_rows = None
        target_video = torch.randn(
            num_target_video_rows, VIDEO_PATCH_DIM, generator=generator, device="cpu", dtype=torch.float32
        ).to(self.device)
        self.video = torch.cat([condition_rows, target_video]) if condition_rows is not None else target_video
        if self.num_condition_audio_rows > 0:
            audio_condition = entry["audio_condition"].to(self.device, torch.float32)
            target_audio = torch.randn(
                num_target_audio_rows, AUDIO_CHANNELS, generator=generator, device="cpu", dtype=torch.float32
            ).to(self.device)
            self.audio = torch.cat([audio_condition, target_audio])
        else:
            self.audio = torch.randn(
                num_target_audio_rows, AUDIO_CHANNELS, generator=generator, device="cpu", dtype=torch.float32
            ).to(self.device)
        self.index = 0
        self._clock_cache = {}

    def forward_kwargs(self, video_time, audio_time):
        """Everything but the two latent streams for one forward at `(video_time, audio_time)`."""
        cache_key=(float(video_time),float(audio_time))
        if cache_key in self._clock_cache:return dict(self._clock_cache[cache_key])
        if self.num_condition_video_rows > 0 or self.num_condition_audio_rows > 0:
            condition_video_time = max(float(video_time), MINIMAX_H3_KEYFRAME_NOISE_AUG)
            condition_audio_time = 1.0
        else:
            condition_video_time = float(video_time)
            condition_audio_time = 1.0
        unique_timesteps, timestep_indices = build_row_timesteps(
            self.layout, float(video_time), float(audio_time), condition_video_time, condition_audio_time
        )
        result=dict(
            encoder_hidden_states=self.prompt_embeds,
            timestep=unique_timesteps.to(self.device),
            timestep_indices=timestep_indices.to(self.device),
            return_dict=False,
            **self.indices,
        )

        if len(self._clock_cache)>=32:self._clock_cache.pop(next(iter(self._clock_cache)))
        self._clock_cache[cache_key]=result
        return dict(result)

    def generated(self, video, audio):
        """Drop the conditioning rows, returning only the generated tail of each stream."""
        return (video[self.num_condition_video_rows :], audio[self.num_condition_audio_rows :])

    def with_generated(self, video_tail, audio_tail):
        """Re-attach the request's fixed conditioning rows in front of a new generated tail."""
        video = (
            torch.cat([self.video[: self.num_condition_video_rows], video_tail])
            if self.num_condition_video_rows > 0
            else video_tail
        )
        audio = (
            torch.cat([self.audio[: self.num_condition_audio_rows], audio_tail])
            if self.num_condition_audio_rows > 0
            else audio_tail
        )
        return (video, audio)


def tdm_schedule(device, steps):
    """Shared base-sigma grid mapped to H3's video/audio flow schedules."""
    base_sigma = torch.linspace(1, 0, steps + 1, device=device)
    video_times = 1 - 12 * base_sigma / (1 + 11 * base_sigma)
    audio_times = 1 - 3 * base_sigma / (1 + 2 * base_sigma)
    return (base_sigma, video_times, audio_times)


class NativeRequest:

    def __init__(self, entry, device, seed):
        self.entry, self.caption = (entry, entry.get("caption", ""))
        self.trajectory = NativeTrajectory(iter(()), device)
        self.trajectory.reset(entry, torch.Generator().manual_seed(seed))
        self.noise = tuple(
            (x.detach().clone() for x in self.trajectory.generated(self.trajectory.video, self.trajectory.audio))
        )
        pose_noise = entry.get("pose_noise")
        if pose_noise is not None:
            if pose_noise.shape != self.noise[0].shape:
                raise ValueError("The global pose noise does not match this window")
            self.noise = pose_noise.to(self.noise[0]), self.noise[1]
        self.paired_audio = bool(entry["has_audio"])
        self.audio_valid = int(entry["output_frames"]) > 1
        self.valid_audio_rows = self.noise[1].shape[0]

    def predict(self, model, video, audio, tv, ta, r_video=None):
        v, a = self.trajectory.with_generated(video, audio)
        kwargs = self.trajectory.forward_kwargs(float(tv), float(ta))
        layout = self.trajectory.layout
        rows = self.trajectory.indices["video_indices"][layout.num_condition_video_rows:]
        v, a = predict_curriculum(model, v[None], a[None], kwargs, rows, r_video)
        return self.trajectory.generated(v[0].float(), a[0].float())

    def clamp(self, video):
        return video

    def mask(self, value):
        return value

    def as_video(self, value):
        from diffusers.modular_pipelines.minimax_h3.packing import unpatchify_video_tokens

        return unpatchify_video_tokens(value, *self.entry["latent_shape"], 24, (1, 2, 2))

    def from_video(self, value):
        from diffusers.modular_pipelines.minimax_h3.packing import patchify_video_latents

        return patchify_video_latents(value, (1, 2, 2))


CHUNK_TOKENS = 2048


CHUNK_THRESHOLD = 16384


def find_training_recompute_blocks(model):
    """Return H3 blocks that define FFN chunking on the concrete class.

    Activation-checkpoint and FSDP wrappers forward unknown attributes to the
    wrapped block. ``hasattr(wrapper, method_name)`` therefore reports both the
    wrapper and the underlying block, turning 50 logical blocks into 100 hits.
    Resolve the method on the concrete class so transparent wrappers are not
    mistaken for additional transformer blocks.
    """
    method_name = "set_training_feed_forward_chunking"
    return tuple((unit for unit in model.modules() if callable(getattr(type(unit), method_name, None))))


def chunked_ffn(ff, value, chunk_size, recompute, assembly="legacy"):
    if chunk_size < 1 or assembly not in ("legacy", "split_cat"):
        raise ValueError("invalid FFN chunk policy")

    def run(chunk):
        return checkpoint(ff, chunk, use_reentrant=False) if recompute else ff(chunk)

    if assembly == "legacy":
        result = torch.empty_like(value)
        for start in range(0, value.shape[1], chunk_size):
            end = min(start + chunk_size, value.shape[1])
            result[:, start:end] = run(value[:, start:end])
        return result
    chunks = value.split(chunk_size, dim=1)
    outputs = [run(chunk).to(value.dtype) for chunk in chunks]
    return torch.cat(outputs, dim=1)


def h3_block_forward(
    self,
    hidden_states: torch.Tensor,
    temb: torch.Tensor,
    adaln_indices: torch.Tensor,
    rotary_emb: tuple[torch.Tensor, torch.Tensor],
    attention_mask: torch.Tensor | None = None,
    adaln_table: torch.Tensor | None = None,
) -> torch.Tensor:
    if adaln_table is None:
        shift_msa, scale_msa, gate_msa, shift_mlp, scale_mlp, gate_mlp = self.adaln_proj(temb)
    else:
        shift_msa, scale_msa, gate_msa, shift_mlp, scale_mlp, gate_mlp = adaln_table.chunk(6, dim=-1)
    attention_args = (hidden_states, shift_msa, scale_msa, gate_msa, adaln_indices, rotary_emb, attention_mask)
    if torch.is_grad_enabled() and getattr(self, "_training_attention_checkpoint", False):
        hidden_states = torch.utils.checkpoint.checkpoint(
            self._attention_residual, *attention_args, True, use_reentrant=False, preserve_rng_state=False
        )
    else:
        hidden_states = self._attention_residual(*attention_args)
    del attention_args, shift_msa, scale_msa, gate_msa
    residual = hidden_states
    defer_gates = getattr(self, "_training_defer_adaln_gates", True)
    pointwise = getattr(self, "_h3_pointwise_kernel", None)
    shift_mlp, scale_mlp = (self._select_adaln(table, adaln_indices) for table in (shift_mlp, scale_mlp))
    if not defer_gates:
        gate_mlp = self._select_adaln(gate_mlp, adaln_indices)
    norm_hidden_states = self.norm2(hidden_states)
    if pointwise is None:
        norm_hidden_states = norm_hidden_states * (1.0 + scale_mlp) + shift_mlp
    else:
        norm_hidden_states = pointwise("modulate", norm_hidden_states, scale_mlp, shift_mlp)
    del shift_mlp, scale_mlp
    # Keep BF16 GEMM shapes identical in rollout, VJP replay and validation.
    # Full-sequence versus chunked FFNs can differ numerically after 50 blocks.
    if (
        self._training_ff_chunk_size
        and (norm_hidden_states.shape[1] > self._training_ff_chunk_threshold)
    ):
        ff_output = chunked_ffn(
            self.ff,
            norm_hidden_states,
            self._training_ff_chunk_size,
            self._training_ff_checkpoint and torch.is_grad_enabled(),
            assembly=getattr(self, "_training_ff_assembly", "legacy"),
        )
    else:
        ff_output = self.ff(norm_hidden_states)
    if defer_gates:
        gate_mlp = self._select_adaln(gate_mlp, adaln_indices)
    native_mlp_residual = torch.is_grad_enabled() and getattr(self, "_training_native_mlp_residual", True)
    if pointwise is None or native_mlp_residual:
        hidden_states = residual + gate_mlp * ff_output
    else:
        hidden_states = pointwise("gated_residual", residual, gate_mlp, ff_output)
    return hidden_states


def install_block_forward():
    h3.MiniMaxH3TransformerBlock.forward = h3_block_forward


class NativeForwardHopperBackward(torch.autograd.Function):
    """Keep native attention outputs/LSE; use Hopper's faster backward."""

    @staticmethod
    def forward(ctx, q, k, v, scale):
        result = torch.ops.aten._scaled_dot_product_flash_attention.default(
            q.transpose(1, 2), k.transpose(1, 2), v.transpose(1, 2), 0.0, False, False, scale=scale
        )
        output = result[0].transpose(1, 2)
        ctx.save_for_backward(q, k, v, output, result[1][..., : q.shape[1]].contiguous())
        ctx.scale = q.shape[-1] ** (-0.5) if scale is None else scale
        return output

    @staticmethod
    @torch.autograd.function.once_differentiable
    def backward(ctx, gradient):
        from flash_attn_interface import _flash_attn_backward

        q, k, v, output, lse = ctx.saved_tensors
        dq, dk, dv = (torch.empty_like(q), torch.empty_like(k), torch.empty_like(v))
        _flash_attn_backward(
            gradient,
            q,
            k,
            v,
            output,
            lse,
            dq=dq,
            dk=dk,
            dv=dv,
            softmax_scale=ctx.scale,
            is_causal=False,
            deterministic=torch.are_deterministic_algorithms_enabled(),
        )
        return (dq, dk, dv, None)


def _fa3_forward(q, k, v, **kwargs):
    import diffusers.models.attention_dispatch as dispatch

    out, lse, *_ = dispatch.flash_attn_3_func(q=q, k=k, v=v, window_size=(-1, -1), return_attn_probs=True, **kwargs)
    return (out, lse.permute(0, 2, 1))


def inference_attention(device=None):
    """Keep Hopper FA3 and use validated PyTorch Flash SDPA on other GPUs."""
    requested = "auto" if torch.cuda.get_device_capability(device)[0] == 9 else "_native_flash"
    backend, details = training_attention(requested)
    if details["implementation"] not in {"upstream_fa3_autograd", "_native_flash"}:
        raise RuntimeError(f"Unsupported inference attention: {details}")
    return backend, details


def training_attention(requested="auto"):
    """Prefer FA3 on Hopper only after checking forward AND Q/K/V gradients."""
    import diffusers.models.attention_dispatch as dispatch
    from diffusers.models.attention_dispatch import dispatch_attention_fn
    from torch.nn.attention import SDPBackend, sdpa_kernel

    hybrid = requested == "native_fa3_backward"
    if hybrid and torch.cuda.get_device_capability()[0] != 9:
        raise RuntimeError("native_fa3_backward requires a Hopper GPU")
    candidates = (
        ["_native_flash"] if hybrid else ["_flash_3", "flash", "_native_flash"] if requested == "auto" else [requested]
    )
    failures = []
    generator = torch.Generator(device="cuda").manual_seed(2718)
    for backend in candidates:
        if backend == "_flash_3" and torch.cuda.get_device_capability()[0] != 9:
            continue
        restore = None
        try:
            if backend == "_flash_3":
                if not callable(getattr(dispatch, "flash_attn_3_func", None)):
                    raise RuntimeError("upstream FA3 is unavailable")
                restore = dispatch._wrapped_flash_attn_3
                dispatch._wrapped_flash_attn_3 = _fa3_forward
            checks = []
            for head_dim in (96, 128):
                inputs = [
                    torch.randn(
                        1, n, 4, head_dim, device="cuda", dtype=torch.bfloat16, generator=generator
                    ).requires_grad_(True)
                    for n in (131, 127, 127)
                ]
                ref = [x.detach().float().requires_grad_(True) for x in inputs]
                with sdpa_kernel(SDPBackend.MATH):
                    expected = torch.nn.functional.scaled_dot_product_attention(
                        *(x.transpose(1, 2) for x in ref), dropout_p=0.0, is_causal=False
                    ).transpose(1, 2)
                actual = (
                    NativeForwardHopperBackward.apply(*inputs, None)
                    if hybrid and head_dim == 128
                    else dispatch_attention_fn(*inputs, dropout_p=0.0, is_causal=False, backend=backend)
                )
                actual.float().square().mean().backward()
                expected.square().mean().backward()
                errors = [
                    float((a.float() - b).norm() / b.norm().clamp_min(1e-08))
                    for a, b in [(actual, expected), *((a.grad, b.grad) for a, b in zip(inputs, ref))]
                ]
                if any((not x < 0.03 for x in errors)):
                    raise ValueError(f"numerical forward/backward errors {errors}")
                checks.append(dict(head_dim=head_dim, relative_errors=errors))
            return (
                backend,
                dict(
                    checks=checks,
                    failures=failures,
                    implementation=(
                        "native_forward_fa3_backward" if hybrid else "upstream_fa3_autograd" if restore else backend
                    ),
                ),
            )
        except Exception as exc:
            if restore:
                dispatch._wrapped_flash_attn_3 = restore
            if isinstance(exc, torch.cuda.OutOfMemoryError):
                raise
            failures.append(f"{backend}: {type(exc).__name__}: {str(exc)[:250]}")
    raise RuntimeError(f"no validated training attention: {failures}")


import triton


import triton.language as tl


from triton.language.extra.cuda import libdevice


from torch.autograd.function import once_differentiable


@triton.jit
def _round_bf16(value):
    # Explicit PTX conversion makes the eager BF16 boundary observable to
    # the compiler, including between the two multiplies and final add.
    rounded = tl.inline_asm_elementwise(
        'cvt.rn.bf16.f32 $0, $1;', constraints='=h,f', args=[value],
        dtype=tl.bfloat16, is_pure=True, pack=1)
    return rounded.to(tl.float32)


@triton.jit
def _divide_preserve_subnormal(a, b):
    # tl.div_rn emits div.rn.ftz.f32 in this Triton build. Native CUDA SiLU
    # preserves these subnormal BF16 inputs; explicit PTX must omit .ftz.
    return tl.inline_asm_elementwise('div.rn.f32 $0, $1, $2;', constraints='=f,f,f',
                                    args=[a,b], dtype=tl.float32, is_pure=True, pack=1)


@triton.jit
def _elementwise(A, B, C, DY, OUT, DA, DB, DC, COUNT,
                 KIND: tl.constexpr, BACKWARD: tl.constexpr, BLOCK: tl.constexpr):
    # Address arithmetic only: cast BEFORE multiplying. Native HD reference
    # batches can exceed 2**31 elements; falling back to eager then allocates
    # several extra full-sequence intermediates and caused step201's OOM.
    i = tl.program_id(0).to(tl.int64) * BLOCK + tl.arange(0, BLOCK)
    valid = i < COUNT
    if not BACKWARD or KIND == 0:
        a = tl.load(A+i, valid, 0).to(tl.float32)
    b = tl.load(B+i, valid, 0).to(tl.float32)
    if BACKWARD:
        dy = tl.load(DY+i, valid, 0).to(tl.float32)
        if KIND == 0:
            da, db, dc = dy * _round_bf16(1.0+b), dy*a, dy
        else:
            c = tl.load(C+i, valid, 0).to(tl.float32)
            da, db, dc = dy, dy*c, dy*b
        if KIND == 0:
            tl.store(DA+i, da, valid)
        tl.store(DB+i, db, valid)
        if KIND == 1:
            tl.store(DC+i, dc, valid)
    else:
        c = tl.load(C+i, valid, 0).to(tl.float32)
        if KIND == 0:
            out = _round_bf16(a * _round_bf16(1.0+b)) + c
        else:
            out = a + _round_bf16(b*c)
        tl.store(OUT+i, out, valid)


@triton.jit
def _swiglu(X, DY, Y, DX, COUNT, WIDTH: tl.constexpr,
            BACKWARD: tl.constexpr, BLOCK: tl.constexpr):
    # The interleaved input address can exceed int32 even when COUNT does not.
    i = tl.program_id(0).to(tl.int64)*BLOCK + tl.arange(0, BLOCK)
    valid = i < COUNT
    source = (i // WIDTH)*(WIDTH*2) + i % WIDTH
    hidden = tl.load(X+source, valid, 0).to(tl.float32)
    gate = tl.load(X+source+WIDTH, valid, 0).to(tl.float32)
    denom = 1.0 + libdevice.exp(-gate)
    silu = _round_bf16(_divide_preserve_subnormal(gate, denom))
    if BACKWARD:
        dy = tl.load(DY+i, valid, 0).to(tl.float32)
        upstream = _round_bf16(dy*hidden)
        sigmoid = _divide_preserve_subnormal(1.0, denom)
        # CUDA's native SiLU derivative contracts just this FP32 add/mul.
        derivative = tl.fma(gate, 1.0-sigmoid, 1.0)
        gate_gradient = (upstream*sigmoid)*derivative
        tl.store(DX+source, _round_bf16(dy*silu), valid)
        tl.store(DX+source+WIDTH, _round_bf16(gate_gradient), valid)
    else:
        tl.store(Y+i, _round_bf16(hidden*silu), valid)


def pointwise_forward(name, values):
    if name == 'swiglu':
        x = values[0]
        shape = (*x.shape[:-1], x.shape[-1]//2)
        out = torch.empty(shape, dtype=x.dtype, device=x.device)
        count = out.numel()
        _swiglu[(triton.cdiv(count, 512),)](x, out, out, x, count, shape[-1], False, 512,
                                         num_warps=4, enable_fp_fusion=False)
    else:
        out = torch.empty_like(values[0])
        count = out.numel()
        _elementwise[(triton.cdiv(count, 1024),)](
            *values, out, out, out, out, out, count, int(name=='gated_residual'), False, 1024,
            num_warps=4, enable_fp_fusion=False)
    return out


def pointwise_backward(name, gradient, values):
    if name == 'swiglu':
        x = values[0]
        dx = torch.empty_like(x)
        count = gradient.numel()
        _swiglu[(triton.cdiv(count, 512),)](
            x, gradient, gradient, dx, count, x.shape[-1]//2, True, 512,
            num_warps=4, enable_fp_fusion=False)
        return (dx,)
    # Identity branches return a view of the incoming gradient. There is
    # no write into it and no gradient quantization or accumulation here.
    identity = 2 if name == 'modulate' else 0
    grads = tuple(gradient.reshape_as(x) if i == identity else torch.empty_like(x)
                  for i,x in enumerate(values))
    count = gradient.numel()
    _elementwise[(triton.cdiv(count, 1024),)](
        *values, gradient, gradient, *grads, count, int(name=='gated_residual'), True, 1024,
        num_warps=4, enable_fp_fusion=False)
    return grads


def pointwise_eager(name, *values):
    if name == 'modulate':
        hidden, scale, shift = values
        return hidden * (1.0 + scale) + shift
    if name == 'gated_residual':
        residual, gate, value = values
        return residual + gate * value
    if name == 'swiglu':
        hidden, gate = values[0].chunk(2, dim=-1)
        return hidden * torch.nn.functional.silu(gate)
    raise ValueError('unknown pointwise region')


def pointwise_eligible(name, values):
    if name not in ('modulate', 'gated_residual', 'swiglu'):
        raise ValueError('unknown pointwise region')
    if len(values) != (1 if name == 'swiglu' else 3):
        return False
    first = values[0]
    if not (first.device.type == 'cuda' and first.dtype == torch.bfloat16
            and first.is_contiguous() and 0 < first.numel() < 2**63
            and first.ndim in (2, 3)):
        return False
    if name == 'swiglu':
        return first.shape[-1] % 2 == 0
    return all(v.device == first.device and v.dtype == first.dtype and v.is_contiguous()
               and v.numel() == first.numel()
               and tuple(v.shape) in (tuple(first.shape), tuple(first.shape[1:]) if first.shape[0] == 1 else ())
               for v in values)


class ExactPointwise(torch.autograd.Function):
    @staticmethod
    def forward(ctx, name, *values):
        ctx.name = name
        ctx.shapes = tuple(v.shape for v in values)
        # Match the original graph's necessary inputs only. Saving shift or
        # residual unnecessarily would undo part of the long-sequence HBM
        # benefit. Their derivatives are identity and need no tensor values.
        saved = values if name == 'swiglu' else values[:2] if name == 'modulate' else values[1:]
        ctx.save_for_backward(*saved)
        return pointwise_forward(name, values)

    @staticmethod
    @once_differentiable
    def backward(ctx, gradient):
        gradient = gradient.contiguous()
        values = ctx.saved_tensors
        if ctx.name == 'modulate':
            values = (*values, gradient.reshape(ctx.shapes[2]))
        elif ctx.name == 'gated_residual':
            values = (gradient.reshape(ctx.shapes[0]), *values)
        return (None, *pointwise_backward(ctx.name, gradient, values))


def pointwise_fused(name, *values):
    if not pointwise_eligible(name, values):
        return pointwise_eager(name, *values)
    return ExactPointwise.apply(name, *values)


class NativeRMSForward(torch.autograd.Function):
    @staticmethod
    def forward(ctx,value,weight,epsilon):
        from liger_kernel.ops.rms_norm import rms_norm_forward
        # Keep the exact native output. Only its backward is fused.
        output=F.rms_norm(value,(value.shape[-1],),weight,epsilon)
        _,value,rstd,block,warps,casting=rms_norm_forward(value,weight,epsilon,0.,'gemma',None)
        ctx.save_for_backward(value,weight,rstd)
        ctx.settings=(block,warps,casting)
        return output
    @staticmethod
    def backward(ctx,gradient):
        from liger_kernel.ops.rms_norm import rms_norm_backward
        value,weight,rstd=ctx.saved_tensors;block,warps,casting=ctx.settings
        dx,dw=rms_norm_backward(gradient.contiguous(),value,weight,rstd,0.,casting,block,warps,False,None)
        return dx,dw,None


def native_rms_fused_backward(self,value):
    if (not torch.is_grad_enabled() or value.device.type!='cuda' or self.weight is None
            or value.dtype!=self.weight.dtype or len(self.normalized_shape)!=1 or not value.is_contiguous()):
        return nn.RMSNorm.forward(self,value)
    eps=self.eps if self.eps is not None else torch.finfo(value.dtype).eps
    return NativeRMSForward.apply(value,self.weight,eps)


def _linear_patch(self, hidden_states):
    weight = self.proj.weight
    value = F.linear(hidden_states.reshape(-1, weight[0].numel()).to(weight.dtype), weight.flatten(1))
    return value if self.proj.bias is None else value + self.proj.bias


def replay_parameter_dtype(module):
    """FSDP recomputation must not infer FP32 projection dtype from BF16 LoRA."""
    declared = getattr(module, "_dmd_projection_dtype", None)
    return declared if declared is not None else _original_parameter_dtype(module)


def preserve_native_precision(transformer):
    names = ("proj_in", "audio_proj_in", "time_embedder", "proj_out", "audio_proj_out")
    for name in names:
        module = transformer.get_submodule(name)
        if module.__dict__.get("_native_fp32_guard", False):
            continue
        parameter = next(module.parameters())
        if parameter.dtype != torch.float32:
            raise ValueError(f"{name} must retain its native FP32 parameters")

        def guard(forward):

            @wraps(forward)
            def protected(*args, **kwargs):
                value = next((x for x in (*args, *kwargs.values()) if torch.is_tensor(x)), None)
                if value is None:
                    raise TypeError("FP32 projection needs a tensor input")
                with torch.autocast(value.device.type, enabled=False):
                    return forward(*args, **kwargs)

            return protected

        module.forward = guard(module.forward)
        module._native_fp32_guard = True
    return dict(protected_modules=list(names), projection_dtype="float32", block_dtype="bfloat16")


_NATIVE_ROTARY = h3._apply_rotary_emb


def packed_rotary_emb(x, cos, sin):
    if cos.shape[-1] <= x.shape[-1]:
        return _NATIVE_ROTARY(x, cos, sin)
    heads = x.shape[2]
    d = cos.shape[-1] // (6 + heads)
    width, half = (6 * d, 3 * d)
    result = _NATIVE_ROTARY(x, cos[:, :width], sin[:, :width])
    c = cos[:, width:].reshape(-1, heads, d)[None].to(x.dtype)
    s = sin[:, width:].reshape(-1, heads, d)[None].to(x.dtype)
    a, b = (x[..., :d], x[..., half : half + d])
    result[..., :d] = a * c - b * s
    result[..., half : half + d] = b * c + a * s
    return result


def load_runtime():
    global _original_parameter_dtype
    from transformers.models.qwen3_vl.modeling_qwen3_vl import Qwen3VLVisionPatchEmbed

    Qwen3VLVisionPatchEmbed.forward = _linear_patch
    import diffusers.models.transformers.transformer_minimax_h3 as h3

    if not hasattr(h3, "get_parameter_dtype"):
        from diffusers.models.modeling_utils import get_parameter_dtype

        h3.get_parameter_dtype = get_parameter_dtype
    from solarwm.backends.minimax_h3 import model as solar_model

    if solar_model.get_parameter_dtype is not replay_parameter_dtype:
        _original_parameter_dtype = solar_model.get_parameter_dtype
    solar_model.get_parameter_dtype = h3.get_parameter_dtype = replay_parameter_dtype
    h3._apply_rotary_emb = solar_model._apply_rotary_emb = packed_rotary_emb
    install_block_forward()
    if not getattr(h3, "_dmd_attention_dispatch", False):
        from solarwm.backends.minimax_h3 import model as solar_model

        original = h3.dispatch_attention_fn

        def dispatch(q, k, v, **kwargs):
            scope = kwargs.get("attn_mask")
            if isinstance(scope, tuple) and len(scope) in (3, 4) and (scope[0] == "rmd_current_query_prefix"):
                if kwargs.get("is_causal", False) or kwargs.get("parallel_config") is not None:
                    raise ValueError("query-scoped visibility requires noncausal SP1 attention")
                _, kept_keys, predicted = scope[:3]
                base_keys = scope[3] if len(scope) == 4 else torch.arange(k.shape[1], device=k.device)
                other = torch.ones(q.shape[1], dtype=torch.bool, device=q.device)
                other[predicted] = False
                other = other.nonzero().flatten()
                clean_kwargs = dict(kwargs, attn_mask=None)
                result = torch.zeros_like(q)
                if len(other):
                    result = result.index_copy(
                        1,
                        other,
                        dispatch(
                            q.index_select(1, other),
                            k.index_select(1, base_keys),
                            v.index_select(1, base_keys),
                            **clean_kwargs,
                        ),
                    )
                if len(predicted):
                    result = result.index_copy(
                        1,
                        predicted,
                        dispatch(
                            q.index_select(1, predicted),
                            k.index_select(1, kept_keys),
                            v.index_select(1, kept_keys),
                            **clean_kwargs,
                        ),
                    )
                return result
            keep = kwargs.get("attn_mask")
            if isinstance(keep, torch.Tensor) and keep.dtype == torch.long and (keep.ndim == 1):
                if kwargs.get("is_causal", False) or kwargs.get("parallel_config") is not None:
                    raise ValueError("RMD key visibility requires noncausal SP1 attention")
                k, v = (k.index_select(1, keep), v.index_select(1, keep))
                kwargs["attn_mask"] = None
            if kwargs.get("backend") == "native_fa3_backward":
                kwargs["backend"] = "_native_flash"
                supported = (
                    torch.is_grad_enabled()
                    and q.is_cuda
                    and (q.dtype == k.dtype == v.dtype == torch.bfloat16)
                    and (q.shape[-1] == 128)
                    and (kwargs.get("attn_mask") is None)
                    and (not kwargs.get("is_causal", False))
                    and (not kwargs.get("dropout_p", 0.0))
                    and (kwargs.get("parallel_config") is None)
                )
                if supported:
                    return NativeForwardHopperBackward.apply(q, k, v, kwargs.get("scale"))
            return original(q, k, v, **kwargs)

        h3.dispatch_attention_fn = solar_model.dispatch_attention_fn = dispatch
        h3._dmd_attention_dispatch = True


def release_frozen_cpu_grad_buffers(model):
    """Keep FSDP's frozen-gradient shape without reserving a full pinned tensor."""
    from torch.distributed.fsdp import FullyShardedDataParallel as FSDP
    from torch.distributed.fsdp._runtime_utils import _lazy_init

    if not isinstance(model, FSDP) or not model.cpu_offload.offload_params:
        return 0
    _lazy_init(model, model)
    before = torch.cuda.memory.host_memory_stats()["allocated_bytes.current"]
    released = 0
    for handle in model._all_handles:
        flat = handle.flat_param
        if not handle._offload_params or flat.requires_grad:
            continue
        if flat._params is None or any(param.requires_grad for param in flat._params):
            raise RuntimeError("frozen CPU-gradient storage must exclude trainable parameters")
        gradient = flat._cpu_grad
        if gradient is None:
            raise RuntimeError("FSDP lazy initialization did not create its CPU gradient")
        if gradient.untyped_storage().nbytes() > gradient.element_size():
            released += gradient.numel() * gradient.element_size()
            # FSDP checks the sharded shape even when every base parameter is
            # frozen. A scalar zero view satisfies that check; ignored LoRA
            # gradients and every trainable flat shard remain unchanged.
            flat._cpu_grad = torch.zeros((), dtype=gradient.dtype, device="cpu").expand(gradient.shape)
        del gradient
        # Lazy init pins a new local shard but initially leaves flat.data and
        # original parameter views on the old unpinned CPU allocation. Use
        # FSDP's own reshard view switch now, before loading the next role.
        # This does not gather, change values, or touch ignored LoRA tensors.
        handle._use_sharded_flat_param()
        if flat.data_ptr() != flat._local_shard.data_ptr():
            raise RuntimeError("frozen CPU parameter must alias its pinned local shard")
    if released:
        gc.collect()
        torch._C._host_emptyCache()
        emit("frozen_cpu_grad_storage", logical_bytes_released=released,
             pinned_bytes_before=before,
             pinned_bytes_after=torch.cuda.memory.host_memory_stats()["allocated_bytes.current"])
    return released


def prepare_inference_role(model, rank, device, flash):
    """Install the same inference dtypes, adapter targets and native operators."""
    import peft
    from peft.tuners.lora import torchao as optional_torchao
    from diffusers.models.activations import SwiGLU

    optional_torchao.is_torchao_available = lambda: False
    model.requires_grad_(False)
    model.enable_anyflow(0.25)
    model.requires_grad_(False)
    preserve_native_precision(model)
    targets = sorted(
        name for name, module in model.named_modules()
        if isinstance(module, nn.Linear)
        and any(name == suffix or name.endswith("." + suffix) for suffix in LORA_TARGETS)
    )
    expected = 312 if flash else 368
    if len(targets) != expected:
        raise ValueError(f"Expected {expected} adapter targets, got {len(targets)}")
    config = peft.LoraConfig(
        r=rank, lora_alpha=rank, lora_dropout=0.0, target_modules=targets,
        bias="none", init_lora_weights=True,
    )
    wrapped = peft.get_peft_model(model, config, autocast_adapter_dtype=False)
    config.target_modules = set(targets)
    for parameter in wrapped.parameters():
        if parameter.requires_grad:
            parameter.data = parameter.data.to(torch.bfloat16)
    params = peft.get_peft_model_state_dict(wrapped, state_dict=wrapped.state_dict(keep_vars=True))
    if len(params) != 2 * len(targets):
        raise ValueError("Incomplete adapter tensor inventory")
    wrapped.requires_grad_(False)
    for name in (
        "proj_in", "audio_proj_in", "time_embedder", "time_embedder.linear_1",
        "time_embedder.linear_2", "proj_out", "audio_proj_out",
    ):
        model.get_submodule(name)._dmd_projection_dtype = torch.float32
    for parameter in params.values():
        parameter.data = parameter.data.to(device)
    for unit in wrapped.modules():
        if type(unit) is nn.RMSNorm:
            unit.forward = MethodType(native_rms_fused_backward, unit)
        if type(unit) in (h3.MiniMaxH3TransformerBlock, SwiGLU):
            unit._h3_pointwise_kernel = pointwise_fused
    wrapped.eval()
    wrapped._curriculum_anyflow = True
    release_frozen_cpu_grad_buffers(wrapped)
    return dict(model=wrapped, params=params, config=config)


def sha256(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(8 << 20), b""):
            value.update(block)
    return value.hexdigest()


def save_cache(value, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.stem + ".", suffix=".tmp", delete=False) as file:
        temporary = Path(file.name)
    try:
        torch.save(value, temporary)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


class SizedReferenceSetup(MiniMaxH3Ref2VASetupStep):
    """Resize image references explicitly for the selected encoder pipeline."""

    def __init__(self, short_edge, video_short_edge=None):
        super().__init__()
        if short_edge < 32 or short_edge % 32:
            raise ValueError("reference short edge must be a positive multiple of 32")
        self.short_edge = short_edge
        if video_short_edge is not None and (video_short_edge < 32 or video_short_edge % 32):
            raise ValueError("reference video short edge must be a positive multiple of 32")
        self.video_short_edge = video_short_edge

    @torch.no_grad()
    def __call__(self, components, state):
        components, state = super().__call__(components, state)
        block = self.get_block_state(state)
        for entry, reference in zip(block.references, state.get("prepared_references")):
            if reference.kind == "video" and self.video_short_edge is not None:
                frames = resample_reference_frames(reference_media_to_uint8(entry.video), float(entry.fps))[
                    : block.num_frames
                ]
                scale = self.video_short_edge / min(frames.shape[1:3])
                height, width = (max(32, round(size * scale / 32) * 32) for size in frames.shape[1:3])
                reference.frames = np.stack(
                    [
                        np.asarray(Image.fromarray(frame).resize((width, height), Image.Resampling.LANCZOS))
                        for frame in frames
                    ]
                )
            if reference.kind != "image":
                continue
            image = entry.image
            if not isinstance(image, Image.Image):
                image = Image.fromarray(reference_media_to_uint8(image))
            image = ImageOps.exif_transpose(image).convert("RGB")
            scale = self.short_edge / min(image.size)
            width, height = (max(32, round(size * scale / 32) * 32) for size in image.size)
            reference.image = prepare_reference_image(image, height, width)
        return (components, state)


class AlignedReferenceSetup(MiniMaxH3Ref2VASetupStep):

    def __init__(self, indices):
        super().__init__()
        self.aligned_indices = tuple(indices)

    @torch.no_grad()
    def __call__(self, components, state):
        components, state = super().__call__(components, state)
        block = self.get_block_state(state)
        prepared_references = state.get("prepared_references")
        for index in self.aligned_indices:
            entry, prepared = (block.references[index], prepared_references[index])
            if prepared.kind != "video":
                raise ValueError("frame-aligned controls must be videos")
            frames = resample_reference_frames(reference_media_to_uint8(entry.video), float(entry.fps))
            frames = frames[: block.num_frames]
            if not len(frames):
                raise ValueError("empty frame control")
            if frames.shape[1:3] != (block.height, block.width):
                tensor = torch.from_numpy(frames.copy()).permute(0, 3, 1, 2).float()
                tensor = F.interpolate(
                    tensor, size=(block.height, block.width), mode="bilinear", align_corners=False, antialias=True
                )
                frames = tensor.round().clamp(0, 255).byte().permute(0, 2, 3, 1).numpy()
            if len(frames) < block.num_frames:
                frames = np.concatenate((frames, np.repeat(frames[-1:], block.num_frames - len(frames), axis=0)))
            prepared.frames = np.ascontiguousarray(frames)
            prepared.frame_aligned_to_target = True
        return (components, state)


class AlignedReferenceLayout(MiniMaxH3Ref2VAPrepareLayoutStep):

    @torch.no_grad()
    def __call__(self, components, state):
        components, state = super().__call__(components, state)
        block = self.get_block_state(state)
        layout = state.get("layout")
        target = layout.video_indices[layout.num_condition_video_rows :]
        positions = layout.position_ids[target]
        cursor = 0
        offsets = []
        for reference in block.prepared_references:
            if reference.kind == "audio":
                continue
            count = reference.num_video_rows
            indices = layout.video_indices[cursor : cursor + count]
            cursor += count
            if not getattr(reference, "frame_aligned_to_target", False):
                continue
            if (reference.num_latent_frames, reference.latent_height, reference.latent_width) != (
                block.num_latent_frames,
                block.latent_height,
                block.latent_width,
            ):
                raise RuntimeError("frame control and target latent geometry differ")
            other = layout.position_ids[indices]
            if other.shape != positions.shape or not torch.equal(other[:, 1:], positions[:, 1:]):
                raise RuntimeError("frame control and target spatial grids differ")
            offset = positions[:, 0] - other[:, 0]
            if not torch.allclose(offset, offset[:1].expand_as(offset), atol=1e-09, rtol=0) or float(offset[0]) <= 0:
                raise RuntimeError("frame control requires a constant positive target time offset")
            offsets.append(float(offset[0]))
        if cursor != layout.num_condition_video_rows:
            raise RuntimeError("reference row accounting mismatch")
        layout.frame_reference_rope_offsets = offsets
        return (components, state)


@contextmanager
def conditioning_layer(model):
    """Scope the optimization to this encoder call; restore the complete model."""
    decoder = model.language_model
    layers = decoder.layers
    depth = MINIMAX_H3_TEXT_ENCODER_LAYER
    if len(layers) < depth:
        raise ValueError("Qwen checkpoint does not contain H3's conditioning layer")
    original = model.forward
    local_forward = model.__dict__.get("forward")
    captured = []

    def capture(module, inputs, output):
        captured.append(output[0] if isinstance(output, tuple) else output)

    def forward(*args, **kwargs):
        captured.clear()
        kwargs.update(output_hidden_states=False, logits_to_keep=1)
        original(*args, **kwargs)
        if len(captured) != 1:
            raise RuntimeError("Qwen conditioning layer must execute exactly once")
        return SimpleNamespace(hidden_states=(None,) * depth + (captured[0],))

    handle = layers[depth - 1].register_forward_hook(capture)
    decoder.layers = type(layers)(list(layers[:depth]))
    model.forward = forward
    try:
        yield
    finally:
        decoder.layers = layers
        if local_forward is None:
            del model.forward
        else:
            model.forward = local_forward
        handle.remove()


@contextmanager
def conditioning_device(pipe, offload_blocks=None, *, reserve_gib=8):
    """Stage text layers without changing their weights, order or arithmetic."""
    import torch

    decoder = pipe.text_encoder.model.language_model
    layers = decoder.layers
    if reserve_gib < 8:
        raise ValueError("conditioning must reserve at least8GiB for transient work")
    if offload_blocks is None:
        torch.cuda.empty_cache()
        needed = sum((p.numel() * p.element_size() for p in pipe.text_encoder.parameters()))
        resident_bytes = sum((p.numel() * p.element_size() for p in pipe.text_encoder.parameters() if p.is_cuda))
        budget = max(0, torch.cuda.mem_get_info()[0] + resident_bytes - reserve_gib * 2**30)
        sizes = [sum((p.numel() * p.element_size() for p in block.parameters())) for block in layers]
        offload_blocks = 0
        while offload_blocks < len(layers) and needed > budget:
            needed -= sizes[offload_blocks]
            offload_blocks += 1
    if not 0 <= offload_blocks <= len(layers):
        raise ValueError("invalid conditioning offload count")
    handles = []
    for block in layers[:offload_blocks]:
        block.to("cpu")
    decoder.layers = type(layers)(list(layers[offload_blocks:]))
    try:
        pipe.to("cuda")
    finally:
        decoder.layers = layers
    if offload_blocks:
        print(
            f"Conditioning: staging {offload_blocks}/{len(layers)} text layers on CPU; precision unchanged.",
            flush=True,
        )

    def load(module, args):
        module.to("cuda")

    def unload(module, args, output):
        module.to("cpu")

    try:
        for block in layers[:offload_blocks]:
            handles.append(block.register_forward_pre_hook(load))
            handles.append(block.register_forward_hook(unload, always_call=True))
        yield offload_blocks
    finally:
        for handle in handles:
            handle.remove()


def selected_blocks(reference, names, aligned_indices=()):
    blocks = MiniMaxH3Ref2VABlocks() if reference else MiniMaxH3Blocks()
    if aligned_indices:
        if not reference:
            raise ValueError("frame-aligned controls require the reference pipeline")
        blocks.sub_blocks["setup"] = AlignedReferenceSetup(aligned_indices)
        blocks.sub_blocks["prepare_layout"] = AlignedReferenceLayout()
    for name in list(blocks.sub_blocks):
        if name not in names:
            del blocks.sub_blocks[name]
    return blocks


def references(paths):
    result = []
    for path in paths:
        path = Path(path).resolve(strict=True)
        result.append(MiniMaxH3Reference(**{"image" if path.suffix.lower() in IMAGE_SUFFIXES else "video": str(path)}))
    return result


def release_memory():
    gc.collect()
    # Return unused checkpoint/encoder CPU allocations to the container budget.
    trim = getattr(ctypes.CDLL(None), "malloc_trim", None)
    if trim is not None:
        trim(0)
    torch.cuda.empty_cache()


def model_config(weights):
    return json.loads((Path(weights) / "inference_config.json").read_text())


def input_media(paths, native_keyframes=False):
    if not paths:
        return {}
    if native_keyframes:
        if len(paths) not in (1, 2) or any((Path(p).suffix.lower() not in IMAGE_SUFFIXES for p in paths)):
            raise ValueError("native keyframes require one or two images")
        result = {}
        for key, path in zip(("image", "last_image"), paths):
            with Image.open(path) as image:
                result[key] = ImageOps.exif_transpose(image).convert("RGB")
        return result
    return {"references": references(paths)}


def encode_conditioning(
    weights,
    prompt,
    paths,
    height,
    width,
    frames,
    cache,
    *,
    native_keyframes=None,
    text_only=False,
    aligned_indices=(),
    resident=None,
    resident_device="cpu",
    reference_image_short_edge=None,
    reference_video_short_edge=None,
):
    """Conditioning cache includes text, input bytes, geometry and encoder config."""
    if resident_device not in {"cpu", "cuda"} or (resident_device == "cuda" and resident is None):
        raise ValueError("CUDA conditioning residency requires an explicit resident holder")
    native = (
        model_config(weights).get("conditioning_abi") == "native_fl2va"
        if native_keyframes is None
        else native_keyframes
    )
    if reference_image_short_edge is not None and (
        native or not paths or aligned_indices or (reference_image_short_edge < 32) or reference_image_short_edge % 32
    ):
        raise ValueError("reference image sizing requires unaligned Ref2VA inputs and a positive multiple of 32")
    if reference_video_short_edge is not None and (
        native or not paths or aligned_indices or (reference_video_short_edge < 32) or reference_video_short_edge % 32
    ):
        raise ValueError("reference video sizing requires unaligned Ref2VA inputs and a positive multiple of 32")
    encoder = (Path(weights) / "text_encoder").resolve()
    identity = {
        "prompt": prompt,
        "inputs": [sha256(p) for p in paths],
        "height": height,
        "width": width,
        "frames": frames,
        "mode": "reference" if paths else "t2v",
        "native_keyframes": native,
        "text_only": text_only,
        "aligned_indices": list(aligned_indices),
        "encoder_folder": str(encoder),
        "encoder_files": [
            [p.name, p.stat().st_size, p.stat().st_mtime_ns] for p in sorted(encoder.glob("*.safetensors"))
        ],
        "encoder_config": sha256(Path(weights) / "text_encoder/config.json"),
        "processor_config": sha256(Path(weights) / "processor/preprocessor_config.json"),
    }
    if reference_image_short_edge is not None:
        identity["reference_image_short_edge"] = reference_image_short_edge
    if reference_video_short_edge is not None:
        identity["reference_video_short_edge"] = reference_video_short_edge
    legacy_identity = dict(identity)
    if not paths:
        for field in ("height", "width", "frames"):
            identity.pop(field)
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    path = Path(cache) / f"{key}.pt"
    if not paths and (not path.exists()):
        legacy_key = hashlib.sha256(json.dumps(legacy_identity, sort_keys=True).encode()).hexdigest()
        legacy_path = Path(cache) / f"{legacy_key}.pt"
        if legacy_path.exists():
            saved = torch.load(legacy_path, weights_only=True, map_location="cpu")
            if saved["identity"] != legacy_identity:
                raise ValueError("legacy conditioning cache identity mismatch")
            save_cache({"identity": identity, "tensors": saved["tensors"]}, path)
    if path.exists():
        saved = torch.load(path, weights_only=True, map_location="cpu")
        if saved["identity"] != identity:
            raise ValueError("conditioning cache identity mismatch")
        return (saved["tensors"], {"cache_hit": True, "seconds": 0.0, "key": key})
    contract = (
        str(Path(weights).resolve()),
        bool(paths),
        native,
        tuple(aligned_indices),
        resident_device,
        reference_image_short_edge,
        reference_video_short_edge,
    )
    if resident and resident["contract"] != contract:
        raise ValueError("resident conditioner cannot change its model or task layout")
    if resident:
        pipe, manager = (resident["pipe"], resident["manager"])
    else:
        manager = ComponentsManager()
        block = (
            selected_blocks(not native, {"setup", "text_encoder"}, aligned_indices)
            if paths
            else MiniMaxH3TextEncoderStep()
        )
        if reference_image_short_edge is not None or reference_video_short_edge is not None:
            block.sub_blocks["setup"] = SizedReferenceSetup(
                reference_image_short_edge or 2048, reference_video_short_edge
            )
        pipe = block.init_pipeline(str(weights), components_manager=manager)
        pipe.load_components(dtype=torch.bfloat16, pretrained_model_name_or_path=str(weights), local_files_only=True)
        from diffusers.modular_pipelines.minimax_h3.encoders import MINIMAX_H3_TEXT_ENCODER_LAYER

        decoder = pipe.text_encoder.model.language_model
        decoder.layers = type(decoder.layers)(list(decoder.layers[:MINIMAX_H3_TEXT_ENCODER_LAYER]))
    kwargs = (
        {**input_media(paths, native), "height": height, "width": width, "num_frames": frames}
        if paths
        else {"keyframes": []}
    )
    with conditioning_device(pipe) as staged:
        torch.cuda.synchronize()
        started = time.perf_counter()
        with conditioning_layer(pipe.text_encoder.model):
            state = pipe(prompt=prompt, output=["prompt_embeds", "text_token_tags"], **kwargs)
    torch.cuda.synchronize()
    seconds = time.perf_counter() - started
    tensors = {k: v.cpu() for k, v in state.items()}
    if text_only:
        keep = tensors["text_token_tags"] == MINIMAX_H3_TEXT_TAG
        tensors["prompt_embeds"] = tensors["prompt_embeds"][:, keep].contiguous()
        tensors["text_token_tags"] = tensors["text_token_tags"][keep].contiguous()
    save_cache({"identity": identity, "tensors": tensors}, path)
    if resident is not None:
        pipe.to(resident_device)
        resident.update(pipe=pipe, manager=manager, contract=contract)
    del state, pipe, manager
    decoder = block = None
    release_memory()
    return (tensors, {"cache_hit": False, "seconds": seconds, "key": key, "staged_text_layers": staged})


class Decoders:
    """The released VAEs, fp32, loaded lazily once per rank (decode is rank-local)."""

    @staticmethod
    def native_attention(*codecs):
        # Keep codec FP16/FP32 execution independent of the BF16-only DiT FA3
        # build. Set processors directly: ModelMixin's setter changes globals.
        for codec in codecs:
            if codec is None:
                continue
            for module in codec.modules():
                processor = getattr(module, "processor", None)
                if processor is not None and hasattr(processor, "_attention_backend"):
                    processor._attention_backend = "native"

    def __init__(self, device, *, audio=True):
        from diffusers import AutoencoderKLMiniMaxH3, AutoencoderKLMiniMaxH3Audio

        self.device = device
        self.vae = (
            AutoencoderKLMiniMaxH3.from_pretrained(WEIGHTS, subfolder="vae", torch_dtype=torch.float32)
            .to(device)
            .eval()
        )
        self.audio_vae = (
            AutoencoderKLMiniMaxH3Audio.from_pretrained(WEIGHTS, subfolder="audio_vae", torch_dtype=torch.float32)
            .to(device)
            .eval()
        ) if audio else None
        self.native_attention(self.vae, self.audio_vae)

    @torch.no_grad()
    def raw_video(self, rows, entry):
        from diffusers.modular_pipelines.minimax_h3.packing import unpatchify_video_tokens

        frames, height, width = entry["latent_shape"]
        latent = unpatchify_video_tokens(rows, frames, height, width, 24, (1, 2, 2))
        mean = torch.tensor(self.vae.config.latents_mean, device=self.device).view(1, 24, 1, 1, 1)
        std = torch.tensor(self.vae.config.latents_std, device=self.device).view(1, 24, 1, 1, 1)
        latent = latent * std + mean
        with torch.autocast(device_type="cuda", dtype=torch.float16):
            video = self.vae.decode(latent, return_dict=False)[0]
        start = entry["prefix_output_frames"]
        return video[:, :, start : start + entry["output_frames"]]

    def video_pixels(self, video):
        from diffusers.modular_pipelines.minimax_h3.packing import MINIMAX_H3_PIXEL_MEAN, MINIMAX_H3_PIXEL_STD

        mean = torch.tensor(MINIMAX_H3_PIXEL_MEAN, device=self.device).view(1, 3, 1, 1, 1)
        std = torch.tensor(MINIMAX_H3_PIXEL_STD, device=self.device).view(1, 3, 1, 1, 1)
        return (video.float() * std + mean).clamp(0, 1)

    @torch.no_grad()
    def video(self, rows, entry):
        return self.video_pixels(self.raw_video(rows, entry))

    @torch.no_grad()
    def audio(self, rows, entry):
        from diffusers.modular_pipelines.minimax_h3.packing import unpack_audio_tokens

        latent = unpack_audio_tokens(rows, entry["num_audio"])
        mean = torch.tensor(self.audio_vae.config.latents_mean, device=self.device).view(1, 32, 1)
        std = torch.tensor(self.audio_vae.config.latents_std, device=self.device).view(1, 32, 1)
        audio = self.audio_vae.decode(latent * std + mean, return_dict=False)[0]
        audio = audio.float().permute(1, 0, 2)[0]
        start = round(entry["audio_prefix_output_frames"] * 32000 / 24)
        samples = round(entry["output_frames"] * 32000 / 24)
        return audio[..., start : start + samples]


def emit(event, **values):
    print(json.dumps(dict(event=event, rank=int(os.environ.get("RANK", 0)), at=time.time(), **values)), flush=True)


def predict_curriculum(model, video, audio, kwargs, predicted_video_rows, r_video=None):
    """Native diagonal inference; paired (t,r) row clocks only for AnyFlow."""
    kwargs = dict(kwargs)
    if getattr(model, '_curriculum_anyflow', False):
        if r_video is None:
            kwargs['r_timestep'] = kwargs['timestep']
        else:
            times = kwargs['timestep'][kwargs['timestep_indices']]
            targets = times.clone()
            targets[predicted_video_rows] = float(r_video)
            pairs, assignments = torch.unique(torch.stack((times, targets), -1), dim=0, return_inverse=True)
            kwargs.update(timestep=pairs[:, 0], r_timestep=pairs[:, 1], timestep_indices=assignments)
    elif r_video is not None:
        raise ValueError('AnyFlow target time supplied to an ordinary score model')
    kwargs['return_dict'] = False
    with torch.autocast(video.device.type, dtype=torch.bfloat16):
        return model(hidden_states=video, audio_hidden_states=audio, **kwargs)


def set_padless(model,tags=None):
    valid=tags is not None and not bool((tags<0).any())
    for unit in model.modules():
        if isinstance(unit,h3.MiniMaxH3Transformer3DModel):unit.assume_padless_inference=valid

