"""Restore an existing video at 1080p with LynnReal Omni 2 and aligned references."""

import argparse
from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path
from contextlib import contextmanager
import shutil
import sys
from tempfile import mkdtemp

import video_windows as media


HERE = Path(__file__).resolve().parent
MODEL_CODE = HERE / "model"
RELEASE = HERE.parent.parent / "model_releases" / "lynnreal-omni-2" / "release"
DISTILL = "Lynnreal-Omni-2-8-step-distil-lora"
DETAIL = HERE / "detail_lora"
DETAIL_SHA256 = "658b55ae3409b919ed7149438f6db4a8dde1c932297005cbf4bf21593325f822"
TASKS = ("deblur", "deartifact", "denoise", "super-resolution")
ARTIFACTS = (
    "Remove compression blocks, ringing, ghost edges and transient artifacts. "
    "Reconstruct damaged contours from persistent nearby detail while preserving identities, "
    "intentional motion blur, lighting and the timing of motion."
)
CANVAS = (1920, 1088)
STEPS = 8
REF_ROWS = 34_680


@contextmanager
def working_directory(output):
    scratch = Path(mkdtemp(prefix=".repair-", dir=output.parent))
    try:
        yield scratch
    except BaseException:
        print(f"Repair intermediates preserved at {scratch}", file=sys.stderr, flush=True)
        raise
    else:
        shutil.rmtree(scratch)


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def prompts(tasks, scene, original, instructions):
    operation = " ".join(ARTIFACTS if task == "deartifact" else instructions[task] for task in tasks)
    reference, text = original("deblur", scene, media.WINDOW / media.FPS)
    return tuple(prompt.replace(instructions["deblur"], operation) for prompt in (reference, text))


