"""Reference-free low-level video restoration with a fixed H3 caption."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import cv2
import numpy as np
import torch
from torch.nn.functional import pad

import lowlevel_observation as observation
from lowlevel_prompt import INSTRUCTIONS, format_caption
from pipeline import load_model, verify_model
from reference import encode_video, read_json, text_entry, write_sampling_receipt
import runtime
import upscale
from weights import BASE_NAME
from diffusers.modular_pipelines.minimax_h3.packing import (
    MINIMAX_H3_PIXEL_MEAN, MINIMAX_H3_PIXEL_STD, align_num_frames,
)

RELEASE = Path(__file__).resolve().parents[1]


def frames_from(path, frames):
    report = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
        "-of", "json", str(path),
    ])
    video, = json.loads(report)["streams"]
    width, height = video["width"], video["height"]
    if min(width, height) < 32:
        raise ValueError("Input video dimensions must be at least 32 pixels")
    rgb = subprocess.check_output([
        "ffmpeg", "-nostdin", "-v", "error", "-noautorotate", "-threads", "4", "-i", str(path),
        "-map", "0:v:0", "-vf", "fps=24", "-frames:v", str(frames or 121), "-pix_fmt", "rgb24",
        "-threads", "4", "-f", "rawvideo", "pipe:1",
    ])
    frames_rgb = np.frombuffer(rgb, np.uint8).reshape(-1, height, width, 3)
    if not 2 <= len(frames_rgb) <= 120:
        raise ValueError("Provide a 2–120 frame clip after conversion to 24 fps, or set --frames")
    return frames_rgb


def fit_size(width, height, max_width, max_height, *, upsample):
    if height > width:
        max_width, max_height = max_height, max_width
    ratio = min(max_width / width, max_height / height)
    if not upsample:
        ratio = min(1., ratio)
    return tuple(max(32, round(value * ratio / 2) * 2) for value in (width, height))


@torch.no_grad()
def encode_observed(frames, codec, device):
    height, width = frames.shape[1:3]
    size = fit_size(width, height, 1344, 756, upsample=False)
    # Keep at least half the native target size per axis for the trained LBH lift.
    target = fit_size(width, height, 1920, 1080, upsample=True)
    size = tuple(max(low, high // 2) for low, high in zip(size, target, strict=True))
    if size != (width, height):
        frames = np.stack([cv2.resize(frame, size, interpolation=cv2.INTER_AREA if size[0] < width
                                     else cv2.INTER_CUBIC) for frame in frames])
    width, height = size
    pixels = torch.from_numpy(frames.copy()).permute(3, 0, 1, 2)[None].to(device, torch.float32).div_(255)
    pixels = pad(pixels, (0, (-width) % 32, 0, (-height) % 32, 0, align_num_frames(len(frames)) - len(frames)),
                 mode="replicate")
    mean = pixels.new_tensor(MINIMAX_H3_PIXEL_MEAN).view(1, 3, 1, 1, 1)
    std = pixels.new_tensor(MINIMAX_H3_PIXEL_STD).view(1, 3, 1, 1, 1)
    with torch.autocast(device.type, dtype=torch.float16):
        z = codec.encode((pixels - mean) / std).latent_dist.mode().float()
    mean = z.new_tensor(codec.config.latents_mean).view(1, 24, 1, 1, 1)
    std = z.new_tensor(codec.config.latents_std).view(1, 24, 1, 1, 1)
    return (z - mean) / std


def analyze(case, base, device):
    source = Path(case["input"]).resolve(strict=True)
    rgb = frames_from(source, case.get("frames"))
    height, width = rgb.shape[1:3]
    out_width, out_height = fit_size(width, height, 1920, 1080, upsample=True)
    model_size = [out_width + (-out_width) % 32, out_height + (-out_height) % 32]
    indices = np.unique(np.linspace(0, len(rgb)-1, 7, dtype=int))
    noise = np.median([observation.noise_level(rgb[index]) for index in indices], axis=0)
    task = case["task"]
    blur = (np.median([observation.edge_widths(rgb[index]) for index in indices], axis=0)
            if task == "deblur" else np.zeros(2, dtype=np.float32))
    if task == "denoise":
        with ThreadPoolExecutor(max_workers=4) as pool:
            rgb = np.stack(list(pool.map(lambda frame: observation.denoise(frame, noise), rgb)))
    prompt = format_caption(task, case.get("description", ""))
    record = dict(input_video=str(source), frames=len(rgb), fps="24", with_audio=False,
                  resolution=model_size, seed=case.get("seed", 9182), task=task, references=[],
                  conditioning="t2v", prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
                  estimated_noise=noise.tolist(), estimated_blur_xy=blur.tolist(),
                  input_size=[width, height], output_size=[out_width, out_height])
    output = Path(case["output"]).resolve()
    output.parent.mkdir(exist_ok=True, parents=True)
    output.with_suffix(".prompt.txt").write_text(prompt)
    with TemporaryDirectory(prefix="h3-lowlevel-") as folder:
        caption = Path(folder) / "caption.txt"
        caption.write_text(prompt)
        entry, _ = text_entry(record, caption, output.parent / "text_cache", base, runtime, torch)
    entry["has_audio"] = False
    request = runtime.NativeRequest(entry, device, record["seed"])
    runtime.emit("lowlevel_prepared", task=task, frames=len(rgb), noise=noise.tolist(), blur=blur.tolist())
    return dict(rgb=rgb, indices=indices, request=request, record=record, entry=entry,
                output=output, noise=noise, blur=blur)


def run_cases(cases, weights):
    if torch.cuda.device_count() != 1:
        raise RuntimeError("Select a single H-series GPU with CUDA_VISIBLE_DEVICES")
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    device = torch.device("cuda", 0)
    _, base, base_recipe, _, _ = verify_model(weights)
    package, config = upscale.configuration(Path("Lynnreal-Omni-2-upscale-Regenerate"), base.parent, base)
    runtime.WEIGHTS = base
    prepared = [analyze(case, base, device) for case in cases]
    codec = runtime.Decoders(device, audio=False).vae
    for item in prepared:
        z = encode_observed(item["rgb"], codec, device)
        target = item["entry"]["latent_shape"][1:]
        lifted = upscale.lift_latent(z, target, package / config["latent_upsampler"])
        item["video"] = item["request"].from_video(lifted)
    del codec, z, lifted
    runtime.release_memory()

    roomy = torch.cuda.get_device_properties(device).total_memory >= 120 * 2**30
    model = load_model(base, base_recipe, None, 1, device, 43 if roomy else 17,
                       configure=lambda role: upscale.overlay_reconstruction(role, package / config["reconstruction"]))
    with torch.no_grad():
        for item in prepared:
            request = item["request"]
            runtime.set_padless(model, item["entry"]["layout"].token_tags)
            clean, _ = request.predict(model, item.pop("video"), torch.zeros_like(request.noise[1]), 0.0, 1.0)
            if not bool(clean.isfinite().all()):
                raise FloatingPointError("Invalid one-step reconstruction latent")
            item["clean"] = clean
            runtime.emit("lowlevel_rebuilt", task=item["record"]["task"], output=str(item["output"]))
    del model
    runtime.release_memory()
    decoder = runtime.Decoders(device, audio=False)
    decoder.vae.enable_tiling()
    for item in prepared:
        record = item["record"]
        task = record["task"]
        width, height = record["output_size"]
        with torch.no_grad():
            pixels = decoder.video(item.pop("clean"), item["entry"])[0, :, :, :height, :width].permute(1, 2, 3, 0)
            if not bool(pixels.isfinite().all()):
                raise FloatingPointError("Invalid decoded reconstruction pixels")
            model_frames = (pixels * 255).round().byte().contiguous().cpu().numpy()
        matrix = observation.align(item["rgb"], model_frames, item["indices"])
        blur = item["blur"]
        inverse = None
        if task == "deblur" and max(blur) > .9:
            inverse = observation.inverse_blur(*record["input_size"], *blur, item["noise"])
        restored = np.stack([observation.restore(task, src, pred, matrix, inverse)
                             for src, pred in zip(item["rgb"], model_frames, strict=True)])
        record.update(resolution=[width, height], reconstruction_checkpoint=config["source_reconstruction"],
                      reconstruction_forwards=1, observation_alignment=matrix.tolist(),
                      blind_deconvolution=inverse is not None, scene_condition="input_description")
        encode_video(item["output"], restored, None, record)
        write_sampling_receipt(item["output"], record)
        runtime.emit("lowlevel_complete", output=str(item["output"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, default=RELEASE / BASE_NAME)
    parser.add_argument("--batch", type=Path, help="JSON list with input, output, task, and optional description/frames")
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--task", choices=INSTRUCTIONS)
    parser.add_argument("--scene-file", type=Path)
    parser.add_argument("--frames", type=int, choices=range(2, 121), metavar="2–120")
    args = parser.parse_args()
    if args.batch:
        if any((args.input, args.output, args.task, args.scene_file, args.frames)):
            parser.error("Use either --batch or the single-video arguments")
        cases = read_json(args.batch)
    elif args.input and args.output and args.task:
        cases = [dict(input=args.input, output=args.output, task=args.task, frames=args.frames,
                      description=args.scene_file.read_text() if args.scene_file else "")]
    else:
        parser.error("Supply --batch or --input, --output and --task")
    if not isinstance(cases, list) or any(not isinstance(case, dict)
            or not {"input", "output", "task"} <= case.keys()
            or case["task"] not in INSTRUCTIONS
            or (case.get("frames") is not None and (type(case["frames"]) is not int
                                                   or not 2 <= case["frames"] <= 120))
            for case in cases):
        parser.error("Each batch item needs an input, output and supported task, with optional 2–120 frames")
    output_paths = {Path(case["output"]).resolve() for case in cases}
    if (not cases or len(output_paths) != len(cases)
            or output_paths & {Path(case["input"]).resolve() for case in cases}
            or any(path.suffix.lower() != ".mp4" for path in output_paths)):
        parser.error("Provide distinct MP4 outputs outside the input paths")
    run_cases(cases, args.weights)


if __name__ == "__main__":
    main()
