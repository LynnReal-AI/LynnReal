"""Align Qwen token features to the native T2V conditioning with paired least squares."""

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import time

from .placement import GIB, free_ram
from .state import config, lock, read, write


def status(settings):
    video = settings["video"]
    options = video.get("shared_text_encoder", {})
    memory = video.get("deployment_memory", {})
    constrained = (
        memory.get("gpu_free_gib", float("inf")) < 20
        or memory.get("system_ram_gib", free_ram()/GIB) < video.get("min_ram_gib", 82)
    )
    ready = False
    if options.get("calibration"):
        path = Path(options["calibration"])
        try:
            errors = read(path.with_suffix(".json"))["heldout_errors"]
            ready = path.is_file() and bool(errors) and max(errors) <= options.get("max_relative_error", .15)
        except (OSError, KeyError, TypeError, ValueError):
            pass
    return {"low_memory": constrained, "calibration_ready": ready,
            "scope": "t2v", "enabled": bool(options.get("enabled") and ready)}


def identity(video, llm):
    from .planner import fingerprint

    target = Path(video["conditioning_root"]) / "text_encoder"
    source = Path(llm["model"])
    files = (source / "config.json", source / "tokenizer.json", target / "config.json",
             target / "tokenizer.json", Path(llm["adapter"]) / "adapter_model.safetensors")
    values = tuple(fingerprint(path) for path in files)
    if values[-1] != llm["adapter_sha256"]:
        raise ValueError("The Qwen adapter differs from the configured revision")
    index = source / "model.safetensors.index.json"
    return (*values, fingerprint(index)) if index.is_file() else values


def align_rows(source_rows, source_offsets, target_offsets):
    import torch

    source = torch.as_tensor(source_offsets, dtype=torch.int32)
    target = torch.as_tensor(target_offsets, dtype=torch.int32)
    if source_rows.ndim != 2 or len(source) != len(source_rows) or not len(target):
        raise ValueError("The token embeddings have an invalid row layout")
    overlap = (torch.minimum(target[:, 1, None], source[None, :, 1])
               - torch.maximum(target[:, 0, None], source[None, :, 0])).clamp_min_(0).float()
    counts = overlap.sum(dim=1, keepdim=True)
    if not bool((counts > 0).all()):
        raise ValueError("Some native H3 prompt tokens could not be aligned")
    return (overlap / counts) @ source_rows.float().cpu()


def extract(settings, prompts):
    import torch
    from transformers import AutoTokenizer
    from vllm import LLM
    from vllm.config import PoolerConfig
    from vllm.lora.request import LoRARequest

    llm, video = settings["llm"], settings["video"]
    binding = identity(video, llm)
    source = AutoTokenizer.from_pretrained(llm["model"], local_files_only=True, use_fast=True)
    target = AutoTokenizer.from_pretrained(Path(video["conditioning_root"]) / "text_encoder",
                                           local_files_only=True, use_fast=True)
    tokens = [source(text, add_special_tokens=False, return_offsets_mapping=True) for text in prompts]
    native = [target(text, add_special_tokens=False, return_offsets_mapping=True) for text in prompts]
    if any(not 1 <= len(row["input_ids"]) <= 4096 for row in (*tokens, *native)):
        raise ValueError("The source or target prompt exceeds the shared encoder budget")
    options = video.get("shared_text_encoder", {})
    utilization = llm.get("gpu_memory_utilization", .88)
    gpu_free = torch.cuda.mem_get_info()[0] / GIB * utilization
    encoded_weights = sum(p.stat().st_size for p in Path(llm["model"]).glob("*.safetensors")) / GIB
    offload = min(max(0., encoded_weights + 2. - gpu_free), max(0., free_ram()/GIB - 8.))
    engine = LLM(model=llm["model"], runner="pooling", convert="embed", dtype="bfloat16",
                 quantization="modelopt_mixed", enforce_eager=True, max_model_len=4096,
                 max_num_seqs=1, max_num_batched_tokens=4096, skip_mm_profiling=True,
                 gpu_memory_utilization=utilization,
                 cpu_offload_gb=options.get("cpu_offload_gib", offload),
                 enable_lora=True, max_lora_rank=32, enable_tower_connector_lora=True,
                 pooler_config=PoolerConfig(task="token_embed", tok_pooling_type="ALL", use_activation=False))
    try:
        results = engine.encode([{"prompt_token_ids": row["input_ids"]} for row in tokens],
                                pooling_task="token_embed", lora_request=LoRARequest("vision-generation", 1, llm["adapter"]),
                                use_tqdm=False)
        return binding, [align_rows(torch.as_tensor(result.outputs.data), src["offset_mapping"], dst["offset_mapping"])
                         for result, src, dst in zip(results, tokens, native, strict=True)]
    finally:
        engine.llm_engine.engine_core.shutdown()


def feature_process(video, llm, prompts):
    import torch

    env = dict(os.environ, **llm.get("env", {}))
    env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(Path(__file__).resolve().parents[1]), env.get("PYTHONPATH"))))
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", VLLM_ENABLE_V1_MULTIPROCESSING="0")
    with TemporaryDirectory(prefix="shared-text-") as temp:
        request, output = Path(temp) / "request.json", Path(temp) / "features.pt"
        source = {k: llm[k] for k in ("model", "adapter", "adapter_sha256", "gpu_memory_utilization") if k in llm}
        target = {"conditioning_root": str(video["conditioning_root"]),
                  "shared_text_encoder": video.get("shared_text_encoder", {})}
        write(request, {"video": target, "llm": source, "prompts": prompts})
        subprocess.run([llm["python"], "-m", "drama.shared_text_encoder", "--features", str(request), str(output)],
                       env=env, check=True, timeout=600, stdout=subprocess.DEVNULL)
        return torch.load(output, weights_only=True, map_location="cpu")


