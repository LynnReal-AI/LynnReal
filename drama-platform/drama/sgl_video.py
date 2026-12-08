"""SGLang GPU kernels for the original H3 sampler and checkpoint."""
from functools import lru_cache

import torch


@lru_cache(maxsize=1)
def kernels():
    try:
        import sgl_kernel
    except (ImportError, OSError, RuntimeError):
        return None, None
    try:
        from sgl_kernel import flash_attn
    except (ImportError, OSError, RuntimeError):
        return sgl_kernel, None
    return sgl_kernel, flash_attn


def eager_fp8_operand(value):
    scale = value.abs().amax(dim=(1, 3), keepdim=True).float().clamp_min(1e-8) / 448
    return (value.float() / scale).clamp_(-448, 448).to(torch.float8_e4m3fn), scale[:, 0, :, 0]


def _flash(flash, q, k, v, lengths, scale=None, *, fp8_operand=None):
    descaling = {}
    if fp8_operand is not None:
        operands = []
        for key, value in (("q", q), ("k", k), ("v", v)):
            codes, factor = fp8_operand(value)
            operands.append(codes)
            descaling[f"{key}_descale"] = factor
        packed = [value.flatten(0, 1) for value in operands]
    else:
        packed = [value.flatten(0, 1) for value in (q, k, v)]
    return flash.flash_attn_varlen_func(*packed, lengths, lengths, q.shape[1], k.shape[1],
                                      softmax_scale=scale, **descaling).view_as(q)


