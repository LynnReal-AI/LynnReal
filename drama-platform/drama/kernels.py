from functools import lru_cache

import torch
import triton
import triton.language as tl


@triton.jit
def _euler(X, V, Y, DT, COUNT: tl.constexpr, TILE: tl.constexpr):
    i = tl.program_id(0) * TILE + tl.arange(0, TILE)
    x = tl.load(X + i, i < COUNT, other=0)
    v = tl.load(V + i, i < COUNT, other=0)
    dt = tl.load(DT)
    # Separate rounded multiply and add to match the eager Euler update.
    result = x + dt * v
    tl.store(Y + i, result, i < COUNT)


def fused_euler(value, velocity, delta):
    output = torch.empty_like(value)
    _euler[(triton.cdiv(value.numel(), 1024),)](
        value, velocity, output, delta, value.numel(), 1024, enable_fp_fusion=False,
    )
    return output


def can_fuse(value, velocity, delta):
    return (value.dtype == velocity.dtype == delta.dtype == torch.float32
            and value.is_cuda and value.is_contiguous() and velocity.is_contiguous()
            and value.shape == velocity.shape and delta.is_cuda and delta.numel() == 1
            and value.numel() > 0)


@lru_cache(maxsize=4)
def select_euler(device):
    x = torch.randn(32771, device=device, generator=torch.Generator(device=device).manual_seed(87))
    v = torch.randn_like(x)
    dt = torch.tensor(0.013713, device=device)
    try:
        torch.testing.assert_close(fused_euler(x, v, dt), x + dt * v, rtol=0, atol=0)
    except (RuntimeError, AssertionError, triton.CompilationError):
        return False
    return True


def euler(value, velocity, delta, *, fused):
    if fused and can_fuse(value, velocity, delta):
        return fused_euler(value, velocity, delta)
    return value + delta * velocity


@triton.jit
def _rotary(X, COS, SIN, Y, ROWS: tl.constexpr, HEADS: tl.constexpr, DIM: tl.constexpr,
            ROT: tl.constexpr, TILE: tl.constexpr):
    i = tl.program_id(0).to(tl.int64) * TILE + tl.arange(0, TILE)
    row, col = i // DIM, i % DIM
    valid = row < ROWS
    rotated = valid & (col < ROT)
    half = ROT // 2
    partner = tl.where(col < half, col + half, col - half)
    x = tl.load(X + i, valid, other=0).to(tl.float32)
    other = tl.load(X + row * DIM + partner, rotated, other=0).to(tl.float32)
    other = tl.where(col < half, -other, other)
    angle = row // HEADS * ROT + col
    c = tl.load(COS + angle, rotated, other=0).to(tl.bfloat16).to(tl.float32)
    s = tl.load(SIN + angle, rotated, other=0).to(tl.bfloat16).to(tl.float32)
    left = (x * c).to(tl.bfloat16).to(tl.float32)
    right = (other * s).to(tl.bfloat16).to(tl.float32)
    tl.store(Y + i, tl.where(rotated, left + right, x), valid)


def rotary(value, cos, sin):
    _, tokens, heads, width = value.shape
    result = torch.empty_like(value)
    _rotary[(triton.cdiv(value.numel(), 1024),)](
        value, cos, sin, result, tokens * heads, heads, width, cos.shape[-1], 1024, enable_fp_fusion=False,
    )
    return result


def install_rotary(tdm, device):
    from solarwm.backends.minimax_h3 import model as solar_model

    reference = tdm.h3._apply_rotary_emb
    generator = torch.Generator(device=device).manual_seed(356)
    sample = torch.randn((1, 1297, 8, 128), dtype=torch.bfloat16, device=device, generator=generator)
    angles = torch.randn((1297, 96), device=device, generator=generator)
    cos, sin = angles.cos(), angles.sin()
    try:
        if not torch.equal(reference(sample, cos, sin), rotary(sample, cos, sin)):
            return False
    except (RuntimeError, triton.CompilationError):
        return False

    def apply(value, cos, sin):
        if (value.ndim == 4 and value.shape[0] == 1 and value.dtype == torch.bfloat16
                and cos.shape == sin.shape == (value.shape[1], 96) and value.shape[-1] == 128
                and value.is_cuda and value.is_contiguous() and cos.is_contiguous() and sin.is_contiguous()):
            return rotary(value, cos, sin)
        return reference(value, cos, sin)

    tdm.h3._apply_rotary_emb = solar_model._apply_rotary_emb = apply
    return True


