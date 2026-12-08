"""Low-precision candidates for paired inference runs."""
from contextlib import contextmanager
from functools import lru_cache
import logging

import torch
import triton
import triton.language as tl
from triton.language.extra.cuda import libdevice
from torch import nn


@lru_cache(maxsize=8)
def warn_gemm_fallback(precision, error):
    logging.getLogger(__name__).warning("%s GPU operator unavailable (%s). Using PyTorch BF16 with packed weights.",
                                        precision, error)


@triton.jit
def _quantize_rows(X, Q, S, INV, K: tl.constexpr, TILE: tl.constexpr, SMOOTH: tl.constexpr):
    row = tl.program_id(0)
    col = tl.arange(0, TILE)
    value = tl.load(X + row * K + col, col < K, other=0).to(tl.float32)
    if SMOOTH:
        value *= tl.load(INV + col, col < K, other=0)
    scale = tl.maximum(tl.max(tl.abs(value), 0), 1.e-8) / 127.
    code = libdevice.rint(value / scale)
    tl.store(Q + row * K + col, code.to(tl.int8), col < K)
    tl.store(S + row, scale)


@triton.jit
def _quantize_fp8_rows(X, Q, S, INV, K: tl.constexpr, TILE: tl.constexpr, SMOOTH: tl.constexpr):
    row = tl.program_id(0)
    col = tl.arange(0, TILE)
    value = tl.load(X + row * K + col, col < K, other=0).to(tl.float32)
    if SMOOTH:
        value *= tl.load(INV + col, col < K, other=0)
    scale = tl.maximum(tl.max(tl.abs(value), 0), 1.e-8) / 448.
    codes = tl.minimum(448., tl.maximum(-448., value / scale))
    tl.store(Q + row * K + col, codes, col < K)
    tl.store(S + row, scale)


