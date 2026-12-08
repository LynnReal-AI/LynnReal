"""Native video restoration with frame-aligned early and text-only late conditioning."""
import argparse
from functools import partial
import hashlib
from pathlib import Path

import torch

import runtime
import upscale
from conditioning import Reference, prepare_entry, validate_media
from lowlevel import fit_size, frames_from
from pipeline import decode_sample, load_model, verify_model
from projection_precision import configure_projections, projection_configuration
from reference import text_entry


RELEASE = Path(__file__).resolve().parents[1]
MODE = "video-edit"

OPERATIONS = {
    "super-resolution": "Resolve existing fine contours and material textures consistently across frames. "
                        "Keep thin edges, lettering and patterns at their original positions and shapes.",
    "deblur": "Recover the existing contours from optical softness while retaining intentional motion blur. "
              "Restore real edge contrast and fine textures without halos.",
    "denoise": "Remove random luminance grain and color speckles. Preserve fine surface texture, natural gradients, "
               "and small features that persist across frames.",
}


def captions(task, scene, duration=2.):
    operation = OPERATIONS[task]
    preserve = ("Preserve the exact framing, camera path, subject count, object positions, silhouettes, "
                "movement, original colors and lighting throughout the single shot.")
    description = f"[Shot 1] {scene} {operation} {preserve}"
    sound = "\n\noverall_soundscape:\nN/A\n\nnon_diegetic_music:\nN/A\n"
    reference = (
        "subject_definitions:\n<Video 1> is the source shot and the frame-by-frame layout and motion control.\n\n"
        f"summary:\nRestore the picture quality of <Video 1>. {operation}\n\n"
        f"retention_analysis:\nUse <Video 1> for the entire 0.00–{duration:.2f} second shot. {preserve}\n\n"
        f"detailed_description:\n{description}" + sound
    )
    text = f"integrated_multimodal_description: {description}" + sound
    return reference, text


def clocks_from_sigma(sigmas):
    def audio_time(sigma):
        base_sigma = sigma / (12 - 11 * sigma)
        return 1 - 3 * base_sigma / (1 + 2 * base_sigma)

    return tuple((1 - sigma, audio_time(sigma)) for sigma in sigmas)


@torch.no_grad()
def advance(model, request, video, audio, clocks, name, start, stop):
    layout = request.entry["layout"]
    runtime.set_padless(model, layout.token_tags)
    for step in range(start, stop):
        tv, ta = clocks[step]
        next_tv, next_ta = clocks[step+1]
        dv, da = request.predict(model, video, audio, tv, ta)
        video = video + (next_tv - tv) * dv
        audio = audio + (next_ta - ta) * da
        runtime.emit("restore_forward", variant=name, step=step+1,
                     video_sigma=1-tv, reference_rows=layout.num_condition_video_rows)
    if not bool(video.isfinite().all()):
        raise FloatingPointError(f"Non-finite restoration for {name}")
    return video, audio