@triton.jit
def _qk_norm_rotary(X, W, COS, SIN, OUT, rows: tl.constexpr, heads: tl.constexpr,
                    eps: tl.constexpr, tile_rows: tl.constexpr):
    row = tl.program_id(0) * tile_rows + tl.arange(0, tile_rows)
    channels = tl.arange(0, 128)
    valid = row < rows
    source = tl.load(X + row[:, None] * 128 + channels[None, :], valid[:, None], other=0).to(tl.float32)
    # Match the CUDA reduction for a contiguous 128-channel head. The native
    # kernel accumulates strided values in each lane, then reduces low offsets first.
    lane = tl.arange(0, 32)
    partial = tl.full((tile_rows, 32), 0., tl.float32)
    for bank in tl.static_range(4):
        index = lane + 32 * bank
        value = tl.load(X + row[:, None] * 128 + index[None, :], valid[:, None], other=0).to(tl.float32)
        partial = partial + value * value
    for step in tl.static_range(5):
        partner_lane = tl.broadcast_to(((lane + (1 << step)) % 32)[None, :], (tile_rows, 32))
        partial = partial + tl.gather(partial, partner_lane, 1)
    square_sum = tl.sum(tl.where(lane[None, :] == 0, partial, 0.), 1)
    inverse_rms = tl.rsqrt(square_sum * (1. / 128.) + eps)
    weight = tl.load(W + channels).to(tl.float32)
    norm = ((source * inverse_rms[:, None]) * weight[None, :]).to(tl.bfloat16).to(tl.float32)
    partner = tl.where(channels < 48, channels + 48, channels - 48)
    permuted = tl.gather(norm, tl.broadcast_to(partner[None, :], (tile_rows, 128)), 1)
    signed = tl.where(channels[None, :] < 48, -permuted, permuted)
    rotated = valid[:, None] & (channels[None, :] < 96)
    offset = (row[:, None] // heads) * 96 + channels[None, :]
    cos = tl.load(COS + offset, rotated, other=0).to(tl.bfloat16).to(tl.float32)
    sin = tl.load(SIN + offset, rotated, other=0).to(tl.bfloat16).to(tl.float32)
    left = (norm * cos).to(tl.bfloat16).to(tl.float32)
    right = (signed * sin).to(tl.bfloat16).to(tl.float32)
    positions = row[:, None] * 128 + channels[None, :]
    tl.store(OUT + positions, tl.where(channels[None, :] < 96, left + right, norm), valid[:, None])


def qk_norm_rotary(value, weight, eps, cos, sin):
    _, tokens, heads, _ = value.shape
    output = torch.empty_like(value)
    rows = tokens * heads
    _qk_norm_rotary[(triton.cdiv(rows, 4),)](
        value, weight, cos, sin, output, rows, heads, eps, 4, num_warps=4, enable_fp_fusion=False,
    )
    return output


def install_qk_norm_rotary(core, tdm, device):
    from solarwm.backends.minimax_h3.model import SolarMiniMaxH3AttnProcessor

    calls = [0]
    norm = core.transformer_blocks[0].attn.norm_q
    if norm.weight.dtype != torch.bfloat16:
        return calls
    rng = torch.Generator(device=device).manual_seed(183)
    value = torch.randn((1, 1373, 8, 128), device=device, dtype=torch.bfloat16, generator=rng)
    value[..., ::11] *= 16
    angles = torch.randn((value.shape[1], 96), device=device, generator=rng)
    cos, sin = angles.cos(), angles.sin()
    weight = norm.weight.detach().to(device)
    with torch.autocast("cuda", dtype=torch.bfloat16):
        baseline = tdm.h3._apply_rotary_emb(torch.nn.functional.rms_norm(value, (128,), weight, norm.eps), cos, sin)
        try:
            if not torch.equal(qk_norm_rotary(value, weight, norm.eps, cos, sin), baseline):
                return calls
        except torch.cuda.OutOfMemoryError:
            raise
        except (triton.CompilationError, RuntimeError, NotImplementedError):
            return calls

    class FusedProcessor(SolarMiniMaxH3AttnProcessor):
        def __call__(self, attn, hidden, rotary_emb=None, attention_mask=None):
            if (attention_mask is not None or rotary_emb is None or attn.fused_projections
                    or hidden.ndim != 3 or hidden.shape[0] != 1 or hidden.shape[1] < 256 or attn.head_dim != 128
                    or not hidden.is_cuda or attn.training or torch.is_grad_enabled()):
                return super().__call__(attn, hidden, rotary_emb, attention_mask)
            cos, sin = rotary_emb
            if (cos.shape != sin.shape or cos.shape != (hidden.shape[1], 96)
                    or cos.device != hidden.device or sin.device != hidden.device
                    or not cos.is_contiguous() or not sin.is_contiguous()):
                return super().__call__(attn, hidden, rotary_emb, attention_mask)

            def normalize(operand, norm):
                if (type(norm) is torch.nn.RMSNorm and norm.weight is not None
                        and operand.device == norm.weight.device
                        and operand.dtype == norm.weight.dtype == torch.bfloat16
                        and operand.is_contiguous() and norm.weight.is_contiguous()
                        and not norm._forward_hooks and not norm._forward_pre_hooks):
                    calls[0] += 1
                    return qk_norm_rotary(operand, norm.weight, norm.eps, cos, sin)
                return tdm.h3._apply_rotary_emb(norm(operand), cos, sin)

            query = normalize(attn.to_q(hidden).unflatten(-1, (attn.heads, -1)), attn.norm_q)
            key = normalize(attn.to_k(hidden).unflatten(-1, (attn.heads, -1)), attn.norm_k)
            value = attn.to_v(hidden).unflatten(-1, (attn.heads, -1))
            result = tdm.h3.dispatch_attention_fn(
                query, key, value, attn_mask=None, dropout_p=0., is_causal=False,
                backend=self._attention_backend, parallel_config=self._parallel_config,
            )
            dtype = query.dtype
            del query, key, value
            result = attn.to_out[0](result.flatten(2, 3).to(dtype=dtype))
            return attn.to_out[1](result)

    for block in core.transformer_blocks:
        attention = block.attn
        original = attention.processor
        if type(original) is SolarMiniMaxH3AttnProcessor:
            processor = FusedProcessor()
            processor._attention_backend = original._attention_backend
            processor._parallel_config = original._parallel_config
            attention.set_processor(processor)
    return calls


@triton.jit
def _head_maximum(X, P, T: tl.constexpr, H: tl.constexpr,
                  D: tl.constexpr, NTILES: tl.constexpr, ROWS: tl.constexpr):
    tile = tl.program_id(0)
    bh = tl.program_id(1)
    rows = (tile * ROWS + tl.arange(0, ROWS)).to(tl.int64)
    channels = tl.arange(0, D)
    offset = ((bh // H * T + rows[:, None]) * H + bh % H) * D + channels[None, :]
    values = tl.load(X + offset, rows[:, None] < T, other=0).to(tl.float32)
    maximum = tl.max(tl.max(tl.abs(values), 1), 0)
    tl.store(P + bh * NTILES + tile, maximum)


@triton.jit
def _head_fp8(X, S, Y, COUNT: tl.constexpr, T: tl.constexpr,
              H: tl.constexpr, D: tl.constexpr, TILE: tl.constexpr):
    positions = tl.program_id(0).to(tl.int64) * TILE + tl.arange(0, TILE)
    active = positions < COUNT
    values = tl.load(X + positions, active, other=0).to(tl.float32)
    bh = positions // (T * H * D) * H + positions // D % H
    scales = tl.load(S + bh, active, other=1.)
    scaled = tl.div_rn(values, scales)
    magnitude = tl.minimum(448., tl.abs(scaled))
    bits = magnitude.to(tl.uint32, bitcast=True)
    # E4M3FN has three mantissa bits and exponent bias 7. Round ties to even.
    normal = ((bits + 0x7ffff + ((bits >> 20) & 1)) >> 20) - 960
    subnormal = (8388608. + magnitude * 512.).to(tl.uint32, bitcast=True) & 15
    sign = (scaled.to(tl.uint32, bitcast=True) >> 24) & 128
    code = tl.where(scaled != scaled, 127, tl.where(magnitude < .015625, subnormal, normal))
    tl.store(Y + positions, (sign | code).to(tl.uint8), active)


def fp8_attention_operand(value):
    batch, tokens, heads, width = value.shape
    tiles = triton.cdiv(tokens, 32)
    partial = torch.empty((batch, heads, tiles), dtype=torch.float32, device=value.device)
    _head_maximum[(tiles, batch * heads)](value, partial, tokens, heads, width, tiles, 32)
    scale = partial.amax(dim=-1).clamp_min_(1e-8).div_(448)
    output = torch.empty_like(value, dtype=torch.float8_e4m3fn)
    _head_fp8[(triton.cdiv(value.numel(), 1024),)](
        value, scale, output.view(torch.uint8), value.numel(), tokens, heads, width, 1024,
    )
    return output, scale


@triton.jit
def _indexed_ada(X, A, B, INDEX, Y, COUNT: tl.constexpr, WIDTH: tl.constexpr,
                 A_STRIDE: tl.constexpr, B_STRIDE: tl.constexpr, GATE: tl.constexpr,
                 TILE: tl.constexpr):
    i = tl.program_id(0).to(tl.int64) * TILE + tl.arange(0, TILE)
    mask = i < COUNT
    row = tl.load(INDEX + i // WIDTH, mask, other=0).to(tl.int32)
    col = i % WIDTH
    x = tl.load(X + i, mask, other=0).to(tl.float32)
    a = tl.load(A + row * A_STRIDE + col, mask, other=0).to(tl.float32)
    if GATE:
        b = tl.load(B + i, mask, other=0).to(tl.float32)
        value = x + (a * b).to(tl.bfloat16).to(tl.float32)
    else:
        b = tl.load(B + row * B_STRIDE + col, mask, other=0).to(tl.float32)
        scale = (1.0 + a).to(tl.bfloat16).to(tl.float32)
        value = (x * scale).to(tl.bfloat16).to(tl.float32) + b
    tl.store(Y + i, value, mask)


def indexed_ada(value, table, other, indices, *, gate=False):
    width = value.shape[-1]
    if (value.dtype != table.dtype or value.dtype != other.dtype or value.dtype != torch.bfloat16
            or not value.is_cuda or not value.is_contiguous() or not indices.is_contiguous()
            or table.stride(-1) != 1 or other.stride(-1) != 1
            or (gate and not other.is_contiguous())):
        selected = table.index_select(0, indices)
        return value + selected * other if gate else value * (1.0 + selected) + other.index_select(0, indices)
    result = torch.empty_like(value)
    _indexed_ada[(triton.cdiv(value.numel(), 1024),)](
        value, table, other, indices, result, value.numel(), width,
        table.stride(0), other.stride(0), gate, 1024, enable_fp_fusion=False,
    )
    return result


@lru_cache(maxsize=4)
def select_indexed_ada(device):
    generator = torch.Generator(device=device).manual_seed(443)
    value = torch.randn((1, 251, 128), generator=generator, device=device, dtype=torch.bfloat16)
    other = torch.randn(value.shape, generator=generator, device=device, dtype=value.dtype)
    tables = torch.randn((11, 6 * 128), generator=generator, device=device, dtype=value.dtype)
    shift, scale, gate, *_ = tables.chunk(6, dim=-1)
    index = torch.arange(value.shape[1], device=device) % tables.shape[0]
    try:
        torch.testing.assert_close(indexed_ada(value, scale, shift, index),
                                   value * (1.0 + scale[index]) + shift[index], rtol=0, atol=0)
        torch.testing.assert_close(indexed_ada(value, gate, other, index, gate=True),
                                   value + gate[index] * other, rtol=0, atol=0)
    except (RuntimeError, AssertionError, triton.CompilationError):
        return False
    return True


@triton.jit
def _norm_ada_inverse(X, row, WIDTH: tl.constexpr, EPS: tl.constexpr):
    lane = tl.arange(0, 32)
    component = tl.arange(0, 4)
    sums = tl.full((32, 4), 0., tl.float32)
    # Match the float32 CUDA mean for contiguous rows with four-element vector loads.
    for group in range(WIDTH // 128):
        col = (group * 32 + lane[:, None]) * 4 + component[None, :]
        value = tl.load(X + row * WIDTH + col).to(tl.float32)
        sums = sums + value * value
    subtotal = tl.full((32,), 0., tl.float32)
    for index in tl.static_range(4):
        term = tl.gather(sums, tl.full((32, 1), index, tl.int32), 1).reshape(32)
        subtotal = subtotal + term
    for step in tl.static_range(5):
        subtotal = subtotal + tl.gather(subtotal, (lane + (1 << step)) % 32, 0)
    square_sum = tl.sum(tl.where(lane == 0, subtotal, 0.), 0)
    return tl.rsqrt(square_sum * (1. / WIDTH) + EPS)


@triton.jit
def _norm_ada(X, W, INV, SCALE, SHIFT, INDEX, OUT, WIDTH: tl.constexpr,
              SCALE_STRIDE: tl.constexpr, SHIFT_STRIDE: tl.constexpr, TILE: tl.constexpr,
              ROUND_BEFORE_WEIGHT: tl.constexpr, FUSE_REDUCTION: tl.constexpr = False, EPS: tl.constexpr = 0.):
    row = tl.program_id(0).to(tl.int64)
    column = tl.arange(0, TILE)
    valid = column < WIDTH
    offset = row * WIDTH + column
    value = tl.load(X + offset, valid, other=0).to(tl.float32)
    inverse = _norm_ada_inverse(X, row, WIDTH, EPS) if FUSE_REDUCTION else tl.load(INV + row)
    normalized = value * inverse
    if ROUND_BEFORE_WEIGHT:
        normalized = normalized.to(tl.bfloat16).to(tl.float32)
    weight = tl.load(W + column, valid, other=0).to(tl.float32)
    normalized = (normalized * weight).to(tl.bfloat16).to(tl.float32)
    clock = tl.load(INDEX + row).to(tl.int64)
    scale = tl.load(SCALE + clock * SCALE_STRIDE + column, valid, other=0).to(tl.float32)
    shift = tl.load(SHIFT + clock * SHIFT_STRIDE + column, valid, other=0).to(tl.float32)
    scale = (1. + scale).to(tl.bfloat16).to(tl.float32)
    output = (normalized * scale).to(tl.bfloat16).to(tl.float32) + shift
    tl.store(OUT + offset, output, valid)


@triton.jit
def fused_residual_norm(X, ATTN, GATE, WEIGHT, SCALE, SHIFT, CLOCK, RESIDUAL, OUTPUT,
                        width: tl.constexpr, tile: tl.constexpr, eps: tl.constexpr,
                        gate_stride: tl.constexpr, scale_stride: tl.constexpr, shift_stride: tl.constexpr,
                        before_weight: tl.constexpr):
    row = tl.program_id(0).to(tl.int64)
    clock = tl.load(CLOCK + row).to(tl.int64)
    lane = tl.arange(0, 32)
    component = tl.arange(0, 4)
    squares = tl.full((32, 4), 0., tl.float32)
    # Use the same per-lane accumulation order as the CUDA mean in H3 RMSNorm.
    for group in range(width // 128):
        col = (group * 32 + lane[:, None]) * 4 + component[None, :]
        offset = row * width + col
        value = tl.load(X + offset).to(tl.float32)
        attended = tl.load(ATTN + offset).to(tl.float32)
        gate = tl.load(GATE + clock * gate_stride + col).to(tl.float32)
        gated = (attended * gate).to(tl.bfloat16).to(tl.float32)
        residual = (value + gated).to(tl.bfloat16)
        tl.store(RESIDUAL + offset, residual)
        value = residual.to(tl.float32)
        squares = squares + value * value
    subtotal = tl.full((32,), 0., tl.float32)
    for index in tl.static_range(4):
        subtotal = subtotal + tl.gather(squares, tl.full((32, 1), index, tl.int32), 1).reshape(32)
    for offset in tl.static_range(5):
        subtotal = subtotal + tl.gather(subtotal, (lane + (1 << offset)) % 32, 0)
    total = tl.sum(tl.where(lane == 0, subtotal, 0.), 0)
    inverse = tl.rsqrt(total * (1. / width) + eps)
    tl.debug_barrier()

    col = tl.arange(0, tile)
    valid = col < width
    address = row * width + col
    norm = tl.load(RESIDUAL + address, valid, other=0).to(tl.float32) * inverse
    if before_weight:
        norm = norm.to(tl.bfloat16).to(tl.float32)
    weight = tl.load(WEIGHT + col, valid, other=0).to(tl.float32)
    norm = (norm * weight).to(tl.bfloat16).to(tl.float32)
    scale = tl.load(SCALE + clock * scale_stride + col, valid, other=0).to(tl.float32)
    shift = tl.load(SHIFT + clock * shift_stride + col, valid, other=0).to(tl.float32)
    scale = (scale + 1.).to(tl.bfloat16).to(tl.float32)
    tl.store(OUTPUT + address, (norm * scale).to(tl.bfloat16).to(tl.float32) + shift, valid)


def normalized_ada(value, weight, eps, scale, shift, indices, rounding, chunk_tokens=0, *, reduction_calls=None):
    width = value.shape[-1]
    out = torch.empty_like(value)
    rows = value.shape[1]
    step = chunk_tokens or max(rows, 1)
    fused_rows = 0
    if reduction_calls is not None and width in (5376, 7168) and min(rows, step) >= 16:
        tail = rows % step
        # A short final chunk uses a different native reduction block layout.
        fused_rows = rows - tail if 0 < tail < 16 else rows
        _norm_ada[(fused_rows,)](
            value, weight, value, scale, shift, indices, out, width, scale.stride(0), shift.stride(0),
            triton.next_power_of_2(width), rounding == "before-weight", True, eps,
            num_warps=4, enable_fp_fusion=False,
        )
        reduction_calls[0] += 1
    for start in range(fused_rows, rows, step):
        stop = min(start + step, rows)
        section = value[:, start:stop]
        # Keep the native FP32 reduction and bound its scratch space on long clips.
        inv = section.float().square_().mean(dim=-1).add_(eps).rsqrt_()
        _norm_ada[(stop - start,)](
            section, weight, inv, scale, shift, indices[start:stop], out[:, start:stop], width,
            scale.stride(0), shift.stride(0), triton.next_power_of_2(width),
            rounding == "before-weight", num_warps=8, enable_fp_fusion=False,
        )
    return out


def residual_ada(hidden, attended, gate, weight, eps, scale, shift, indices, rounding, chunk_tokens):
    rows, width = hidden.shape[1:]
    tail = rows % (chunk_tokens or rows)
    # The native CUDA reduction changes its layout for short final chunks.
    fused_rows = rows - tail if 0 < tail < 16 else rows
    residual, output = torch.empty_like(hidden), torch.empty_like(hidden)
    fused_residual_norm[(fused_rows,)](
        hidden, attended, gate, weight, scale, shift, indices, residual, output,
        width, triton.next_power_of_2(width), eps, gate.stride(0), scale.stride(0), shift.stride(0),
        rounding == "before-weight", num_warps=4, enable_fp_fusion=False,
    )
    if fused_rows != rows:
        remaining = slice(fused_rows, None)
        extra = indexed_ada(hidden[:, remaining], gate, attended[:, remaining], indices[remaining], gate=True)
        residual[:, remaining].copy_(extra)
        output[:, remaining].copy_(
            normalized_ada(extra, weight, eps, scale, shift, indices[remaining], rounding, chunk_tokens)
        )
    return residual, output


@lru_cache(maxsize=16)
def select_residual_ada(device, width, eps, rounding):
    if width not in (5376, 7168):
        return False
    generator = torch.Generator(device=device).manual_seed(230)

    def sample(*shape):
        return torch.randn(shape, generator=generator, device=device, dtype=torch.bfloat16)

    hidden, attended, weight = sample(1, 261, width), sample(1, 261, width), sample(width)
    hidden[..., ::9] *= 12
    gate, scale, shift, *_ = sample(11, 6 * width).chunk(6, dim=1)
    indices = torch.arange(261, device=device) % 11
    try:
        expected = indexed_ada(hidden, gate, attended, indices, gate=True)
        expected_norm = normalized_ada(expected, weight, eps, scale, shift, indices, rounding, 128,
                                       reduction_calls=[0])
        actual, actual_norm = residual_ada(hidden, attended, gate, weight, eps, scale, shift, indices, rounding, 128)
        return torch.equal(expected, actual) and torch.equal(expected_norm, actual_norm)
    except torch.cuda.OutOfMemoryError:
        raise
    except (RuntimeError, triton.CompilationError, NotImplementedError):
        return False


@lru_cache(maxsize=16)
def select_fused_norm_reduction(device, width, eps, rounding):
    if width not in (5376, 7168):
        return False
    rng = torch.Generator(device=device).manual_seed(797)
    value = torch.randn((1, 261, width), generator=rng, device=device, dtype=torch.bfloat16)
    value[..., ::13] *= 8
    value[:, 3::7] *= .03125
    weight = torch.randn(width, generator=rng, device=device, dtype=torch.bfloat16)
    table = torch.randn((9, 6 * width), generator=rng, device=device, dtype=torch.bfloat16)
    scale, shift = table.chunk(6, dim=1)[:2]
    indices = torch.arange(value.shape[1], device=device) % table.shape[0]
    try:
        expected = normalized_ada(value, weight, eps, scale, shift, indices, rounding, 127)
        actual = normalized_ada(value, weight, eps, scale, shift, indices, rounding, 127, reduction_calls=[0])
        return torch.equal(expected, actual)
    except torch.cuda.OutOfMemoryError:
        raise
    except (RuntimeError, triton.CompilationError, NotImplementedError):
        return False


def install_chunked_rmsnorm(module, tokens):
    """Bound the temporary FP32 activation used by native RMSNorm."""
    def chunk_forward(original):
        def forward(value):
            if value.ndim < 3 or value.shape[1] <= tokens:
                return original(value)
            result = None
            for start in range(0, value.shape[1], tokens):
                stop = min(start + tokens, value.shape[1])
                chunk = original(value[:, start:stop])
                if result is None:
                    result = chunk.new_empty(value.shape)
                result[:, start:stop].copy_(chunk)
            return result

        return forward

    layers = [layer for layer in module.modules() if type(layer) is torch.nn.RMSNorm]
    for layer in layers:
        layer.forward = chunk_forward(layer.forward)
    return len(layers)


@triton.jit
def _add_lora(X, W, OUT, rows, width: tl.constexpr, rank: tl.constexpr,
              block_rows: tl.constexpr, block_cols: tl.constexpr, block_rank: tl.constexpr):
    row = tl.program_id(0) * block_rows + tl.arange(0, block_rows)
    col = tl.program_id(1) * block_cols + tl.arange(0, block_cols)
    offset = tl.arange(0, block_rank)
    acc = tl.full((block_rows, block_cols), 0., tl.float32)
    for block in range(tl.cdiv(rank, block_rank)):
        k = offset + block * block_rank
        x = tl.load(X + row[:, None] * rank + k[None, :],
                    (row[:, None] < rows) & (k[None, :] < rank), other=0)
        w = tl.load(W + col[None, :] * rank + k[:, None],
                    (col[None, :] < width) & (k[:, None] < rank), other=0)
        acc = tl.dot(x, w, acc)
    positions = OUT + row[:, None] * width + col[None, :]
    valid = (row[:, None] < rows) & (col[None, :] < width)
    base = tl.load(positions, valid, other=0).to(tl.float32)
    # PEFT rounds the adapter projection to BF16 before adding its residual.
    update = acc.to(tl.bfloat16).to(tl.float32)
    tl.store(positions, base + update, valid)


def install_inplace_lora(module, *, fused_calls=None):
    """Reuse the projection output when adding a vanilla PEFT adapter at inference."""
    from peft.tuners.lora.layer import Linear as LoRALinear

    def inference_forward(layer):
        original = layer.forward

        def forward(value, *args, **kwargs):
            if (args or kwargs or layer.training or torch.is_grad_enabled() or layer.merged
                    or layer.disable_adapters or getattr(layer, "lora_variant", None)):
                return original(value, *args, **kwargs)
            result = layer.base_layer(value)
            dtype = result.dtype
            for adapter in layer.active_adapters:
                if adapter not in layer.lora_A:
                    continue
                down = layer.lora_A[adapter]
                value = layer._cast_input_dtype(value, down.weight.dtype)
                low_rank = down(layer.lora_dropout[adapter](value))
                up = layer.lora_B[adapter]
                scale = layer.scaling[adapter]
                if (fused_calls is not None and scale == 1 and type(up) is torch.nn.Linear and up.bias is None
                        and not up._forward_pre_hooks and not up._forward_hooks
                        and low_rank.device == up.weight.device == result.device
                        and result.is_cuda and low_rank.dtype == up.weight.dtype == dtype == torch.bfloat16
                        and result.is_contiguous() and low_rank.is_contiguous() and up.weight.is_contiguous()
                        and up.in_features == 384 and up.out_features in (5376, 7168)):
                    rows = low_rank.numel() // up.in_features
                    if rows >= 32768:
                        grid = triton.cdiv(rows, 64), triton.cdiv(up.out_features, 256)
                        try:
                            _add_lora[grid](low_rank, up.weight, result, rows, up.out_features, up.in_features,
                                            64, 256, 32, num_warps=4, num_stages=3)
                        except (triton.CompilationError, NotImplementedError):
                            pass
                        else:
                            fused_calls[0] += 1
                            continue
                update = up(low_rank)
                if scale != 1:
                    update.mul_(scale)
                if update.dtype == result.dtype:
                    result.add_(update)
                else:
                    result = result + update
            return result.to(dtype)

        return forward

    layers = [layer for layer in module.modules() if type(layer) is LoRALinear]
    for layer in layers:
        layer.forward = inference_forward(layer)
    return len(layers)


@lru_cache(maxsize=8)
def select_normalized_ada(device, width, eps, chunk_tokens=0):
    if not 0 < width <= 8192:
        return None
    rng = torch.Generator(device=device).manual_seed(764)
    dtype = torch.bfloat16
    with torch.no_grad(), torch.autocast("cuda", dtype=dtype):
        rows = chunk_tokens + 373 if chunk_tokens else 1373
        value = torch.randn((1, rows, width), device=device, generator=rng, dtype=dtype)
        value[..., ::127] *= 15
        weight = torch.randn(width, device=device, generator=rng, dtype=dtype)
        table = torch.randn((11, 2 * width), device=device, generator=rng, dtype=dtype) * .1
        scale, shift = table.chunk(2, dim=-1)
        indices = torch.arange(value.shape[1], device=device) % table.shape[0]
        sections = value.split(chunk_tokens or rows, dim=1)
        normalized = torch.cat([torch.nn.functional.rms_norm(part, (width,), weight, eps) for part in sections], dim=1)
        reference = indexed_ada(normalized, scale, shift, indices)
        for mode in ("after-weight", "before-weight"):
            try:
                result = normalized_ada(value, weight, eps, scale, shift, indices, mode, chunk_tokens)
            except (RuntimeError, triton.CompilationError):
                return None
            if torch.equal(result, reference):
                return mode
    return None


class FeedForwardShard:
    """Split at the original chunk boundaries to keep each GEMM's shape."""

    def __init__(self, tokens, chunk, rank, world):
        chunks, remainder = divmod((tokens + chunk - 1) // chunk, world)
        boundaries = [min(tokens, chunk * (index * chunks + min(index, remainder)))
                      for index in range(world + 1)]
        self.rows = slice(boundaries[rank], boundaries[rank + 1])
        self.sizes = tuple(right - left for left, right in zip(boundaries, boundaries[1:]))
        self.padded_rows = max(self.sizes)

    def gather(self, value):
        import torch.distributed as dist

        local = value.squeeze(0).contiguous()
        if local.shape[0] < self.padded_rows:
            local = torch.nn.functional.pad(local, (0, 0, 0, self.padded_rows - local.shape[0]))
        packed = local.new_empty((len(self.sizes) * self.padded_rows, local.shape[1]))
        dist.all_gather_into_tensor(packed, local)
        if sum(self.sizes) == packed.shape[0]:
            return packed.unsqueeze(0)
        blocks = packed.split(self.padded_rows)
        return torch.cat([part[:size] for part, size in zip(blocks, self.sizes, strict=True)]).unsqueeze(0)


def indexed_block(block, chunked_ffn, shard=None, *, attention_rows=False, shard_ffn_norm=False,
                  norm_rounding=None, norm_calls=None, norm_chunk_tokens=0, norm_reduction_calls=None,
                  residual_norm_calls=None):
    original = block.forward
    local_ffn = attention_rows or shard_ffn_norm

    def can_normalize(norm, value, scale, shift, indices):
        return (norm_rounding is not None and type(norm) is torch.nn.RMSNorm and norm.weight is not None
                and not norm._forward_hooks and not norm._forward_pre_hooks
                and value.shape[1] > 0 and value.dtype == norm.weight.dtype == scale.dtype == shift.dtype == torch.bfloat16
                and value.is_cuda and value.is_contiguous() and norm.weight.is_contiguous()
                and indices.is_contiguous() and scale.stride(-1) == shift.stride(-1) == 1)

    def normalize(norm, value, scale, shift, indices):
        if can_normalize(norm, value, scale, shift, indices):
            norm_calls[0] += 1
            return normalized_ada(value, norm.weight, norm.eps, scale, shift, indices, norm_rounding,
                                  norm_chunk_tokens, reduction_calls=norm_reduction_calls)
        return indexed_ada(norm(value), scale, shift, indices)

    def forward(hidden, temb, indices, rotary_emb, attention_mask=None, adaln_table=None):
        if torch.is_grad_enabled() or indices.ndim != 1 or hidden.ndim != 3 or hidden.shape[0] != 1:
            if local_ffn:
                raise ValueError("Sharded transformer rows need a single packed inference sequence")
            return original(hidden, temb, indices, rotary_emb, attention_mask, adaln_table)
        tables = block.adaln_proj(temb) if adaln_table is None else adaln_table.chunk(6, dim=-1)
        shift_attn, scale_attn, gate_attn, shift_ff, scale_ff, gate_ff = tables
        norm = normalize(block.norm1, hidden, scale_attn, shift_attn, indices)
        attended = block.attn(norm, rotary_emb, attention_mask)
        size = block._training_ff_chunk_size
        chunked = size and hidden.shape[1] > block._training_ff_chunk_threshold
        if local_ffn:
            hidden = hidden[:, shard.rows]
            indices = indices[shard.rows]
            if shard_ffn_norm:
                attended = attended[:, shard.rows]
        norm2 = block.norm2
        if (residual_norm_calls is not None and hidden.shape[1] >= 4096 and hidden.shape[-1] in (5376, 7168)
                and attended.shape == hidden.shape and attended.is_contiguous()
                and attended.dtype == gate_attn.dtype == torch.bfloat16 and gate_attn.stride(-1) == 1
                and can_normalize(norm2, hidden, scale_ff, shift_ff, indices)):
            residual, norm = residual_ada(hidden, attended, gate_attn, norm2.weight, norm2.eps,
                                          scale_ff, shift_ff, indices, norm_rounding, norm_chunk_tokens)
            residual_norm_calls[0] += 1
            norm_calls[0] += 1
            norm_reduction_calls[0] += 1
        else:
            residual = indexed_ada(hidden, gate_attn, attended, indices, gate=True)
            norm = normalize(norm2, residual, scale_ff, shift_ff, indices)
        if shard is not None and not local_ffn:
            norm = norm[:, shard.rows]
            residual = residual[:, shard.rows]
            indices = indices[shard.rows]
        if chunked and norm.shape[1] > size:
            output = chunked_ffn(block.ff, norm, size, False, assembly=block._training_ff_assembly)
        else:
            output = block.ff(norm)
            if chunked:
                output = output.to(norm.dtype)
        output = indexed_ada(residual, gate_ff, output, indices, gate=True)
        return shard.gather(output) if shard is not None else output

    return forward
