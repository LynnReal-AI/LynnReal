"""Read-only install check. Run with the ComfyUI interpreter, optionally with --json."""
import argparse
import json
import os
import sys

GIB = 1 << 30


def advise(index, name, total, free):
    profile = "adaptive" if total > 24 * GIB else "bounded"
    return dict(device=index, name=name, total_GiB=round(total/GIB, 2), free_GiB=round(free/GIB, 2),
                profile=profile, limited_free_memory=free < 18 * GIB,
                start_args=[], retry_after_oom=["--disable-dynamic-vram", "--disable-cuda-malloc",
                                                "--reserve-vram", "2"] if profile == "bounded" else [])


def inspect_devices(cuda):
    devices = []
    for i in range(cuda.device_count()):
        free, total = cuda.mem_get_info(i)
        devices.append(advise(i, cuda.get_device_name(i), total, free))
    return devices


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Print the per-device report for an installer")
    args = parser.parse_args()
    info = {"python": sys.executable, "CUDA_VISIBLE_DEVICES": os.getenv("CUDA_VISIBLE_DEVICES"),
            "devices": []}
    try:
        import torch
        info.update(torch=torch.__version__, cuda_runtime=torch.version.cuda)
        info["devices"] = inspect_devices(torch.cuda)
        if not info["devices"]:
            info["error"] = "No CUDA device visible. Check the ComfyUI interpreter and GPU assignment."
    except (ImportError, OSError, RuntimeError) as e:
        info["error"] = str(e)
    if args.json:
        print(json.dumps(info, ensure_ascii=False, indent=2))
    elif "error" in info:
        print(info["error"], file=sys.stderr)
    else:
        for d in info["devices"]:
            print(f"cuda:{d['device']} {d['name']} | {d['free_GiB']}/{d['total_GiB']} GiB free")
            if d["profile"] == "adaptive":
                print("  Adaptive: use normal launch settings. The node checks headroom on each block.")
            else:
                print("  Bounded: up to 8192 query rows per tile. Start with normal launch settings.")
                print("  If out of memory, retry this session with", *d["retry_after_oom"])
            if d["limited_free_memory"]:
                print("  Low free VRAM. Check current GPU use before a test run.")
    return int("error" in info)


if __name__ == "__main__":
    raise SystemExit(main())