def sample(args, normalized, frame_count, windows, rect, source, audio_track, diagnostics, scratch):
    sys.path.insert(0, str(MODEL_CODE))
    import torch
    import runtime
    from conditioning import Reference, prepare_entry
    from lowlevel_reference import MODE, OPERATIONS, advance, captions
    from pipeline import decode_sample, load_model, verify_model
    from projection_precision import configure_projections, projection_configuration
    from reference import text_entry, write_sampling_receipt
    from upscale import add_detail_lora

    if torch.cuda.device_count() != 1:
        raise RuntimeError("Expose exactly one CUDA GPU via CUDA_VISIBLE_DEVICES")
    torch.set_num_threads(4)
    device = torch.device("cuda:0")
    bundle, base, recipe, adapter, packaged_rank = verify_model(args.release / DISTILL)
    if recipe["steps"] != STEPS or recipe["video_shift"] != 12:
        raise ValueError("Expected the standard 8-step TDM video-shift-12 release")
    rank, projection_files = projection_configuration(bundle, recipe["projection_state"], packaged_rank)
    if rank != 384:
        raise ValueError("Expected the rank-384 BF16 projection replay")
    runtime.WEIGHTS = base
    ref_prompt, late_prompt = prompts(args.task, args.scene, captions, OPERATIONS)
    record = {
        "frames": media.WINDOW, "fps": str(media.FPS), "seed": args.seed, "with_audio": False,
        "resolution": list(CANVAS), "model": bundle.name, "prompt": ref_prompt,
    }
    late = None
    if args.reference_steps < STEPS:
        late, _ = text_entry(record, late_prompt, scratch / "text_cache", base, runtime, torch)
        late["has_audio"] = False
        if late["layout"].num_condition_video_rows or late["layout"].num_condition_audio_rows:
            raise ValueError("The late branch should have only text conditioning")

    entries = []
    shared = {}
    for i, window in enumerate(windows):
        clip = media.cut_reference(normalized, window, scratch / f"input-{i:05d}.mp4", frame_count)
        local_record = dict(record)
        entry, _ = prepare_entry(MODE, (Reference("aligned-video", clip),), ref_prompt,
                                 local_record, base, runtime, device, shared=shared,
                                 aligned_content_size=(media.HEIGHT, media.WIDTH))
        entry["has_audio"] = False
        if (entry["layout"].num_condition_video_rows != REF_ROWS
                or entry["layout"].num_condition_audio_rows
                or late is not None and entry["latent_shape"] != late["latent_shape"]):
            raise ValueError("The video reference must span the target frame grid")
        entry["clean_condition"] = entry["clean_condition"].cpu()
        entries.append(entry)
        if clip != normalized:
            clip.unlink()
        runtime.emit("repair_encoded", window=i + 1, total=len(windows), first_frame=window.start)
    del shared, entry
    runtime.release_memory()

    active = ["default", "native_1080_detail"] if args.detail_scale else ["default"]
    def configure(role):
        configure_projections(role, adapter, rank, projection_files)
        if args.detail_scale:
            add_detail_lora(role, args.detail_dir, base, args.detail_scale)

    roomy = torch.cuda.get_device_properties(device).total_memory >= 120 * 2**30
    residents = args.resident_blocks or (36 if roomy else 9)
    model = load_model(base, recipe, None, rank, device, residents, configure=configure)
    if list(model.active_adapters) != active:
        raise ValueError("Unexpected active adapter set")
    _, time_v, time_a = runtime.tdm_schedule(device, STEPS)
    clocks = tuple(zip(time_v.tolist(), time_a.tolist(), strict=True))
    renders = []
    for i, entry in enumerate(entries):
        request = runtime.NativeRequest(entry, device, args.seed)
        generator = torch.Generator().manual_seed(args.seed)
        video, audio = (torch.randn(latent.shape, dtype=torch.float32, device="cpu", generator=generator).to(device)
                        for latent in request.noise)
        if entry["clean_condition"].shape != video.shape:
            raise ValueError("Reference and target latents must share their dimensions")
        name = f"window-{i + 1}/{len(windows)}"
        video, audio = advance(model, request, video, audio, clocks, name, 0, args.reference_steps)
        if late is not None:
            text_request = runtime.NativeRequest(late, device, args.seed)
            video, audio = advance(model, text_request, video, audio, clocks, name, args.reference_steps, STEPS)
            del text_request
        renders.append((video.cpu(), audio.cpu()))
        del request, video, audio
        entry["clean_condition"] = None
    del model
    runtime.release_memory()

    sigmas = [1 - t for t, _ in clocks]
    reference_rows = [REF_ROWS] * args.reference_steps + [0] * (STEPS - args.reference_steps)
    frames_record = dict(record, resolution=[media.WIDTH, media.HEIGHT], forwards=STEPS,
                         active_adapters=active, sigma_grid=sigmas, initial_video_sigma=1.0,
                         reference_rows_per_step=reference_rows)
    segments = []
    output_windows = []
    for i, (entry, window, (video, audio)) in enumerate(zip(entries, windows, renders, strict=True)):
        rendered = scratch / f"render-{i:05d}.mp4"
        result = dict(frames_record)
        decode_sample(rendered, video.to(device), audio.to(device), entry, (0, 0, media.HEIGHT, media.WIDTH),
                      result, base, device, tile=True, pixel_block=12)
        segment = media.trim_render(rendered, window, rect, scratch / f"part-{i:05d}.mp4")
        if segment != rendered:
            rendered.unlink()
        segments.append(segment)
        output_windows.append(dict(asdict(window), video_latent_sha256=result["video_latent_sha256"]))
    media.mux(segments, source, audio_track, frame_count, args.output, scratch)
    write_sampling_receipt(args.output, dict(
        diagnostics, **{key: value for key, value in frames_record.items() if key != "frames"},
        frames=frame_count, input_sha256=sha256(source), windows=output_windows,
        model_canvas=list(CANVAS), exact_projections=True, projection_rank=rank, video_shift=recipe["video_shift"],
        late_text_prompt=late_prompt if late is not None else None,
    ))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--task", choices=TASKS, action="append", required=True,
                        help="Repeat to combine restoration instructions")
    parser.add_argument("--scene-file", type=Path, help="Optional plain-text description of the existing scene")
    parser.add_argument("--release", type=Path, default=RELEASE,
                        help="Directory containing the Base and 8-step model weight bundles")
    parser.add_argument("--detail-dir", type=Path, default=DETAIL, help="Published 1080p detail LoRA directory")
    parser.add_argument("--cuts", default="", help="Comma-separated shot starts on the 24 fps timeline")
    parser.add_argument("--seed", type=int, default=9182)
    parser.add_argument("--reference-steps", type=int, choices=(4, 8), default=8)
    parser.add_argument("--detail-scale", type=float, default=1.0, help="Scale of the 1080p T2V LoRA")
    parser.add_argument("--resident-blocks", type=int, choices=range(1, 51))
    parser.add_argument("--dry-run", action="store_true", help="Check paths, input clock, windows and LoRA checksum")
    args = parser.parse_args()
    try:
        cuts = [int(value) for value in args.cuts.split(",")] if args.cuts else []
    except ValueError:
        parser.error("--cuts takes comma-separated frame indices")
    args.release = args.release.resolve(strict=True)
    source = args.input.resolve(strict=True)
    args.output = args.output.resolve()
    if args.output.suffix.lower() != ".mp4" or args.output == source:
        parser.error("Choose a separate .mp4 output")
    if not math.isfinite(args.detail_scale) or args.detail_scale < 0:
        parser.error("--detail-scale must be finite and nonnegative")
    for path in (MODEL_CODE / "lowlevel_reference.py", args.release / DISTILL / "omni2_config.json",
                 args.release / "LynnReal-Omni-2-base" / "omni2_config.json"):
        if not path.is_file():
            raise FileNotFoundError(path)
    args.scene = args.scene_file.read_text().strip() if args.scene_file else ""
    detail_hash = sha256(args.detail_dir / "adapter_model.safetensors") if args.detail_scale else None
    if args.detail_scale and detail_hash != DETAIL_SHA256:
        raise ValueError("The 1080p detail LoRA differs from the published file")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    video, audio_track = media.probe(source)
    with working_directory(args.output) as scratch:
        normalized, frame_count, rect = media.normalize(source, video, scratch)
        windows = list(media.plan(frame_count, cuts))
        diagnostics = dict(
            operations=args.task, input=str(source), input_size=[video["width"], video["height"]],
            output_size=[media.WIDTH, media.HEIGHT], active_picture=list(rect), clip_frames=frame_count,
            cuts=cuts, detail_lora_scale=args.detail_scale, detail_lora_sha256=detail_hash,
            first_stage_audio="absent" if audio_track is None else
            "aac_copy" if audio_track["codec_name"] == "aac" else "aac_transcode",
        )
        if args.dry_run:
            print(json.dumps(dict(diagnostics, windows=[asdict(window) for window in windows]), indent=2))
        else:
            sample(args, normalized, frame_count, windows, rect, source, audio_track, diagnostics, scratch)


if __name__ == "__main__":
    main()
