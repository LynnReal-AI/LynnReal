"""Compile and exercise the available video operators on each assigned CUDA device."""

import json


def device_policy(report, capability):
    if report is None:
        return None
    matching = [row for row in report.get("devices", ()) if tuple(row["capability"]) == capability]
    return {key: bool(matching) and all(row.get(key, False) for row in matching)
            for key in ("triton", "sgl", "int8", "fp8")}


def probe():
    import torch

    from .hardware import gpu_family
    from .kernels import select_euler
    from .quantization import QuantizedLinear

    devices = []
    for index in range(torch.cuda.device_count()):
        device = torch.device("cuda", index)
        with torch.cuda.device(device), torch.inference_mode():
            capability = torch.cuda.get_device_capability(device)
            try:
                triton_ready = select_euler(str(device))
            except (OSError, RuntimeError):
                triton_ready = False
            row = dict(capability=capability, family=gpu_family(capability), triton=triton_ready, sgl=False)
            generator = torch.Generator(device=device).manual_seed(84)
            source = torch.nn.Linear(512, 512, bias=False, device=device, dtype=torch.bfloat16)
            source.weight.normal_(mean=0, std=.05, generator=generator)
            value = torch.randn((257, 512), device=device, dtype=torch.bfloat16, generator=generator)
            expected = source(value)
            for precision in ("int8", "fp8"):
                candidate = QuantizedLinear(source, precision, False, use_sgl=True)
                candidate.use_accelerated_gemm = triton_ready
                result = candidate(value)
                torch.testing.assert_close(result.float(), expected.float(), atol=.5, rtol=.15)
                native = candidate.used_sgl or candidate.used_scaled_mm or candidate.used_triton_fp8 or candidate.used_int8_gemm
                row[precision] = bool(native)
                row["sgl"] |= candidate.used_sgl
                # Use the same packed checkpoint to exercise the fallback.
                candidate.use_accelerated_gemm = candidate.use_grouped_triton = False
                fallback = candidate(value)
                torch.testing.assert_close(fallback.float(), expected.float(), atol=.5, rtol=.15)
                row[f"{precision}_fallback"] = True
            torch.cuda.synchronize(device)
            devices.append(row)
    return dict(torch=str(torch.__version__), cuda=torch.version.cuda, devices=devices)


if __name__ == "__main__":
    print(json.dumps(probe()), flush=True)
