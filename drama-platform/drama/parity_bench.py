"""Same-input comparison of the BF16 reference path and faster inference profiles."""
import argparse
import hashlib
import os
import shutil
import subprocess
from pathlib import Path

from .hardware import video_runtime
from .quant_bench import compare
from .state import config, read, video_profile, write

PROFILES = {
    "bf16-reference": {"fused_pointwise": False, "fused_euler": False, "meta_lora": False},
    "bf16-fast": {"fused_pointwise": True, "fused_euler": True, "meta_lora": True},
    "bf16-streamed": {"fused_pointwise": True, "fused_euler": True, "meta_lora": True,
                      "overlap_offload": True},
    "int8": {"dit": "int8", "meta_lora": True},
    "fp8": {"dit": "fp8", "meta_lora": True},
    "fp8-ff": {"dit": "fp8", "meta_lora": True, "preserve_attention": True},
    "fp8-attention-protected": {"attention_precision": "fp8", "attention_protect_audio_rows": True,
                                "sequence_parallel": 1},
    "nvfp4-emulated": {"encoder": "nvfp4-emulated", "meta_lora": True},
    "nvfp4": {"encoder": "nvfp4", "meta_lora": True},
}
DEPLOYED_PROFILES = {
    f"deployed-{dit}-{encoder}": (dit, encoder)
    for dit in ("bf16", "fp8", "int8")
    for encoder in ("bf16", "nvfp4")
}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(case_dir, item, name, settings, config_path):
    output = case_dir / name
    output.mkdir(parents=True, mode=0o700, exist_ok=True)
    source = item["request"]
    input_request = {key: value for key, value in source.items() if key != "references"}
    input_request.update(kind="video", references=[])
    layout = []
    for i, ref in enumerate(source.get("references", [])):
        source_path = Path(ref["file"])
        local = output / f"ref{i}{source_path.suffix.lower()}"
        if not local.exists() or digest(local) != digest(source_path):
            shutil.copyfile(source_path, local)
        input_request["references"].append({"kind": ref["kind"], "name": local.name})
        layout.append({"name": local.name, "sha256": digest(local), "kind": ref["kind"]})
    video = video_runtime(settings["video"])
    profile = (video_profile(video, *DEPLOYED_PROFILES[name]) if name in DEPLOYED_PROFILES else PROFILES[name])
    profile = dict(profile, save_embeddings=True)
    frozen = {"request": input_request, "profile": profile, "references": layout}
    receipt = output / "input_receipt.json"
    if receipt.is_file() and read(receipt) != frozen:
        raise ValueError(f"Saved inputs no longer match {name}")
    if (output / "video.mp4").is_file() and (output / "metrics.json").is_file():
        return output
    baseline = case_dir / "bf16-reference" / "conditioning"
    if profile.get("encoder", "bf16") == "bf16" and baseline.is_dir() and output.name != "bf16-reference":
        shutil.copytree(baseline, output / "conditioning", dirs_exist_ok=True)
    write(receipt, frozen)
    write(output / "input.json", input_request)
    write(output / "profile.json", profile)
    env = dict(os.environ, **video.get("env", {}))
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1",
               TOKENIZERS_PARALLELISM="false", CUDA_MODULE_LOADING="LAZY",
               PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True", OMP_NUM_THREADS="4")
    call = [video["python"], "-u", "-m", "drama.video_worker", "--config", str(config_path),
            str(output / "input.json"), "--profile", str(output / "profile.json")]
    with (output / "worker.log").open("ab") as log:
        subprocess.run(call, env=env, stdout=log, stderr=log, check=True, timeout=5400)
    return output


def benchmark(settings, config_path, matrix, root, slot, slots, variants):
    cases = [item for pos, item in enumerate(matrix) if pos % slots == slot]
    for name in variants:
        for item in cases:
            case = root / item["id"]
            case.mkdir(parents=True, mode=0o700, exist_ok=True)
            result_file = case / "results.json"
            result = read(result_file) if result_file.is_file() else {}
            try:
                folder = run(case, item, name, settings, config_path)
                row = read(folder / "metrics.json")
                baseline = case / "bf16-reference"
                if name != "bf16-reference" and (baseline / "video.mp4").is_file():
                    reference = read(baseline / "metrics.json")
                    for field in ("resolution", "frames", "fps", "seed", "prompt_sha256", "forwards"):
                        if field not in row or field not in reference or row[field] != reference[field]:
                            raise ValueError(f"Paired sampler outputs differ in {field}")
                    row["bf16_reference"] = compare(settings["media"], baseline / "video.mp4", folder / "video.mp4")
                    row["speedup_vs_bf16"] = reference["elapsed"] / row["elapsed"]
                    row["mp4_byte_identical"] = digest(baseline / "video.mp4") == digest(folder / "video.mp4")
                    if row["encoder"] == "bf16":
                        row["bf16_embedding_file_identical"] = (
                            digest(baseline / "embeddings.pt") == digest(folder / "embeddings.pt")
                        )
                result[name] = row
            except (subprocess.SubprocessError, OSError, ValueError) as exc:
                result[name] = {"error": type(exc).__name__}
            write(result_file, result)
            print(item["id"], name, "error" if "error" in result[name] else "done", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--matrix", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--slot", type=int, default=0)
    parser.add_argument("--slots", type=int, default=1)
    parser.add_argument("--profiles", nargs="+", choices=(*PROFILES, *DEPLOYED_PROFILES),
                        default=["bf16-reference", "bf16-fast", "int8", "fp8-ff"])
    args = parser.parse_args()
    if not 0 <= args.slot < args.slots:
        parser.error("Each worker needs a distinct slot")
    matrix = read(args.matrix)
    benchmark(config(args.config), args.config, matrix, args.output, args.slot, args.slots, args.profiles)


if __name__ == "__main__":
    main()
