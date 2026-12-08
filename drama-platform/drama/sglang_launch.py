"""Start a private SGLang engine for mixed-precision and adapter qualification."""
import argparse
import os
import sys
from pathlib import Path

from .placement import GIB, free_ram
from .planner import fingerprint
from .state import config, read


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--port", type=int, default=30000)
    args = parser.parse_args()
    settings = config(args.config)["llm"]
    model, adapter = (Path(settings[key]).resolve(strict=True) for key in ("model", "adapter"))
    if fingerprint(adapter / "adapter_model.safetensors") != settings["adapter_sha256"]:
        raise ValueError("Unexpected LoRA weights")
    if read(model / "config.json")["quantization_config"]["quant_algo"] != "MIXED_PRECISION":
        raise ValueError("Unexpected model quantization format")

    import torch

    free = sum(torch.cuda.mem_get_info(index)[0] for index in range(torch.cuda.device_count()))
    if free == 0:
        raise RuntimeError("Expose an assigned accelerator")
    # Preserve the mixed format while making space for activation/KV allocations.
    offload = max(0, min(free_ram() // GIB - 12, 32 - free // GIB))
    args = [
        sys.executable, "-m", "sglang.launch_server",
        "--host", "127.0.0.1", "--port", str(args.port),
        "--model-path", str(model), "--quantization", "modelopt_mixed", "--dtype", "bfloat16",
        "--tp-size", str(torch.cuda.device_count()), "--mem-fraction-static", "0.85",
        "--context-length", "8336", "--enable-lora", "--max-lora-rank", "32", "--max-loras-per-batch", "1",
        "--lora-paths", f"qwen27b-v609={adapter}",
    ]
    if offload:
        args.extend(("--cpu-offload-gb", str(offload)))
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1")
    os.execv(sys.executable, args)


if __name__ == "__main__":
    main()