def restore(args):
    if torch.cuda.device_count() != 1:
        raise RuntimeError("Select one CUDA GPU")
    device = torch.device("cuda", 0)
    source = args.input.resolve(strict=True)
    clip = frames_from(source, args.frames)
    frames, h, w, _ = clip.shape
    del clip
    width, height = fit_size(w, h, 1920, 1080, upsample=True)
    canvas = [width + (-width) % 32, height + (-height) % 32]
    bundle, base, recipe, adapter, rank = verify_model(RELEASE / "Lynnreal-Omni-2-8-step-distil-lora")
    rank, files = projection_configuration(bundle, recipe["projection_state"], rank)
    runtime.WEIGHTS = base
    scene = args.scene_file.read_text().strip() if args.scene_file else ""
    reference_prompt, late_prompt = captions(args.task, scene, frames/24)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.with_suffix(".reference.txt").write_text(reference_prompt)
    late_file = args.output.with_suffix(".late.txt")
    late_file.write_text(late_prompt)
    refs = (Reference("aligned-video", source),)
    record = dict(operation=args.task, frames=frames, fps="24", seed=args.seed,
                  model=bundle.name, with_audio=False, resolution=canvas,
                  references=validate_media(MODE, refs), reference_content=[width,height],
                  reference_canvas=canvas, native_output=[width,height])
    ref, _ = prepare_entry(MODE, refs, reference_prompt, record, base, runtime, device,
                           aligned_content_size=(height,width))
    late, _ = text_entry(record, late_file, args.output.parent / "text_cache", base, runtime, torch)
    ref["has_audio"] = late["has_audio"] = False
    if (ref["latent_shape"] != late["latent_shape"]
            or ref["layout"].num_condition_audio_rows
            or late["layout"].num_condition_video_rows or late["layout"].num_condition_audio_rows
            or late["clean_condition"] is not None or late["audio_condition"] is not None):
        raise RuntimeError("Early and late conditioning must share the video grid")
    early_request = runtime.NativeRequest(ref, device, args.seed)
    late_request = runtime.NativeRequest(late, device, args.seed)
    noise, audio = late_request.noise
    source_latent = ref["clean_condition"].to(device, torch.float32)
    if source_latent.shape != noise.shape:
        raise RuntimeError("The reference must span the full target video grid")
    runtime.release_memory()
    roomy = torch.cuda.get_device_properties(device).total_memory >= 120 * 2**30
    default_residents = (36 if ref["sequence_length"] <= 90000 else 25) if roomy else 9
    residents = args.resident_blocks if args.resident_blocks is not None else default_residents
    configure = partial(configure_projections, adapter=adapter, rank=rank, files=files)
    model = load_model(base, recipe, None, rank, device, residents, configure=configure)
    if args.sigma == 1.0:
        _, video_times, audio_times = runtime.tdm_schedule(device, args.steps)
        clocks = tuple(zip(video_times.tolist(), audio_times.tolist(), strict=True))
        video = noise
    else:
        clocks = clocks_from_sigma(upscale.schedule(args.sigma, args.steps))
        video = runtime.scale_noise(source_latent, 1-args.sigma, noise)
        audio = audio * (1-clocks[0][1])
    video, audio = advance(model, early_request, video, audio, clocks, "reference", 0, args.reference_steps)
    video, audio = advance(model, late_request, video, audio, clocks, "text", args.reference_steps, args.steps)
    del model
    runtime.release_memory()
    with source.open("rb") as stream:
        source_hash = hashlib.file_digest(stream, "sha256").hexdigest()
    count = ref["layout"].num_condition_video_rows
    record.update(resolution=[width,height], latent_grid=list(ref["latent_shape"]), input_sha256=source_hash,
                  initial_video_sigma=args.sigma, initial_source_weight=1-args.sigma,
                  reference_rows_per_step=[count]*args.reference_steps + [0]*(args.steps-args.reference_steps),
                  forwards=args.steps, sigma_grid=[1-v for v,_ in clocks],
                  independent_late_text_sha256=hashlib.sha256(late_prompt.encode()).hexdigest(),
                  reference_prompt_sha256=hashlib.sha256(reference_prompt.encode()).hexdigest())
    decode_sample(args.output, video, audio, late, (0,0,height,width), record, base, device, tile=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--task", choices=OPERATIONS, required=True)
    parser.add_argument("--scene-file", type=Path, help="Plain-text description of visible scene details")
    parser.add_argument("--frames", type=int, default=48)
    parser.add_argument("--seed", type=int, default=9182)
    parser.add_argument("--sigma", type=float, default=1.)
    parser.add_argument("--steps", type=int, choices=upscale.REGENERATION_STEPS, default=8)
    parser.add_argument("--reference-steps", type=int, help="Use a video reference for this many initial steps")
    parser.add_argument("--resident-blocks", type=int, choices=range(1,51))
    args = parser.parse_args()
    if args.reference_steps is None:
        args.reference_steps = args.steps
    if not (0 < args.sigma <= 1 and 0 <= args.reference_steps <= args.steps):
        parser.error("Use 0 < sigma <= 1 and a reference step count within the schedule")
    if not 2 <= args.frames <= 120:
        parser.error("Use 2–120 frames")
    torch.set_num_threads(4)
    restore(args)


if __name__ == "__main__":
    main()