@triton.jit
def _int8_epilogue(C, AS, BS, B, OUT, M: tl.constexpr, N: tl.constexpr,
                   BIAS: tl.constexpr, TILE: tl.constexpr):
    ix = tl.program_id(0) * TILE + tl.arange(0, TILE)
    values = tl.load(C + ix, ix < M * N, other=0).to(tl.float32)
    xscale = tl.load(AS + ix // N, ix < M * N, other=0)
    wscale = tl.load(BS + ix % N)
    result = values * xscale * wscale
    if BIAS:
        result += tl.load(B + ix % N).to(tl.float32)
    tl.store(OUT + ix, result, ix < M * N)



@triton.jit
def _int8_matmul(A, B, AS, BS, BIAS, OUT,
                 M: tl.constexpr, N: tl.constexpr, K: tl.constexpr, HAS_BIAS: tl.constexpr,
                 BM: tl.constexpr, BN: tl.constexpr, BK: tl.constexpr):
    rows = tl.program_id(0) * BM + tl.arange(0, BM)
    cols = tl.program_id(1) * BN + tl.arange(0, BN)
    kk = tl.arange(0, BK)
    lhs = A + rows[:, None] * K + kk[None, :]
    rhs = B + kk[:, None] + cols[None, :] * K
    accum = tl.full((BM, BN), 0, tl.int32)
    for block in range(tl.cdiv(K, BK)):
        valid = block * BK + kk < K
        a = tl.load(lhs, (rows[:, None] < M) & valid[None, :], other=0)
        b = tl.load(rhs, (cols[None, :] < N) & valid[:, None], other=0)
        accum = tl.dot(a, b, accum, out_dtype=tl.int32)
        lhs += BK
        rhs += BK
    a_scale = tl.load(AS + rows, rows < M, other=0)
    b_scale = tl.load(BS + cols, cols < N, other=0)
    value = accum.to(tl.float32) * a_scale[:, None] * b_scale[None, :]
    if HAS_BIAS:
        value += tl.load(BIAS + cols, cols < N, other=0).to(tl.float32)[None, :]
    tl.store(OUT + rows[:, None] * N + cols[None, :], value, (rows[:, None] < M) & (cols[None, :] < N))


@triton.jit
def _fp8_scaled_matmul(A, B, AS, BS, BIAS, OUT, M, N: tl.constexpr, K: tl.constexpr,
                       CHANNELWISE: tl.constexpr, HAS_BIAS: tl.constexpr, SEPARATE_ACCUM: tl.constexpr,
                       BM: tl.constexpr, BN: tl.constexpr, BK: tl.constexpr):
    rows = tl.program_id(0) * BM + tl.arange(0, BM)
    cols = tl.program_id(1) * BN + tl.arange(0, BN)
    offsets = tl.arange(0, BK)
    lhs = A + rows[:, None] * K + offsets[None, :]
    rhs = B + offsets[:, None] + cols[None, :] * K
    total = tl.full((BM, BN), 0., tl.float32)
    zero = tl.full((), 0, tl.uint8).to(tl.float8e4nv, bitcast=True)
    for block in range(tl.cdiv(K, BK)):
        valid = block * BK + offsets < K
        activation = tl.load(lhs, (rows[:, None] < M) & valid[None, :], other=zero)
        weight = tl.load(rhs, (cols[None, :] < N) & valid[:, None], other=zero)
        if SEPARATE_ACCUM:
            partial = tl.dot(activation, weight, max_num_imprecise_acc=0)
            # On Ada, keep the running sum outside the FP8 tensor-core accumulator.
            total = tl.inline_asm_elementwise("add.rn.f32 $0, $1, $2;", "=f,f,f",
                                              [total, partial], dtype=tl.float32, is_pure=True, pack=1)
        else:
            total = tl.dot(activation, weight, total, max_num_imprecise_acc=0)
        lhs += BK
        rhs += BK
    if CHANNELWISE:
        activation_scale = tl.load(AS + rows, rows < M, other=0.)
        weight_scale = tl.load(BS + cols, cols < N, other=0.)
        total *= activation_scale[:, None] * weight_scale[None, :]
    else:
        total *= tl.load(AS) * tl.load(BS)
    if HAS_BIAS:
        total += tl.load(BIAS + cols, cols < N, other=0.).to(tl.float32)[None, :]
    tl.store(OUT + rows[:, None] * N + cols[None, :], total, (rows[:, None] < M) & (cols[None, :] < N))


@triton.jit
def _grouped_weight_matmul(A, W, S, BIAS, OUT, M: tl.constexpr, N: tl.constexpr, K: tl.constexpr,
                      GROUP: tl.constexpr, FP8: tl.constexpr, HAS_BIAS: tl.constexpr, BM: tl.constexpr, BN: tl.constexpr,
                      BK: tl.constexpr):
    rows = tl.program_id(0) * BM + tl.arange(0, BM)
    cols = tl.program_id(1) * BN + tl.arange(0, BN)
    offset = tl.arange(0, BK)
    total = tl.full((BM, BN), 0., tl.float32)
    for block in range(K // BK):
        k = block * BK + offset
        value = tl.load(A + rows[:, None] * K + k[None, :], rows[:, None] < M, other=0)
        codes = tl.load(W + k[:, None] + cols[None, :] * K, cols[None, :] < N, other=0)
        if FP8:
            codes = codes.to(tl.float8e4nv, bitcast=True)
        scales = tl.load(S + (block * BK // GROUP) * N + cols, cols < N, other=0)
        restored = (codes.to(tl.float32) * scales[None, :]).to(tl.bfloat16)
        total = tl.dot(value, restored, total)
    if HAS_BIAS:
        total += tl.load(BIAS + cols, cols < N, other=0).to(tl.float32)[None, :]
    tl.store(OUT + rows[:, None] * N + cols[None, :], total, (rows[:, None] < M) & (cols[None, :] < N))


@triton.jit
def _restore_grouped_weights(W, S, OUT, N: tl.constexpr, K: tl.constexpr, GROUP: tl.constexpr,
                             FP8: tl.constexpr, TILE: tl.constexpr):
    offset = tl.program_id(0) * TILE + tl.arange(0, TILE)
    valid = offset < N * K
    code = tl.load(W + offset, valid, other=0)
    if FP8:
        code = code.to(tl.float8e4nv, bitcast=True)
    scale = tl.load(S + (offset % K // GROUP) * N + offset // K, valid, other=0)
    tl.store(OUT + offset, code.to(tl.float32) * scale, valid)


def fit_output(candidate, target, ridge=1e-3):
    """Fit a regularized per-channel affine map on paired calibration embeddings."""
    if candidate.shape != target.shape:
        raise ValueError("Paired calibration tensors differ in shape")
    x = candidate.reshape(-1, candidate.shape[-1]).float()
    y = target.reshape_as(x).float()
    mean_x, mean_y = x.mean(0), y.mean(0)
    x, y = x - mean_x, y - mean_y
    energy = x.square().sum(0)
    regularizer = ridge * energy.mean().clamp_min(1e-8)
    scale = ((x * y).sum(0) + regularizer) / (energy + regularizer)
    scale = scale.clamp(.75, 1.25)
    return scale, mean_y - scale * mean_x


def apply_output(value, correction):
    data = value.float()
    corrected = data * correction["scale"] + correction["bias"]
    if "features" in correction:
        centered = data - correction["mean"]
        corrected = corrected + (centered @ correction["features"]) @ correction["residual_basis"]
    return corrected.to(value.dtype)



class Int8AttentionActivations:
    """Keep the W8A8 input shared by the Q, K and V projections of one attention call."""

    def __init__(self):
        self.active = False
        self.value = self.version = self.packed = None

    def begin(self, module, inputs):
        self.active = True

    def end(self, module, inputs, output):
        self.active = False
        self.value = self.version = self.packed = None

    def lookup(self, value):
        # Inference tensors lack a version counter. H3's projections read the
        # same unmodified hidden states within each attention call.
        version = None if value.is_inference() else value._version
        if self.value is value and self.version == version:
            return self.packed
        self.value, self.version, self.packed = value, version, None
        return None


class QuantizedLinear(nn.Module):
    def __init__(self, linear, precision, correct, use_sgl=False, quantize_on=None, retain_bf16=False,
                 weight_group=0, activation_max=None, smooth_alpha=.5, preserve_protected_geometry=False,
                 outlier_columns=0, packed=None):
        super().__init__()
        self.precision = precision
        self.in_features = linear.in_features
        self.out_features = linear.out_features
        self.use_sgl = use_sgl
        self.weight_group = weight_group
        self.preserve_protected_geometry = preserve_protected_geometry
        self.channelwise_fp8 = precision == "fp8" and (use_sgl or (packed is not None and packed[1].ndim > 0))
        self.used_sgl = False
        self.use_scaled_mm = True
        self.use_triton_fp8 = True
        self.use_grouped_triton = True
        self.use_accelerated_gemm = True
        self.used_triton_fp8 = False
        self.used_scaled_mm = False
        self.used_grouped_triton = False
        self.used_int8_gemm = False
        self.prefer_torch_int8 = False
        self.int8_attention_activations = None
        self.int8_attention_activation_hits = 0
        self.used_weight_only = False
        storage_device = "cpu" if linear.weight.is_meta else linear.weight.device
        self.register_buffer("bias", None if linear.bias is None else linear.bias.detach())
        self.register_buffer("bf16_weight", linear.weight.detach() if retain_bf16 else None)
        self.register_buffer("_dtype", torch.empty(0, device=storage_device, dtype=linear.weight.dtype))
        self.rows = None
        self.replace_protected_rows = False
        self.use_bf16 = False
        self.phase_source = self.phase_weight = None
        self.precise_activation_steps = ()
        self.cache_grouped_weight = False
        self.cache_restored_weight = False
        self.used_precise_activation = False
        if packed is not None:
            codes, scales = packed
            self.register_buffer("input_inverse", None)
            self.register_buffer("kept_columns", None)
            self.register_buffer("kept_weights", None)
            self.register_buffer("codes", codes.to(storage_device))
            self.register_buffer("scales", scales.to(storage_device))
            return
        values = linear.weight.detach().to(device=quantize_on or storage_device, dtype=torch.float32)
        input_inverse = None
        kept_columns = kept_weights = None
        if type(outlier_columns) is not int or not 0 <= outlier_columns < self.in_features:
            raise ValueError("Invalid number of BF16 input columns")
        if outlier_columns and activation_max is None:
            raise ValueError("BF16 input columns require activation calibration")
        if activation_max is not None:
            if weight_group or activation_max.shape != (self.in_features,) or not 0 <= smooth_alpha <= 1:
                raise ValueError("SmoothQuant requires a calibration vector and an activation-quantized GEMM")
            activation_max = activation_max.to(values).clamp_min(1e-6)
            if not bool(activation_max.isfinite().all()):
                raise ValueError("Nonfinite activation calibration")
            weight_max = values.abs().amax(0).clamp_min(1e-6)
            if outlier_columns:
                importance = activation_max * weight_max
                kept_columns = importance.argsort(descending=True, stable=True)[:outlier_columns].sort().values
                kept_weights = values.index_select(1, kept_columns).to(linear.weight).contiguous()
            smooth = (activation_max.pow(smooth_alpha) / weight_max.pow(1 - smooth_alpha)).clamp_(1/32, 32)
            values = values * smooth
            if kept_columns is not None:
                values.index_fill_(1, kept_columns, 0)
            input_inverse = smooth.reciprocal().to(storage_device)
            if kept_columns is not None:
                kept_columns = kept_columns.to(storage_device)
                input_inverse.index_fill_(0, kept_columns, 0)
        self.register_buffer("input_inverse", input_inverse)
        self.register_buffer("kept_columns", kept_columns)
        self.register_buffer("kept_weights", kept_weights)
        if weight_group:
            if precision not in {"int8", "fp8"} or weight_group not in (32, 64, 128) or self.in_features % weight_group:
                raise ValueError("Grouped 8-bit weights require aligned input columns")
            groups = values.reshape(self.out_features, -1, weight_group)
            limit = 127 if precision == "int8" else 448
            scales = groups.abs().amax(-1).clamp_min(1e-8) / limit
            normalized = groups / scales[..., None]
            if precision == "int8":
                codes = normalized.round_().clamp_(-limit, limit).to(torch.int8)
            else:
                codes = normalized.clamp_(-limit, limit).to(torch.float8_e4m3fn)
            del normalized
            if correct:
                restored = codes.float() * scales[..., None]
                gain = (groups * restored).sum(-1) / restored.square().sum(-1).clamp_min(1e-8)
                scales = scales * gain.clamp(.9, 1.1)
            codes = codes.reshape_as(values)
            scales = scales.t()
        elif precision == "int8":
            scales = values.abs().amax(-1).clamp_min(1e-8) / 127
            codes = (values / scales[:, None]).round().clamp(-127, 127).to(torch.int8)
            if correct:
                # Per-output least squares under an isotropic input covariance.
                restored = codes.float() * scales[:, None]
                gain = (values * restored).sum(-1) / restored.square().sum(-1).clamp_min(1e-8)
                scales = scales * gain.clamp(.9, 1.1)
        elif self.channelwise_fp8:
            scales = values.abs().amax(-1).clamp_min(1e-8) / 448
            codes = (values / scales[:, None]).clamp(-448, 448).to(torch.float8_e4m3fn)
            if correct:
                restored = codes.float() * scales[:, None]
                gain = (values * restored).sum(-1) / restored.square().sum(-1).clamp_min(1e-8)
                scales = scales * gain.clamp(.9, 1.1)
        elif precision == "fp8":
            scales = values.abs().amax().clamp_min(1e-8) / 448
            codes = (values / scales).clamp(-448, 448).to(torch.float8_e4m3fn)
            if correct:
                restored = codes.float() * scales
                gain = (values * restored).sum() / restored.square().sum().clamp_min(1e-8)
                scales = scales * gain.clamp(.9, 1.1)
        else:
            raise ValueError("Unknown DiT precision")
        self.register_buffer("codes", codes.to(storage_device).t())
        self.register_buffer("scales", scales.to(storage_device).contiguous())

    @property
    def weight(self):
        return self._dtype

    def sgl_scaled_mm(self, activations, scale):
        if not self.use_sgl:
            return None
        from .sgl_video import kernels

        native, _ = kernels()
        kernel = getattr(native, f"{self.precision}_scaled_mm", None)
        if kernel is not None:
            try:
                output = kernel(activations, self.codes, scale.reshape(-1, 1),
                                self.scales.reshape(-1, 1), torch.bfloat16, self.bias)
            except torch.cuda.OutOfMemoryError:
                raise
            except (RuntimeError, ValueError, TypeError, NotImplementedError):
                self.use_sgl = False
            else:
                self.used_sgl = True
                return output
        return None

    def grouped_weight(self):
        group = self.weight_group or self.in_features
        if self.use_grouped_triton and self.codes.is_cuda:
            weight = self._dtype.new_empty((self.out_features, self.in_features))
            fp8 = self.precision == "fp8"
            codes = self.codes.view(torch.uint8) if fp8 else self.codes
            try:
                _restore_grouped_weights[(triton.cdiv(weight.numel(), 1024),)](
                    codes, self.scales, weight, self.out_features, self.in_features, group, fp8, 1024,
                )
                return weight
            except torch.cuda.OutOfMemoryError:
                raise
            except (triton.CompilationError, OSError, RuntimeError, NotImplementedError):
                self.use_grouped_triton = False
        groups = self.codes.t().reshape(self.out_features, -1, group).float()
        scales = self.scales.t() if self.weight_group else self.scales.reshape(-1, 1)
        return groups.mul_(scales[..., None]).reshape(self.out_features, self.in_features).to(self._dtype)

    def precise_activation(self, value):
        weight = self.bf16_weight
        if weight is None:
            if not self.cache_restored_weight:
                raise RuntimeError("BF16 activation path requires an original or restorable weight")
            if self.phase_weight is None:
                self.phase_weight = self.grouped_weight()
            weight = self.phase_weight
            self.used_precise_activation = True
        return torch.nn.functional.linear(value, weight, self.bias)

    def fp8_weight_only(self, value):
        self.used_weight_only = True
        if self.weight_group:
            if self.cache_grouped_weight:
                if self.phase_weight is None:
                    self.phase_weight = self.grouped_weight()
                weight = self.phase_weight
            else:
                weight = self.grouped_weight()
        else:
            weight = self.codes.t().float().mul_(self.scales.reshape(-1, 1))
        if self.input_inverse is not None:
            weight = weight * self.input_inverse
        return torch.nn.functional.linear(value, weight.to(dtype=value.dtype), self.bias)

    def scaled_fp8(self, value, codes, act_scale, weight_scale):
        out = self.sgl_scaled_mm(codes, act_scale)
        if out is not None:
            return out
        if self.use_scaled_mm:
            try:
                out = torch._scaled_mm(codes, self.codes, scale_a=act_scale,
                                       scale_b=weight_scale, bias=self.bias, out_dtype=torch.bfloat16)
            except torch.cuda.OutOfMemoryError:
                raise
            except (AttributeError, RuntimeError, ValueError, TypeError, NotImplementedError):
                self.use_scaled_mm = False
            else:
                self.used_scaled_mm = True
                return out
        if self.use_triton_fp8 and self.codes.stride() == (1, codes.shape[1]) and codes.shape[0]:
            rows, width = codes.shape
            out = torch.empty((rows, self.out_features), dtype=torch.bfloat16, device=codes.device)
            bias = self.bias if self.bias is not None else self.scales
            try:
                grid = (triton.cdiv(rows, 64), triton.cdiv(self.out_features, 128))
                separate_accum = torch.cuda.get_device_capability(codes.device) < (9, 0)
                _fp8_scaled_matmul[grid](codes, self.codes, act_scale, weight_scale, bias, out, rows,
                                         self.out_features, width, self.channelwise_fp8, self.bias is not None,
                                         separate_accum, 64, 128, 64, num_warps=4, num_stages=3,
                                         enable_fp_fusion=False)
            except torch.cuda.OutOfMemoryError:
                raise
            except (triton.CompilationError, RuntimeError, ValueError, NotImplementedError):
                self.use_triton_fp8 = False
            else:
                self.used_triton_fp8 = True
                return out
        return self.fp8_weight_only(value)

    def forward(self, value):
        if self.precise_activation_steps and self.phase_cursor.step in self.precise_activation_steps:
            return self.precise_activation(value)
        if self.phase_source is not None and self.phase_cursor.step in self.phase_steps:
            if self.phase_weight is None:
                self.phase_weight = self.phase_source.to(device=value.device)
            return torch.nn.functional.linear(value, self.phase_weight, self.bias)
        if self.use_bf16:
            return self.precise_activation(value)
        if self.rows is None:
            return self.quantized(value)
        protected, fast = self.rows
        if self.replace_protected_rows:
            if value.ndim != 3 or value.shape[1] != protected.numel() + fast.numel():
                raise ValueError("The packed audio mask does not cover the attention projection")
            output = self.quantized(value)
            reference = self.precise_activation(value.index_select(1, protected))
            return output.index_copy_(1, protected, reference)
        if self.preserve_protected_geometry:
            # cuBLAS can change BF16 rounding when the number of rows changes.
            reference = self.precise_activation(value)
            if fast.numel():
                approximate = self.quantized(value.index_select(1, fast))
                reference.index_copy_(1, fast, approximate)
            return reference
        reference = value.index_select(1, protected)
        reference = self.precise_activation(reference)
        if not fast.numel():
            return reference
        approximate = self.quantized(value.index_select(1, fast))
        output = approximate.new_empty((*value.shape[:-1], self.out_features))
        return output.index_copy_(1, fast, approximate).index_copy_(1, protected, reference)

    def quantized(self, value):
        shape = (*value.shape[:-1], self.out_features)
        flat = value.reshape(-1, self.in_features).contiguous()
        activation_source = value if (self.int8_attention_activations is not None
                                      and (self.rows is None or self.replace_protected_rows)
                                      and value.is_contiguous()) else None
        out = self.quantized_gemm(flat, activation_source)
        if self.kept_columns is not None:
            out = out + torch.nn.functional.linear(flat.index_select(1, self.kept_columns), self.kept_weights)
        return out.view(shape)

    def quantized_gemm(self, flat, activation_source=None):
        if self.use_accelerated_gemm:
            try:
                return self.accelerated_gemm(flat, activation_source)
            except torch.cuda.OutOfMemoryError:
                raise
            except (triton.CompilationError, OSError, RuntimeError, NotImplementedError) as error:
                self.use_accelerated_gemm = False
                self.use_grouped_triton = False
                warn_gemm_fallback(self.precision, type(error).__name__)
        return self.fp8_weight_only(flat)

    def int8_activations(self, flat, source, rows, cols, padded, inverse, smooth):
        cache = self.int8_attention_activations
        if cache is not None and cache.active and source is not None and not smooth:
            packed = cache.lookup(source)
            if packed is not None:
                self.int8_attention_activation_hits += 1
                return packed
        else:
            cache = None
        if padded != rows:
            flat = torch.nn.functional.pad(flat, (0, 0, 0, padded - rows))
        codes = torch.empty(flat.shape, device=flat.device, dtype=torch.int8)
        scale = torch.empty(padded, device=flat.device, dtype=torch.float32)
        _quantize_rows[(padded,)](flat, codes, scale, inverse, cols, triton.next_power_of_2(cols), smooth)
        if cache is not None:
            cache.packed = codes, scale
        return codes, scale

    def accelerated_gemm(self, flat, activation_source=None):
        if self.weight_group:
            self.used_weight_only = True
            if self.cache_grouped_weight or not self.use_grouped_triton:
                return self.fp8_weight_only(flat)
            rows, cols = flat.shape
            out = torch.empty((rows, self.out_features), dtype=torch.bfloat16, device=flat.device)
            bias = self.bias if self.bias is not None else self.scales
            fp8 = self.precision == "fp8"
            weight = self.codes.view(torch.uint8) if fp8 else self.codes
            try:
                _grouped_weight_matmul[(triton.cdiv(rows, 32), triton.cdiv(self.out_features, 64))](
                    flat, weight, self.scales, bias, out, rows, self.out_features, cols,
                    self.weight_group, fp8, self.bias is not None, 32, 64, 32, num_warps=4, num_stages=3,
                )
            except (triton.CompilationError, NotImplementedError):
                self.use_grouped_triton = False
                return self.fp8_weight_only(flat)
            self.used_grouped_triton = True
            return out
        if self.precision == "fp8" and not (self.use_scaled_mm or self.use_triton_fp8 or self.use_sgl):
            return self.fp8_weight_only(flat)
        smooth = self.input_inverse is not None
        inverse = self.input_inverse if smooth else self.scales
        if self.precision == "int8":
            rows, cols = flat.shape
            padded = max(32, (rows + 7) // 8 * 8)
            codes, scale = self.int8_activations(flat, activation_source, rows, cols, padded, inverse, smooth)
            column_major = self.codes.stride() == (1, cols)
            acc = None
            # cuBLAS W8A8 is faster for the measured Ada projections. Bound the
            # INT32 workspace for long clips and use a fused epilogue otherwise.
            prefer_torch = self.prefer_torch_int8 and padded * self.out_features * 4 <= 2**29
            if prefer_torch:
                try:
                    acc = torch._int_mm(codes, self.codes)
                except torch.cuda.OutOfMemoryError:
                    raise
                except (AttributeError, RuntimeError, ValueError, TypeError, NotImplementedError):
                    self.prefer_torch_int8 = False
            if acc is None and (fused := self.sgl_scaled_mm(codes, scale)) is not None:
                return fused[:rows]
            if acc is None and (rows < 512 or not column_major):
                try:
                    acc = torch._int_mm(codes, self.codes)
                except torch.cuda.OutOfMemoryError:
                    raise
                except (AttributeError, RuntimeError, ValueError, TypeError, NotImplementedError):
                    if not column_major:
                        raise
            out = torch.empty((rows, self.out_features), dtype=torch.bfloat16, device=flat.device)
            bias = self.bias if self.bias is not None else self.scales
            if acc is None:
                grid = (triton.cdiv(rows, 64), triton.cdiv(self.out_features, 128))
                _int8_matmul[grid](codes, self.codes, scale, self.scales, bias, out, rows,
                                   self.out_features, cols, self.bias is not None, 64, 128, 64,
                                   num_warps=4, num_stages=3, enable_fp_fusion=False)
            else:
                _int8_epilogue[(triton.cdiv(out.numel(), 1024),)](
                    acc, scale, self.scales, bias, out, rows, self.out_features,
                    self.bias is not None, 1024, enable_fp_fusion=False,
                )
            self.used_int8_gemm = True
        elif self.channelwise_fp8:
            rows, cols = flat.shape
            codes = torch.empty_like(flat, dtype=torch.float8_e4m3fn)
            scale = torch.empty((rows, 1), device=flat.device, dtype=torch.float32)
            _quantize_fp8_rows[(rows,)](flat, codes, scale, inverse, cols, triton.next_power_of_2(cols), smooth)
            out = self.scaled_fp8(flat, codes, scale, self.scales[None])
        else:
            acts = flat.float()
            if smooth:
                acts = acts * inverse
            act_scale = acts.abs().amax().clamp_min(1e-8) / 448
            codes = (acts / act_scale).clamp(-448, 448).to(torch.float8_e4m3fn)
            out = self.scaled_fp8(flat, codes, act_scale, self.scales)
        return out


def dit_projection_order(count):
    paths = ("ff.net.0.proj", "ff.net.2", "attn.to_v", "attn.to_out.0", "attn.to_q", "attn.to_k")
    indices = sorted(range(1, count - 1), key=lambda index: min(index, count - 1 - index), reverse=True)
    for path in paths:
        for index in indices:
            yield f"transformer_blocks.{index}.{path}"


def select_weight_bytes(projections, total, fraction):
    if not .8 < fraction < 1:
        raise ValueError("DiT weight coverage must be above 80% and below 100%")
    selected = []
    converted = 0
    for name, size in projections:
        selected.append(name)
        converted += size
        if converted >= total * fraction:
            return selected, total, converted
    raise ValueError(f"DiT has only {converted / total:.1%} eligible weight bytes at this precision")


def select_dit_weights(core, fraction):
    """Select by BF16 weight bytes after pruning, including the unconverted adapters in the denominator."""
    def projections():
        for name in dit_projection_order(len(core.transformer_blocks)):
            base = core.get_submodule(name).base_layer
            if not isinstance(base, nn.Linear) or base.weight.dtype != torch.bfloat16:
                raise ValueError("Unexpected DiT projection or LoRA layout")
            if not (base.in_features % 32 or base.out_features % 32):
                yield name, base.weight.nbytes

    return select_weight_bytes(projections(), sum(tensor.nbytes for tensor in core.parameters()), fraction)


def quantize_dit(core, precision, *, edge=2, correct=True, preserve_attention=False, use_sgl=False,
                 quantize_on=None, selected=None, retain_bf16=False, weight_group=0, activation_maxima=None,
                 smooth_alpha=.5, preserve_protected_geometry=False, outlier_columns=0, weight_cache=None,
                 attention_weight_group=0, mapped_cache=False, phase_cursor=None, phase_steps=(),
                 cache_grouped_weight=False, packed_weights=None, prefer_torch_int8=False,
                 preserve_packed_ff_activations=False, preserve_packed_attention_activations=False,
                 precise_activation_steps=(), accelerated_gemm=True, share_int8_qkv_activations=False):
    blocks = core.transformer_blocks
    if not 0 <= edge < len(blocks) // 2:
        raise ValueError("Invalid BF16 edge block count")
    paths = ("ff.net.0.proj", "ff.net.2")
    if not preserve_attention:
        paths += ("attn.to_q", "attn.to_k", "attn.to_v", "attn.to_out.0")
    eligible = {f"transformer_blocks.{index}.{path}" for index in range(edge, len(blocks) - edge)
                for path in paths}
    if selected is not None and (len(set(selected)) != len(selected) or not set(selected) <= eligible):
        raise ValueError("Invalid or duplicate DiT projection in the precision profile")
    if phase_steps and (phase_cursor is None or retain_bf16):
        raise ValueError("Streamed BF16 steps require cached timestep tables and one copy on the GPU")
    if packed_weights is not None and (set(packed_weights) != set(selected or ()) or phase_steps or retain_bf16
                                       or weight_group or attention_weight_group or activation_maxima is not None):
        raise ValueError("Packed W8A8 projections differ from the inference precision policy")
    if (preserve_packed_ff_activations or preserve_packed_attention_activations
            or precise_activation_steps) and packed_weights is None:
        raise ValueError("Packed activation protection requires channelwise weights")
    if precise_activation_steps and phase_cursor is None:
        raise ValueError("Packed precision switches require cached timestep tables")
    converted = []
    phase_blocks = {}
    for name in sorted(eligible if selected is None else selected):
        layer = core.get_submodule(name)
        base = getattr(layer, "base_layer", None)
        if not isinstance(base, nn.Linear) or base.weight.dtype != torch.bfloat16:
            raise ValueError("Unexpected DiT projection or LoRA layout")
        if base.in_features % 32 or base.out_features % 32:
            if selected is not None:
                raise ValueError(f"Unsupported projection dimensions: {name}")
            continue
        # Keep the original PEFT adapter and its BF16 residual.
        activation_max = None if activation_maxima is None else activation_maxima[name]
        group = attention_weight_group if attention_weight_group and ".attn." in name else weight_group
        cache = weight_cache.get(group) if isinstance(weight_cache, dict) else weight_cache
        packed = (packed_weights[name] if packed_weights is not None else
                  cache.load(name, base) if cache is not None else None)
        layer.base_layer = QuantizedLinear(base, precision, correct, use_sgl=use_sgl,
                                           quantize_on=quantize_on, retain_bf16=retain_bf16,
                                           weight_group=group, activation_max=activation_max,
                                           smooth_alpha=smooth_alpha,
                                           preserve_protected_geometry=preserve_protected_geometry,
                                           outlier_columns=outlier_columns, packed=packed)
        if cache is not None and packed is None:
            cache.save(name, layer.base_layer, remap=mapped_cache)
        quantized = layer.base_layer
        quantized.use_accelerated_gemm = accelerated_gemm
        quantized.use_grouped_triton = accelerated_gemm
        quantized.cache_grouped_weight = bool(cache_grouped_weight and group)
        quantized.prefer_torch_int8 = prefer_torch_int8
        quantized.precise_activation_steps = precise_activation_steps
        quantized.cache_restored_weight = bool(precise_activation_steps or
                                               (preserve_packed_ff_activations and ".ff." in name) or
                                               (preserve_packed_attention_activations and ".attn." in name))
        if precise_activation_steps:
            quantized.phase_cursor = phase_cursor
        if phase_steps:
            quantized.phase_source = base.weight.detach()
            quantized.phase_cursor = phase_cursor
            quantized.phase_steps = phase_steps
        if phase_steps or quantized.cache_grouped_weight or quantized.cache_restored_weight:
            phase_blocks.setdefault(int(name.split(".")[1]), []).append(quantized)
        converted.append(name)
    if not converted:
        raise ValueError("No eligible DiT layers")
    if share_int8_qkv_activations and precision == "int8" and accelerated_gemm:
        for block in blocks:
            attention = block.attn
            projections = [getattr(getattr(attention, name), "base_layer", None)
                           for name in ("to_q", "to_k", "to_v")]
            eligible_qkv = [layer for layer in projections if isinstance(layer, QuantizedLinear)
                            and not layer.weight_group and layer.input_inverse is None]
            if len(eligible_qkv) < 2 or len({layer.in_features for layer in eligible_qkv}) != 1:
                continue
            shared = Int8AttentionActivations()
            attention.register_forward_pre_hook(shared.begin)
            attention.register_forward_hook(shared.end, always_call=True)
            for layer in eligible_qkv:
                layer.int8_attention_activations = shared
    for index, layers in phase_blocks.items():
        def release_phase_weights(module, inputs, output, layers=layers):
            for layer in layers:
                layer.phase_weight = None

        blocks[index].register_forward_hook(release_phase_weights, always_call=True)
    core._streamed_bf16_scratch = max((sum(layer.in_features * layer.out_features * layer._dtype.element_size()
                                           for layer in layers)
                                       for layers in phase_blocks.values()), default=0)
    return converted


def capture_dit_activations(core, projections):
    maxima = {}

    def observe(name):
        def record(module, args):
            (value,) = args
            value = value.detach().reshape(-1, value.shape[-1])
            stride = max(1, (len(value) + 511) // 512)
            current = value[::stride].float().abs().amax(0)
            if name in maxima:
                current = torch.maximum(maxima[name], current)
            maxima[name] = current
        return record

    for name in projections:
        layer = core.get_submodule(name)
        base = layer.get_base_layer()
        if not isinstance(base, nn.Linear) or base.weight.dtype != torch.bfloat16:
            raise ValueError(f"Activation calibration expects a BF16 projection: {name}")
        base.register_forward_pre_hook(observe(name))
    return maxima


def protect_ff_rows(core, tags, cursor, *, bf16_steps=(), audio_steps=None):
    """Route audio/text FFN rows and selected Euler steps through BF16."""
    from diffusers.modular_pipelines.minimax_h3.packing import MINIMAX_H3_AUDIO_TAG, MINIMAX_H3_VIDEO_TAG

    protected = tags != MINIMAX_H3_VIDEO_TAG if audio_steps is None else tags == MINIMAX_H3_AUDIO_TAG
    partitions = {}

    def install(block, layers):
        original_block, original_ff = block.forward, block.ff.forward
        offset = 0

        def forward_block(*args, **kwargs):
            nonlocal offset
            offset = 0
            for layer in layers:
                layer.use_bf16 = cursor.step in bf16_steps
                layer.rows = None
            return original_block(*args, **kwargs)

        def forward_ff(value):
            nonlocal offset
            if layers[0].use_bf16 or (audio_steps is not None and cursor.step not in audio_steps):
                return original_ff(value)
            length = value.shape[1]
            key = value.device, offset, length
            if key not in partitions:
                mask = protected[offset:offset+length].to(value.device)
                if mask.numel() != length:
                    raise ValueError("The packed audio mask does not cover the FFN input")
                keep = mask.nonzero(as_tuple=True)[0]
                partitions[key] = (keep, (~mask).nonzero(as_tuple=True)[0]) if keep.numel() else None
            offset += length
            for layer in layers:
                layer.rows = partitions[key]
            return original_ff(value)

        block.forward, block.ff.forward = forward_block, forward_ff

    for block in core.transformer_blocks:
        layers = [layer for layer in block.ff.modules() if isinstance(layer, QuantizedLinear)]
        if layers:
            install(block, layers)


def protect_packed_attention_rows(core, tags, cursor=None, *, audio_steps=None):
    from diffusers.modular_pipelines.minimax_h3.packing import MINIMAX_H3_AUDIO_TAG, MINIMAX_H3_VIDEO_TAG

    mask = tags != MINIMAX_H3_VIDEO_TAG if audio_steps is None else tags == MINIMAX_H3_AUDIO_TAG
    protected = mask.nonzero(as_tuple=True)[0]
    if not protected.numel():
        return
    rows = protected, (~mask).nonzero(as_tuple=True)[0]
    for block in core.transformer_blocks:
        layers = [layer for layer in block.attn.modules() if isinstance(layer, QuantizedLinear)]
        for layer in layers:
            layer.replace_protected_rows = True
            if audio_steps is None:
                layer.rows = rows
        if layers and audio_steps is not None:
            def choose_rows(module, inputs, layers=layers):
                selected = rows if cursor.step in audio_steps else None
                for layer in layers:
                    layer.rows = selected

            block.attn.register_forward_pre_hook(choose_rows)


def nvfp4_output_rows(reference, approximation, fraction, *, errors=None, tiles=None):
    """Select aligned projection rows using calibration errors or a saved partition."""
    tile = 128
    rows = reference.shape[0]
    groups = rows // tile
    if rows % tile or groups < 2:
        raise ValueError("Mixed NVFP4 output requires at least two complete output tiles")
    keep = min(groups - 1, max(1, round(fraction * groups)))
    if tiles is None:
        if errors is None:
            errors = (reference.float() - approximation.float()).square().reshape(groups, tile, -1).sum((1, 2))
        elif (not isinstance(errors, torch.Tensor) or errors.shape != (groups,)
              or not bool(errors.isfinite().all())):
            raise ValueError("NVFP4 calibration scores differ from the output tiles")
        tiles = errors.argsort(stable=True)[:keep]
    elif (not isinstance(tiles, torch.Tensor) or tiles.dtype != torch.int64 or tiles.shape != (keep,)
          or tiles.unique().numel() != keep
          or not bool(((tiles >= 0) & (tiles < groups)).all())):
        raise ValueError("NVFP4 calibration has an invalid output partition")
    selected = torch.zeros(groups, device=reference.device, dtype=torch.bool)
    selected[tiles.to(reference.device)] = True
    selected = selected.repeat_interleave(tile)
    return selected.nonzero().flatten(), (~selected).nonzero().flatten()


def retain_nvfp4_input_tiles(reference, approximation, rows, tiles):
    """Restore protected input columns in the selected emulated output rows."""
    width = reference.shape[1]
    tile = 128
    if (width % tile or not isinstance(tiles, torch.Tensor) or tiles.dtype != torch.int64
            or tiles.ndim != 1 or not 0 < tiles.numel() < width // tile
            or tiles.unique().numel() != tiles.numel()
            or not bool(((tiles >= 0) & (tiles < width // tile)).all())):
        raise ValueError("NVFP4 calibration has an invalid input tile partition")
    tiles = tiles.to(reference.device)
    columns = (tiles[:, None] * tile + torch.arange(tile, device=reference.device)).flatten()
    approximation[rows[:, None], columns[None, :]] = reference[rows[:, None], columns[None, :]]
    return columns.numel()


def native_nvfp4_linear(linear):
    from torchao.quantization import quantize_
    from torchao.prototype.mx_formats import NVFP4DynamicActivationNVFP4WeightConfig
    from torchao.prototype.mx_formats.nvfp4_tensor import NVFP4Tensor

    from .hardware import tile_nvfp4_rows

    packed = nn.Sequential(linear)
    quantize_(packed, NVFP4DynamicActivationNVFP4WeightConfig())
    result = packed[0]
    if not isinstance(result.weight, NVFP4Tensor):
        raise RuntimeError("Native NVFP4 did not convert the selected projection")
    tile_nvfp4_rows(result)
    return result


class MixedNVFP4Output(nn.Module):
    def __init__(self, linear, low_rows, high_rows):
        super().__init__()

        def branch(rows):
            part = nn.Linear(linear.in_features, rows.numel(), bias=linear.bias is not None, device="meta")
            part.weight = nn.Parameter(linear.weight.index_select(0, rows), requires_grad=False)
            if linear.bias is not None:
                part.bias = nn.Parameter(linear.bias.index_select(0, rows), requires_grad=False)
            return part

        self.low = native_nvfp4_linear(branch(low_rows))
        self.high = branch(high_rows)
        self.register_buffer("restore", torch.cat((low_rows, high_rows)).argsort(), persistent=False)

    def forward(self, value):
        if hasattr(self, "_nvfp4_correction_left"):
            low = native_corrected_projection_rows(
                value, self.low.weight, self.low.bias, self._nvfp4_correction_left, self._nvfp4_correction_right,
            )
        else:
            low = self.low(value)
        return torch.cat((low, self.high(value)), dim=-1).index_select(-1, self.restore)


def refined_fp4_activations(inputs):
    first = eager_nvfp4(inputs)
    return first + eager_nvfp4(inputs - first)


def corrected_projection_rows(value, weight, bias, left, right, *, emulate_refinement=False, weight_residual=None):
    """Apply the residual to wide accumulation before storing the projected rows in BF16."""
    inputs = value.float()
    if weight_residual is not None:
        first = eager_nvfp4(inputs)
        projected_input = first + eager_nvfp4(inputs - first)
    else:
        projected_input = refined_fp4_activations(inputs) if emulate_refinement else inputs
    combined = torch.nn.functional.linear(projected_input, weight, bias)
    if weight_residual is not None:
        combined.add_(torch.nn.functional.linear(first, weight_residual))
    correction = torch.nn.functional.linear(torch.nn.functional.linear(inputs, left), right)
    return (combined + correction).to(value.dtype)


def native_corrected_projection_rows(value, weight, bias, left, right):
    from torchao.prototype.mx_formats.nvfp4_tensor import NVFP4Tensor, per_tensor_amax_to_scale

    inputs = value.float().reshape(-1, value.shape[-1]).contiguous()
    rows = inputs.shape[0]
    if padding := (-rows) % 128:
        inputs = torch.nn.functional.pad(inputs, (0, 0, 0, padding))
    policy = weight.act_quant_kwargs
    if policy is None or policy.block_size != 16:
        raise ValueError("Activation refinement requires a native dynamic NVFP4 projection")

    def quantize(values):
        scale = (per_tensor_amax_to_scale(values.abs().amax().clamp_min(1e-8))
                 if policy.use_dynamic_per_tensor_scale else weight.act_per_tensor_scale)
        return NVFP4Tensor.to_nvfp4(values, block_size=16, per_tensor_scale=scale,
                                    is_swizzled_scales=policy.is_swizzled_scales,
                                    use_triton_kernel=policy.use_triton_kernel)

    first = quantize(inputs)
    remainder = inputs - first.dequantize(torch.float32)
    transposed = weight.t()
    restored = torch.mm(first, transposed) + torch.mm(quantize(remainder), transposed)
    correction = torch.nn.functional.linear(torch.nn.functional.linear(inputs, left), right)
    output = restored + correction
    if bias is not None:
        output = output + bias.float()
    return output[:rows].to(value.dtype).reshape(*value.shape[:-1], -1)


def install_projection_correction(layer, factors, input_features, output_features, device, *, rows=None,
                                  weight_residual=None):
    left, right = factors["left"], factors["right"]
    selected = factors.get("method") == "weighted-svd"
    emulate_refinement = bool(factors.get("emulate_refinement", False))
    if selected and (rows is None or type(layer) not in (nn.Linear, MixedNVFP4Output)):
        raise ValueError("Weighted residuals require a projection with selected NVFP4 rows")
    if emulate_refinement and (not selected or type(layer) is not nn.Linear):
        raise ValueError("Simulated activation refinement requires an emulated NVFP4 projection")
    if weight_residual is not None and not emulate_refinement:
        raise ValueError("The NVFP4 weight residual requires simulated activation refinement")
    correction_outputs = rows.numel() if selected else output_features
    if (left.ndim != 2 or right.ndim != 2 or not left.shape[0]
            or left.shape[1] != input_features or right.shape != (correction_outputs, left.shape[0])
            or not left.isfinite().all().item() or not right.isfinite().all().item()):
        raise ValueError("Projection correction factors differ from the text encoder")
    layer.register_buffer("_nvfp4_correction_left", left.to(device, torch.float32), persistent=False)
    layer.register_buffer("_nvfp4_correction_right", right.to(device, torch.float32), persistent=False)
    if selected and isinstance(layer, MixedNVFP4Output):
        return

    if selected:
        layer.register_buffer("_nvfp4_selected_rows", rows, persistent=False)
        layer.register_buffer("_nvfp4_selected_weight", layer.weight.index_select(0, rows).float(),
                              persistent=False)
        bias = None if layer.bias is None else layer.bias.index_select(0, rows).float()
        layer.register_buffer("_nvfp4_selected_bias", bias, persistent=False)
        layer.register_buffer("_nvfp4_weight_residual", weight_residual, persistent=False)

    def correct(module, args, output):
        (value,) = args
        if selected:
            updated = corrected_projection_rows(
                value, module._nvfp4_selected_weight, module._nvfp4_selected_bias,
                module._nvfp4_correction_left, module._nvfp4_correction_right,
                emulate_refinement=emulate_refinement,
                weight_residual=module._nvfp4_weight_residual,
            )
            return output.index_copy_(-1, module._nvfp4_selected_rows, updated)
        update = torch.nn.functional.linear(value.float(), module._nvfp4_correction_left)
        update = torch.nn.functional.linear(update, module._nvfp4_correction_right)
        return (output.float() + update).to(output.dtype)

    layer.register_forward_hook(correct)


@contextmanager
def nvfp4_conditioner(tdm, *, native=True, preserve_attention=False, selected=None, fit_scales=False,
                      residual=False, output_fraction=1.0, projection_correction=None, correction_key=None):
    """Replace eligible language projections when the H3 encoder enters inference."""
    if native and torch.cuda.get_device_capability()[0] < 10:
        raise RuntimeError("Native NVFP4 requires a compatible Blackwell-or-newer runtime")
    if native and (fit_scales or residual):
        raise ValueError("This NVFP4 weight reconstruction requires the emulation path")
    if not 0 < output_fraction <= 1 or (output_fraction < 1 and not preserve_attention):
        raise ValueError("A partial NVFP4 projection must preserve attention")
    original = tdm.conditioning_layer
    selected = None if selected is None else tuple(selected)
    if selected is not None and (not selected or len(set(selected)) != len(selected)):
        raise ValueError("Invalid or duplicate text projection in the precision profile")
    converted = {"layers": 0, "projections": []}

    @contextmanager
    def apply(model):
        # Conditioning placement has already run before this hook is entered.
        with original(model):
            language = model.language_model
            previous = getattr(language, "_drama_quantized_projections", None)
            policy = native, preserve_attention, selected, fit_scales, residual, output_fraction, correction_key
            if previous is not None:
                if previous[0] != policy:
                    raise ValueError("Cannot change the quantization of a resident encoder")
                converted.update(previous[1])
                yield
                return

            def eligible(layer, name):
                return ((not preserve_attention or ".mlp." in name)
                        and (selected is None or name in selected)
                        and isinstance(layer, nn.Linear) and layer.weight.is_cuda
                        and layer.in_features % 32 == 0 and layer.out_features % 32 == 0)
            projections = [name for name, layer in language.named_modules() if eligible(layer, name)]
            if not projections or (selected is not None and set(projections) != set(selected)):
                raise ValueError("Requested NVFP4 projections are unavailable")
            if projection_correction is not None and set(projection_correction) != set(projections):
                raise ValueError("Projection correction covers a different set of text projections")
            channels = {}
            for name in projections:
                layer = language.get_submodule(name)
                factors = projection_correction[name] if projection_correction is not None else None
                input_tiles = None if factors is None else factors.get("input_tiles")
                if input_tiles is not None and (native or output_fraction == 1):
                    raise ValueError("Protected NVFP4 input tiles require partial emulated output rows")
                weight = layer.weight
                candidate = layer
                count = layer.out_features
                retained_columns = 0
                correction_rows = None
                weight_residual = None
                if (factors is not None and factors.get("emulate_weight_residual")
                        and (native or output_fraction == 1 or input_tiles is not None)):
                    raise ValueError("A second NVFP4 weight component requires partial emulated output rows")
                if native and output_fraction == 1:
                    candidate = native_nvfp4_linear(layer)
                else:
                    approximation = emulated_nvfp4(weight, fit_scales=fit_scales)
                    if residual:
                        correction = emulated_nvfp4(weight.float() - approximation.float(), fit_scales=fit_scales)
                        approximation = (approximation.float() + correction).to(weight.dtype)
                    if output_fraction == 1:
                        weight.copy_(approximation)
                    else:
                        low, high = nvfp4_output_rows(weight, approximation, output_fraction,
                                                      tiles=None if factors is None else factors.get("tiles"))
                        correction_rows = low
                        if native:
                            candidate = MixedNVFP4Output(layer, low, high)
                        else:
                            if input_tiles is not None:
                                retained_columns = retain_nvfp4_input_tiles(weight, approximation, low, input_tiles)
                            selected_weight = approximation.index_select(0, low)
                            if factors is not None and factors.get("emulate_weight_residual"):
                                delta = weight.index_select(0, low).float() - selected_weight.float()
                                weight_residual = emulated_nvfp4(delta)
                            weight.index_copy_(0, low, selected_weight)
                        count = low.numel()
                channels[name] = {"nvfp4": count, "total": layer.out_features}
                if weight_residual is not None:
                    channels[name]["weight_residual_nvfp4"] = True
                if retained_columns:
                    channels[name].update(bf16_input_columns=retained_columns, total_input_columns=layer.in_features)
                if candidate is not layer:
                    language.set_submodule(name, candidate)
                if factors is not None:
                    install_projection_correction(candidate, factors, layer.in_features,
                                                  layer.out_features, weight.device, rows=correction_rows,
                                                  weight_residual=weight_residual)
            converted.update(layers=len(projections), projections=projections, output_channels=channels)
            language._drama_quantized_projections = (policy, converted.copy())
            yield

    apply.bf16_scope = original
    tdm.conditioning_layer = apply
    try:
        yield converted
    finally:
        tdm.conditioning_layer = original


@contextmanager
def paired_nvfp4_conditioner(tdm, factors, fraction, *, native=False):
    """Keep the BF16 forward intact and also capture corrected rows from its final MLP."""
    from diffusers.modular_pipelines.minimax_h3.encoders import MINIMAX_H3_TEXT_ENCODER_LAYER

    if (not 0 < fraction < 1 or factors.get("method") != "weighted-svd"
            or factors.get("tiles") is None or factors.get("input_tiles") is not None
            or (native and (factors.get("emulate_refinement") or factors.get("emulate_weight_residual")))):
        raise ValueError("Paired conditioning requires a calibrated final-layer output partition")
    original = tdm.conditioning_layer
    capture = {}

    @contextmanager
    def apply(model):
        with original(model):
            block = model.language_model.layers[MINIMAX_H3_TEXT_ENCODER_LAYER - 1]
            projection = block.mlp.down_proj
            weight = projection.weight
            if type(projection) is not nn.Linear or weight.dtype != torch.bfloat16 or not weight.is_cuda:
                raise ValueError("Paired conditioning requires an unmodified CUDA BF16 projection")
            rows, _ = nvfp4_output_rows(weight, None, fraction, tiles=factors["tiles"])
            left, right = factors["left"], factors["right"]
            if (left.ndim != 2 or right.ndim != 2 or not left.shape[0]
                    or left.shape[1] != projection.in_features or right.shape != (rows.numel(), left.shape[0])
                    or not bool(left.isfinite().all() and right.isfinite().all())):
                raise ValueError("Paired conditioning factors differ from the final projection")
            left, right = (factor.to(weight.device, torch.float32) for factor in (left, right))
            selected = weight.index_select(0, rows)
            bias = None if projection.bias is None else projection.bias.index_select(0, rows)
            weight_residual = None
            if native:
                low = nn.Linear(projection.in_features, rows.numel(), bias=bias is not None, device="meta")
                low.weight = nn.Parameter(selected, requires_grad=False)
                if bias is not None:
                    low.bias = nn.Parameter(bias, requires_grad=False)
                low = native_nvfp4_linear(low)
            else:
                minimum, maximum = torch.aminmax(weight)
                scale = torch.maximum(-minimum.float(), maximum.float()).clamp_min_(1e-8) / (448 * 6)
                approximation = eager_nvfp4(selected, tensor_scale=scale).float()
                if factors.get("emulate_weight_residual"):
                    if not factors.get("emulate_refinement"):
                        raise ValueError("The NVFP4 weight residual requires activation refinement")
                    weight_residual = emulated_nvfp4(selected.float() - approximation)
                bias = None if bias is None else bias.float()
            capture.clear()
            capture.update(rows=rows.cpu(), calls=0)
            shortcut = None

            def save_shortcut(_module, args):
                nonlocal shortcut
                shortcut = args[0].index_select(-1, rows)

            def save_alternate(_module, args, _output):
                nonlocal shortcut
                if shortcut is None or capture["calls"]:
                    raise RuntimeError("Could not pair the final MLP with its BF16 residual")
                (value,) = args
                if native:
                    updated = native_corrected_projection_rows(value, low.weight, low.bias, left, right)
                else:
                    updated = corrected_projection_rows(
                        value, approximation, bias, left, right,
                        emulate_refinement=factors.get("emulate_refinement", False),
                        weight_residual=weight_residual,
                    )
                capture.update(alternate=(shortcut + updated).cpu(), calls=1)
                shortcut = None

            norm_hook = block.post_attention_layernorm.register_forward_pre_hook(save_shortcut)
            projection_hook = projection.register_forward_hook(save_alternate)
            try:
                yield
            finally:
                projection_hook.remove()
                norm_hook.remove()

    tdm.conditioning_layer = apply
    try:
        yield capture
    finally:
        tdm.conditioning_layer = original


def paired_nvfp4_embeddings(bf16, capture, *, keep=None):
    if capture.get("calls") != 1:
        raise ValueError("Paired conditioning needs one fresh encoder forward")
    alternate = capture["alternate"]
    if keep is not None:
        alternate = alternate[:, keep]
    if alternate.shape[:-1] != bf16.shape[:-1] or alternate.dtype != bf16.dtype:
        raise ValueError("Paired NVFP4 rows differ from the H3 conditioning layout")
    return bf16.index_copy(-1, capture["rows"], alternate)


@contextmanager
def cache_paired_nvfp4_conditioning(tdm, capture):
    """Write both branches in the same H3 cache transaction."""
    original_encode, original_save = tdm.encode_conditioning, tdm.save_cache
    key = "paired_nvfp4"
    result = {}

    def save(value, path):
        tensors = value["tensors"]
        if key not in tensors:
            if capture.get("calls") != 1:
                raise ValueError("The paired conditioner did not reach the final language projection")
            tensors[key] = dict(capture)
        return original_save(value, path)

    def encode(*args, **kwargs):
        capture.clear()
        tdm.save_cache = save
        try:
            tensors, receipt = original_encode(*args, **kwargs)
        finally:
            tdm.save_cache = original_save
        pair = tensors.pop(key, None)
        if pair is None:
            raise ValueError("The text conditioning cache is missing its NVFP4 branch")
        result.update(embeddings=paired_nvfp4_embeddings(tensors["prompt_embeds"], pair),
                      rows=pair["rows"].numel(), width=tensors["prompt_embeds"].shape[-1])
        return tensors, receipt

    tdm.encode_conditioning = encode
    try:
        yield result
    finally:
        tdm.encode_conditioning = original_encode


def eager_nvfp4(tensor, *, fit_scales=False, tensor_scale=None):
    # E2M1 values, 16-value blocks with E4M3 scales and a global FP32 scale.
    values = tensor.float().reshape(-1, 16)
    if tensor_scale is None:
        tensor_scale = values.abs().amax().clamp_min(1e-8) / (448 * 6)
    levels = torch.tensor((0, .5, 1, 1.5, 2, 3, 4, 6), device=values.device, dtype=torch.float32)
    cuts = (levels[:-1] + levels[1:]) * .5

    def reconstruct(group, scale):
        scale = scale.clamp_max(448).to(torch.float8_e4m3fn).float() * tensor_scale
        magnitude = group.abs() / scale.clamp_min(1e-8)
        index = torch.bucketize(magnitude, cuts)
        tie = (index < len(cuts)) & (magnitude == cuts[index.clamp_max(len(cuts)-1)]) & (index % 2 == 1)
        rounded = levels[index + tie.to(index.dtype)]
        return (rounded * group.sign() * scale).to(tensor.dtype)

    if not fit_scales:
        scales = values.abs().amax(-1, keepdim=True) / (tensor_scale * 6)
        return reconstruct(values, scales).reshape_as(tensor)

    # Search representable E4M3 scales for each group. The usual absmax
    # scale stays in the candidate set, so weight MSE can only decrease.
    result = torch.empty_like(tensor, memory_format=torch.contiguous_format).view(-1, 16)
    for start in range(0, len(values), 131072):
        group = values[start:start + 131072]
        scale = group.abs().amax(-1, keepdim=True) / (tensor_scale * 6)
        best = reconstruct(group, scale)
        error = (best.float() - group).square().sum(-1, keepdim=True)
        for ratio in (.75, .875, .9375, 1.0625, 1.125):
            proposed = reconstruct(group, scale * ratio)
            mse = (proposed.float() - group).square().sum(-1, keepdim=True)
            best = torch.where(mse < error, proposed, best)
            error = torch.minimum(error, mse)
        result[start:start + len(group)].copy_(best)
    return result.reshape_as(tensor)


@triton.jit
def _reconstruct_nvfp4(X, SCALES, OUT, COUNT: tl.constexpr, GROUPS: tl.constexpr):
    groups = tl.program_id(0) * GROUPS + tl.arange(0, GROUPS)
    offsets = groups[:, None] * 16 + tl.arange(0, 16)[None, :]
    value = tl.load(X + offsets, offsets < COUNT, other=0).to(tl.float32)
    block_scale = tl.load(SCALES + groups, groups < COUNT // 16, other=0.)
    magnitude = tl.div_rn(tl.abs(value), tl.maximum(block_scale[:, None], 1.e-8))
    # E2M1 breakpoints alternate which side has the even encoding.
    rounded = tl.where(magnitude > .25, .5, 0.)
    rounded = tl.where(magnitude >= .75, 1., rounded)
    rounded = tl.where(magnitude > 1.25, 1.5, rounded)
    rounded = tl.where(magnitude >= 1.75, 2., rounded)
    rounded = tl.where(magnitude > 2.5, 3., rounded)
    rounded = tl.where(magnitude >= 3.5, 4., rounded)
    rounded = tl.where(magnitude > 5., 6., rounded)
    magnitude = rounded * block_scale[:, None]
    bits = magnitude.to(tl.uint32, bitcast=True) | tl.where(value < 0., 0x80000000, 0).to(tl.uint32)
    tl.store(OUT + offsets, bits.to(tl.float32, bitcast=True), offsets < COUNT)


def fused_nvfp4_reconstruction(tensor):
    """Reconstruct an E2M1 weight without full-size FP32 workspaces."""
    if not tensor.is_cuda or not tensor.is_contiguous() or not tensor.numel() or tensor.numel() % 16:
        raise ValueError("Fused NVFP4 reconstruction needs contiguous CUDA groups of 16")
    count = tensor.numel()
    absmax = tensor.reshape(-1, 16).abs().amax(dim=1).float()
    tensor_scale = absmax.amax().clamp_min_(1e-8).div_(448 * 6)
    scales = (absmax / (tensor_scale * 6)).clamp_max_(448).to(torch.float8_e4m3fn).float() * tensor_scale
    output = torch.empty_like(tensor)
    _reconstruct_nvfp4[(triton.cdiv(count, 16 * 64),)](tensor, scales, output, count, 64, enable_fp_fusion=False)
    return output


@lru_cache(maxsize=None)
def nvfp4_reconstruction_supported(device):
    if torch.cuda.get_device_capability(device) < (8, 9):
        return False
    try:
        generator = torch.Generator(device=device).manual_seed(901)
        value = torch.randn((65, 16), dtype=torch.bfloat16, device=device, generator=generator)
        value[0] = torch.tensor([.25, -.25, .75, -.75, 1.25, -1.25, 1.75, -1.75,
                                2.5, -2.5, 3.5, -3.5, 5., -5., 6., -6.], device=device)
        value[1].zero_()
        reference = eager_nvfp4(value)
        candidate = fused_nvfp4_reconstruction(value)
        return torch.equal(reference.view(torch.uint8), candidate.view(torch.uint8))
    except torch.cuda.OutOfMemoryError:
        raise
    except (triton.CompilationError, RuntimeError, NotImplementedError):
        return False


def emulated_nvfp4(tensor, *, fit_scales=False):
    if (not fit_scales and tensor.is_cuda and tensor.dtype == torch.bfloat16 and tensor.is_contiguous()
            and tensor.numel() and tensor.numel() % 16 == 0 and nvfp4_reconstruction_supported(tensor.device)):
        try:
            return fused_nvfp4_reconstruction(tensor)
        except triton.CompilationError:
            pass
    return eager_nvfp4(tensor, fit_scales=fit_scales)