def install_attention(tdm, backend, device, tokens, heads, *, precision="bf16", protected_rows=None,
                      modules=None):
    from solarwm.backends.minimax_h3 import model as solar_model

    if precision not in {"bf16", "fp8", "int8", "int8-fp16-v"}:
        raise ValueError("Unknown attention precision")
    if precision != "bf16" and tokens < 16384:
        return None
    if protected_rows is not None and (precision == "bf16" or protected_rows.shape != (tokens,)):
        raise ValueError("Query protection requires low-precision attention and an aligned token mask")
    protected = protected_rows.to(device).nonzero().flatten() if protected_rows is not None else None
    if protected is not None and protected.numel() == tokens:
        return None
    reference = tdm.h3.dispatch_attention_fn
    cache = {}

    def lengths(q):
        key = q.shape[:2]
        if key not in cache:
            batch, sequence = key
            cache[key] = torch.arange(batch + 1, dtype=torch.int32, device=q.device) * sequence
        return cache[key]

    if precision in {"int8", "int8-fp16-v"}:
        options = {}
        try:
            if precision == "int8":
                from sageattention import sageattn as sage_kernel
            else:
                from sageattention import sageattn_qk_int8_pv_fp16_cuda as sage_kernel

                options = {"qk_quant_gran": "per_thread", "pv_accum_dtype": "fp32"}
        except (ImportError, OSError, RuntimeError):
            print(f"Attention {precision}: compatible SageAttention kernel unavailable", flush=True)
            return None

        def candidate(q, k, v, scale=None):
            return sage_kernel(q, k, v, tensor_layout="NHD", sm_scale=scale, **options)

        implementation = "sageattention_int8_qk" if precision == "int8" else "sageattention_int8_qk_fp16_v_fp32_accum"
    else:
        _, flash = kernels()
        supported = getattr(flash, "is_fa3_supported", None)
        if supported is None or not supported(device):
            return None

        operand = None
        if precision == "fp8":
            from triton import CompilationError

            from .kernels import fp8_attention_operand

            operand = eager_fp8_operand
            try:
                generator = torch.Generator(device=device).manual_seed(319)
                probe = torch.randn((2, 513, 4, 128), dtype=torch.bfloat16, device=device, generator=generator)
                eager_codes, eager_scale = eager_fp8_operand(probe)
                codes, scales = fp8_attention_operand(probe)
                if torch.equal(codes.view(torch.uint8), eager_codes.view(torch.uint8)) and torch.equal(scales, eager_scale):
                    def operand(value):
                        return fp8_attention_operand(value) if value.is_contiguous() else eager_fp8_operand(value)
            except (CompilationError, RuntimeError, ValueError, NotImplementedError):
                pass

        def candidate(q, k, v, scale=None):
            return _flash(flash, q, k, v, lengths(q), scale, fp8_operand=operand)

        implementation = "sglang_fa3_fp8" if precision == "fp8" else "sglang_fa3"

    def keep_queries(q, k, v, selected, scale, output):
        expected = reference(q.index_select(1, selected), k, v, backend=backend, scale=scale)
        return output.index_copy_(1, selected, expected)

    try:
        generator = torch.Generator(device=device).manual_seed(222)
        for sequence in (256, 777, 2050):
            q, k, v = (torch.randn((1, sequence, 4, 128), dtype=torch.bfloat16, device=device,
                                   generator=generator) for _ in range(3))
            expected = reference(q, k, v, backend=backend)
            actual = candidate(q, k, v)
            if precision != "bf16":
                error = (actual.float() - expected.float()).norm() / expected.float().norm().clamp_min(1e-8)
                if not float(error) < .08:
                    print(f"Attention {precision}: {sequence} tokens, relative error {float(error):.4g}", flush=True)
                    return None
            elif not torch.equal(actual, expected):
                return None
        sequence = min(tokens, 8192 if precision == "bf16" else 32768)
        q, k, v = (torch.randn((1, sequence, heads, 128), dtype=torch.bfloat16, device=device,
                               generator=generator) for _ in range(3))

        def elapsed(call):
            call()
            begin, end = torch.cuda.Event(enable_timing=True), torch.cuda.Event(enable_timing=True)
            begin.record()
            for _ in range(3):
                call()
            end.record()
            end.synchronize()
            return begin.elapsed_time(end)

        selected = None
        if protected is not None and protected.numel():
            count = max(1, round(protected.numel() / tokens * sequence))
            selected = torch.arange(count, device=device)

        def trial():
            output = candidate(q, k, v)
            return keep_queries(q, k, v, selected, None, output) if selected is not None else output

        trial_ms = elapsed(trial) / 3
        reference_ms = elapsed(lambda: reference(q, k, v, backend=backend)) / 3
        if precision != "bf16":
            print(f"Attention {precision}: {sequence} tokens, candidate {trial_ms:.2f} ms, BF16 {reference_ms:.2f} ms",
                  flush=True)
        if trial_ms >= .97 * reference_ms:
            return None
    except (AssertionError, RuntimeError, ValueError, TypeError, NotImplementedError) as exc:
        if precision != "bf16":
            print(f"Attention {precision}: kernel probe failed ({type(exc).__name__})", flush=True)
        return None

    active = modules is None

    def restrict(original):
        def forward(*args, **kwargs):
            nonlocal active
            previous, active = active, True
            try:
                return original(*args, **kwargs)
            finally:
                active = previous

        return forward

    if modules is not None:
        for module in modules:
            module.forward = restrict(module.forward)

    def dispatch(q, k, v, **kwargs):
        if (active and q.ndim == 4 and q.dtype == k.dtype == v.dtype == torch.bfloat16 and q.is_cuda
                and q.shape == k.shape == v.shape and q.shape[-1] == 128
                and kwargs.get("attn_mask") is None and not kwargs.get("is_causal")
                and not kwargs.get("dropout_p") and kwargs.get("parallel_config") is None):
            if precision != "bf16" and q.shape[1] < 16384:
                return reference(q, k, v, **kwargs)
            if protected is not None and q.shape[1:3] != (tokens, heads):
                return reference(q, k, v, **kwargs)
            scale = kwargs.get("scale")
            output = candidate(q, k, v, scale)
            if protected is not None and protected.numel():
                return keep_queries(q, k, v, protected, scale, output)
            return output
        return reference(q, k, v, **kwargs)

    tdm.h3.dispatch_attention_fn = solar_model.dispatch_attention_fn = dispatch
    return implementation + "_bf16_protected_queries" if protected is not None and protected.numel() else implementation


def pointwise(tdm, device):
    native, _ = kernels()
    if native is None:
        return tdm.pointwise_fused, False
    reference = tdm.pointwise_fused
    generator = torch.Generator(device=device).manual_seed(293)
    values = torch.randn((128, 2048), device=device, dtype=torch.bfloat16, generator=generator)
    try:
        up, gate = values.chunk(2, dim=-1)
        expected = up * torch.nn.functional.silu(gate)
        if not torch.equal(expected, native.silu_and_mul(torch.cat((gate, up), dim=-1))):
            return reference, False
    except (RuntimeError, ValueError, TypeError, NotImplementedError):
        return reference, False

    def run(operation, *args):
        if operation == "swiglu" and len(args) == 1:
            shape = args[0].shape
            up, gate = args[0].reshape(-1, shape[-1]).chunk(2, dim=-1)
            output = native.silu_and_mul(torch.cat((gate, up), dim=-1))
            return output.reshape(*shape[:-1], shape[-1] // 2)
        return reference(operation, *args)

    return run, True
