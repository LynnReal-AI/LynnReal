"""Fit a text embedding correction with a resident H3 encoder."""
import argparse
import os
from pathlib import Path
import sys

from .state import config, write
from .quant_bench import CALIBRATION, EXTRA


def calibrate(settings, output, encoder, heldout, *, preserve_attention=False, projections=None):
    import torch

    from .quant_fit import main as fit
    from .quantization import apply_output, nvfp4_conditioner

    sys.path.insert(0, settings["sampler"])
    import tdm30_runtime as tdm
    from diffusers.modular_pipelines.minimax_h3.packing import align_num_frames

    if torch.cuda.device_count() != 1:
        raise RuntimeError("Expose one assigned GPU for calibration")
    torch.set_num_threads(4)
    resident = {}
    root = Path(settings["conditioning_root"])
    output.mkdir(parents=True, exist_ok=True)
    caches = {key: output / key for key in ("bf16", encoder)}
    for folder in caches.values():
        folder.mkdir(exist_ok=True)
    prompts = (*CALIBRATION, *heldout)
    captures = {}
    with torch.no_grad():
        for name in ("bf16", encoder):
            from contextlib import nullcontext

            scope = (nullcontext({}) if name == "bf16" else
                     nvfp4_conditioner(tdm, native=name == "nvfp4", preserve_attention=preserve_attention,
                                       selected=projections))
            with scope as stats:
                for index, prompt in enumerate(prompts):
                    values, _ = tdm.encode_conditioning(
                        root, prompt, (), 544, 960, align_num_frames(96), caches[name],
                        text_only=True, native_keyframes=False, resident=resident, resident_device="cuda",
                    )
                    if name == "bf16":
                        captures[index] = [values["text_token_tags"], values["prompt_embeds"]]
                    else:
                        tags, _ = captures[index]
                        if not torch.equal(tags, values["text_token_tags"]):
                            raise ValueError("Text token layout changed")
                        captures[index].append(values["prompt_embeds"])
                    print(f"{name} conditioning {index+1}/{len(prompts)}", flush=True)
        count = stats["layers"]
    resident.clear()
    tdm.release_memory()
    pairs = []
    for index in range(len(CALIBRATION)):
        for name, value in zip(("bf16", encoder), captures[index][1:], strict=True):
            path = output / f"calibration-{index}-{name}.pt"
            torch.save(value, path)
            pairs.append(str(path))
    path = output / "correction.pt"
    fit(encoder, str(path), *pairs)
    correction = torch.load(path, weights_only=True, map_location="cpu")
    correction["preserve_attention"] = preserve_attention
    correction["selected"] = projections
    pending = path.with_suffix(".pending")
    torch.save(correction, pending)
    pending.replace(path)
    results = []
    for index in range(len(CALIBRATION), len(prompts)):
        _, bf16, quantized = captures[index]
        corrected = apply_output(quantized, correction)
        denominator = bf16.float().norm().clamp_min(1e-8)
        results.append({
            "uncorrected_relative_error": ((quantized.float() - bf16.float()).norm() / denominator).item(),
            "corrected_relative_error": ((corrected.float() - bf16.float()).norm() / denominator).item(),
        })
    write(output / "heldout.json", {"method": correction["method"], "encoder": encoder,
                                    "preserve_attention": preserve_attention,
                                    "quantized_linears": count, "heldout": results})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--encoder", choices=("nvfp4", "nvfp4-emulated"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--preserve-attention", action="store_true")
    parser.add_argument("--projection", action="append")
    parser.add_argument("--heldout-prompt-file", action="append", type=Path, default=[])
    args = parser.parse_args()
    job = config(args.config)["video"]
    # The same dependency environment as the normal sampling worker.
    if os.environ.get("DRAMA_CALIBRATION_RUNTIME") != "1":
        env = dict(os.environ, **job.get("env", {}))
        env.update(DRAMA_CALIBRATION_RUNTIME="1", PYTHONDONTWRITEBYTECODE="1", HF_HUB_OFFLINE="1",
                   TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
        os.execve(job["python"], [job["python"], "-u", "-m", "drama.quant_calibrate", *sys.argv[1:]], env)
    calibrate(job, args.output, args.encoder, (
        *EXTRA, "An orange kite sways steadily above a quiet meadow. Fixed camera, wind in the grass.",
        *(path.read_text().strip() for path in args.heldout_prompt_file),
    ), preserve_attention=args.preserve_attention, projections=args.projection)


if __name__ == "__main__":
    main()