def calibrate(video, llm, pairs, path):
    import torch

    from .quant_fit import fit
    from .quantization import apply_output

    rows = read(Path(pairs))
    if not isinstance(rows, list) or len({row["prompt"] for row in rows}) != len(rows):
        raise ValueError("Calibration prompts must be distinct")
    train, heldout = [], []
    features = feature_process(video, llm, [row["prompt"] for row in rows])
    for row, source in zip(rows, features["rows"], strict=True):
        reference = torch.load(row["teacher_cache"], weights_only=True, map_location="cpu")
        if (reference["identity"]["prompt"] != row["prompt"] or reference["identity"]["inputs"]
                or reference["identity"]["encoder_config"] != features["identity"][2]):
            raise ValueError("Paired calibration expects the exact native T2V prompt")
        teacher = reference["tensors"]["prompt_embeds"].squeeze(0)
        if teacher.shape != source.shape:
            raise ValueError("Paired token features differ in shape")
        (heldout if row.get("heldout") else train).append((teacher, source))
    if len(train) < 3 or not heldout:
        raise ValueError("Provide independent training and held-out prompts")
    def errors_for(candidate):
        return [float((apply_output(low, candidate).float()-base.float()).norm()/base.float().norm().clamp_min(1e-8))
                for base, low in heldout]

    affine = fit(train, "affine")
    x = torch.cat([rows for _, rows in train]).float()
    y = torch.cat([rows for rows, _ in train]).float()
    stride = max(1, (len(x)+1023)//1024)
    x, y = x[::stride], y[::stride]
    mean = x.mean(0)
    centered = x - mean
    gram = centered @ centered.T
    gram.diagonal().add_(gram.diagonal().mean().clamp_min(1e-8)*.1)
    residual = y - apply_output(x, affine)
    ridge = {**affine, "mean": mean, "features": centered.T.contiguous(),
             "residual_basis": torch.linalg.solve(gram, residual)}
    scores = {"affine": errors_for(affine), "ridge": errors_for(ridge)}
    best = min(scores, key=lambda method: max(scores[method]))
    correction = ridge if best == "ridge" else affine
    errors = scores[best]
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as scratch:
        temporary = Path(scratch) / "calibration.pt"
        torch.save(dict(correction, identity=features["identity"], heldout_errors=errors, method=best), temporary)
        temporary.replace(path)
    write(path.with_suffix(".json"), {"method": best, "heldout_errors": errors, "scores": scores})


@contextmanager
def use_shared_encoder(tdm, video, item, eligible, torch):
    details = {"used": False}
    options = video.get("shared_text_encoder", {})
    llm = video.get("_shared_language_model")
    if (not eligible or not options.get("enabled") or not llm or not options.get("calibration")
            or item["mode"] != "t2v" or item.get("references")):
        yield details
        return
    path = Path(options["calibration"])
    failed = path.with_suffix(".retry.json")
    try:
        if not path.is_file() and options.get("pairs"):
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with lock(path.with_suffix(".lock")):
                if not path.is_file():
                    if failed.is_file() and read(failed)["after"] > time():
                        raise ValueError("Shared calibration is waiting to retry")
                    try:
                        calibrate(video, llm, options["pairs"], path)
                    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError):
                        write(failed, {"after": time()+1800})
                        raise
        correction = torch.load(path, weights_only=True, map_location="cpu")
        if (not correction["heldout_errors"]
                or max(correction["heldout_errors"]) > options.get("max_relative_error", .15)
                or tuple(correction["identity"]) != identity(video, llm)):
            raise ValueError("The shared encoder has not passed held-out alignment")
        from .quantization import apply_output

        text = item["prompt"].strip()
        features = feature_process(video, llm, [text])
        if tuple(features["identity"]) != tuple(correction["identity"]):
            raise ValueError("The Qwen revision changed")
        embeddings = apply_output(features["rows"][0], correction).to(torch.bfloat16)[None]
        if not torch.isfinite(embeddings).all():
            raise ValueError("Nonfinite shared encoder output")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as error:
        details["warning"] = "共享文本编码未通过检查，使用原始编码器。"
        print(f"Warning: shared text encoder unavailable ({type(error).__name__}). Using native text encoding.",
              flush=True)
        yield details
        return
    original = tdm.encode_conditioning
    key = hashlib.sha256(embeddings.view(torch.uint8).numpy().tobytes()).hexdigest()

    def conditioning(weights, prompt, paths, *args, **kwargs):
        if paths or prompt != text:
            return original(weights, prompt, paths, *args, **kwargs)
        details["used"] = True
        tags = torch.full((embeddings.shape[1],), tdm.MINIMAX_H3_TEXT_TAG, dtype=torch.long)
        return {"prompt_embeds": embeddings, "text_token_tags": tags}, {"cache_hit": False, "seconds": 0., "key": key}

    tdm.encode_conditioning = conditioning
    try:
        yield details
    finally:
        tdm.encode_conditioning = original


def main():
    import torch

    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--features", type=Path)
    args.add_argument("--config", type=Path)
    args.add_argument("--pairs", type=Path)
    args.add_argument("output", type=Path)
    parsed = args.parse_args()
    if parsed.features:
        request = read(parsed.features)
        binding, rows = extract(request, request["prompts"])
        torch.save({"identity": binding, "rows": rows}, parsed.output)
    else:
        settings = config(parsed.config)
        calibrate(settings["video"], settings["llm"], parsed.pairs, parsed.output)


if __name__ == "__main__":
    main()
