"""Native 1080p reconstruction and three-forward conditional regeneration."""

from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
import torch
from safetensors import safe_open
from safetensors.torch import load_file

from conditioning import WHITE, prepare_entry
from reference import read_json, text_entry
from weights import read_index


TASKS = ("t2v", "white-with-image", "white-without-image", "mixed")
VIDEO_SHIFT = 12


def configuration(path, release, base):
    package = path if path.is_absolute() or path.exists() else release / path
    package = package.resolve(strict=True)
    config = read_json(package / "upscale_config.json")
    if (config["format"] != "lynnreal_omni2_upscale_regenerate_v1"
            or config["base_model"] != base.name
            or config["rebuild_steps"] != 1 or config["denoise_steps"] != 3):
        raise ValueError(f"Unexpected 1080p regeneration package at {package}")
    reconstruction = package / config["reconstruction"]
    layout = read_json(reconstruction / "config.json")
    index = read_index(reconstruction)
    if (layout["base_model"] != base.name or len(index) != layout["tensors"]
            or len(index) != 300 or any(not (reconstruction / shard).is_file() for shard in index.values())):
        raise ValueError("The reconstruction package must contain all 300 trained override tensors")
    return package, config


@torch.no_grad()
def overlay_reconstruction(role, root):
    # The release installs PEFT wrappers even for the plain base. Write only the
    # original Linear parameters, where this checkpoint was updated.
    core = role["model"].get_base_model()
    files = defaultdict(list)
    for key, shard in read_index(root).items():
        files[shard].append(key)
    for shard, names in files.items():
        with safe_open(root / shard, framework="pt", device="cpu") as source:
            if set(names) != set(source.keys()):
                raise ValueError(f"Unexpected reconstruction keys in {shard}")
            for key in names:
                target, attr = key.rsplit(".", 1)
                module = core.get_submodule(target)
                if hasattr(module, "get_base_layer"):
                    module = module.get_base_layer()
                weight = getattr(module, attr)
                value = source.get_tensor(key)
                if value.shape != weight.shape or value.dtype != torch.bfloat16:
                    raise ValueError(f"Invalid reconstruction shape or dtype for {key}")
                weight.data = value.to(weight)


def add_detail_lora(role, directory, base, scale):
    from peft import LoraConfig, get_peft_model_state_dict, set_peft_model_state_dict

    name = "native_1080_detail"
    config = LoraConfig.from_pretrained(directory)
    if config.base_model_name_or_path != base.name or config.r != 16:
        raise ValueError("The released detail adapter must be the trained rank-16 adapter")
    wrapped = role["model"]
    wrapped.add_adapter(name, config)
    state = load_file(directory / "adapter_model.safetensors", device="cpu")
    expected = get_peft_model_state_dict(wrapped, adapter_name=name)
    if (state.keys() != expected.keys()
            or any(value.shape != expected[key].shape or value.dtype != torch.bfloat16 for key, value in state.items())):
        raise ValueError("The detail adapter does not match its recorded layers")
    set_peft_model_state_dict(wrapped, state, adapter_name=name)
    wrapped.base_model.set_adapter(["default", name], inference_mode=True)
    for module in wrapped.modules():
        if name in getattr(module, "scaling", {}):
            module.set_scale(name, scale)
            for branches in (module.lora_A, module.lora_B):
                branches[name].to(dtype=torch.bfloat16)
    wrapped.eval().requires_grad_(False)


@torch.no_grad()
def lift_latent(latent, target, folder):
    from lbh_backbone import LATENTS_MEAN, LATENTS_STD, LatentResizer3D, _detect_arch, _extract_upscaler_sd

    record = read_json(folder / "provenance.json")
    source = folder / Path(record["filename"]).name
    with source.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if not record["verified"] or digest != record["sha256"]:
        raise ValueError("The frozen LBH upsampler does not match its source")
    weights = _extract_upscaler_sd(load_file(source, device="cpu"))
    architecture = _detect_arch(weights)
    if architecture["in_channels"] != 24 or latent.ndim != 5 or latent.shape[1] != 24:
        raise ValueError("Expected 24-channel H3 pipeline latents")
    with torch.device("meta"):
        model = LatentResizer3D(**architecture)
    model.load_state_dict(weights, strict=True, assign=True)
    model = model.to(device=latent.device, dtype=torch.bfloat16).eval().requires_grad_(False)
    height, width = target
    scale = (height / latent.shape[-2] + width / latent.shape[-1]) / 2
    normalized = latent.to(dtype=torch.bfloat16)
    mean = normalized.new_tensor(LATENTS_MEAN).view(1, 24, 1, 1, 1)
    std = normalized.new_tensor(LATENTS_STD).view(1, 24, 1, 1, 1)
    lifted = model((normalized - mean) / std, scale=scale,
                   target_size=(latent.shape[2], height, width), enable_chunking=False)
    return (lifted * std + mean).to(latent)


def repair_caption(prompt):
    sections = re.split(r"(?im)^\s*(integrated_multimodal_description|detailed_description|"
                        r"subject_definitions|overall_soundscape|non_diegetic_music):\s*", prompt)
    fields = dict(zip(sections[1::2], sections[2::2]))
    content = fields.get("integrated_multimodal_description") or fields.get("detailed_description") or prompt
    content = re.sub(r"<(?:Picture|Video|Audio|Subject)\s+\d+>", "", content, flags=re.I).strip()
    return ("integrated_multimodal_description: " + content +
            " Restore coherent geometry, finished materials and natural detail while preserving scene "
            "motion, identities, subject count and camera trajectory.\n\n"
            "overall_soundscape: N/A\n\nnon_diegetic_music: N/A")


def white_regeneration_caption(prompt):
    sections = re.split(r"(?im)^\s*(integrated_multimodal_description|subject_definitions|summary|"
                        r"retention_analysis|detailed_description|overall_soundscape|non_diegetic_music):\s*",
                        prompt)
    fields = {key.lower(): text.strip() for key, text in zip(sections[1::2], sections[2::2])}
    if "integrated_multimodal_description" in fields and not re.search(
        r"<(?:Picture|Video|Audio|Subject)\s+\d+>", prompt, flags=re.I
    ):
        return prompt
    definitions = fields.get("subject_definitions", "")
    subject = re.search(r"<Subject\s+\d+>", definitions, flags=re.I)
    appearance = definitions[subject.start():] if subject else ""
    action = (fields.get("integrated_multimodal_description") or fields.get("detailed_description")
              or fields.get("summary") or prompt)
    text = "\n".join(part for part in (appearance, action) if part)
    text = re.sub(r"<(Subject\s+\d+)>", r"\1", text, flags=re.I)
    text = re.sub(r"<(?:Picture|Video|Audio)\s+\d+>", "the existing shot", text, flags=re.I)
    return ("integrated_multimodal_description: " + text.strip() +
            " Preserve the framing, motion and contacts. Render continuous finished materials and natural detail.\n\n"
            "overall_soundscape: N/A\n\nnon_diegetic_music: N/A")


def prepare_regeneration(case, prompt, refs, record, cache, base, runtime, device):
    """Pack the high-resolution regeneration phase with its own conditioning."""
    if case == "mixed":
        high, _ = prepare_entry(case, refs, prompt, record, base, runtime, device)
        record["regeneration_conditioning"] = "mixed"
    else:
        if case in WHITE:
            high, _ = text_entry(record, white_regeneration_caption(prompt), cache, base, runtime, torch)
            high["has_audio"] = False
            record["draft_references"] = record.pop("references", [])
        else:
            high, _ = text_entry(record, prompt, cache, base, runtime, torch)
        if (high["layout"].num_condition_video_rows or high["layout"].num_condition_audio_rows
                or high["clean_condition"] is not None or high["audio_condition"] is not None):
            raise ValueError("T2V regeneration requires a reference-free packed sequence")
        record.update(regeneration_conditioning="t2v", references=[], aligned_references=0,
                      condition_video_rows=0, condition_audio_rows=0)
    record["regeneration_reference_video_rows"] = high["layout"].num_condition_video_rows
    record["regeneration_reference_audio_rows"] = high["layout"].num_condition_audio_rows
    return high


def inspect_draft(path, record):
    from fractions import Fraction

    if not path.is_file():
        raise FileNotFoundError(path)
    result = subprocess.check_output(["ffprobe", "-v", "error", "-count_frames", "-show_streams",
                                      "-of", "json", str(path)])
    streams = json.loads(result)["streams"]
    video = next((stream for stream in streams if stream["codec_type"] == "video"), {})
    size = (video.get("width"), video.get("height"))
    if (size not in ((1344, 756), (1344, 768))
            or Fraction(video.get("avg_frame_rate", "0")) != 24
            or int(video.get("nb_read_frames", 0)) != record["frames"]):
        raise ValueError("The draft must be 1344×756 or 1344×768, 24 fps, with the requested frame count")
    return size, record["with_audio"] and any(s["codec_type"] == "audio" for s in streams)


@torch.no_grad()
def encode_draft(path, record, video_size, has_audio, runtime, device):
    from torch.nn.functional import pad
    from diffusers.modular_pipelines.minimax_h3.packing import (
        MINIMAX_H3_PIXEL_MEAN, MINIMAX_H3_PIXEL_STD, align_num_frames, audio_latent_num_frames,
        patchify_video_latents, video_latent_num_frames,
    )

    width, height = video_size
    frames = record["frames"]
    aligned = align_num_frames(frames)
    num_audio = audio_latent_num_frames(aligned)
    decoded = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0",
                                       "-f", "rawvideo", "-pix_fmt", "rgb24", "-threads", "4", "pipe:1"])
    pixels = torch.from_numpy(np.frombuffer(decoded, dtype=np.uint8).copy().reshape(frames, height, width, 3))
    pixels = pixels.permute(3, 0, 1, 2)[None].to(device=device, dtype=torch.float32).div_(255)
    pixels = pad(pixels, (0, 0, 0, 768 - height, 0, aligned - frames), mode="replicate")
    mean = pixels.new_tensor(MINIMAX_H3_PIXEL_MEAN).view(1, 3, 1, 1, 1)
    std = pixels.new_tensor(MINIMAX_H3_PIXEL_STD).view(1, 3, 1, 1, 1)
    codecs = runtime.Decoders(device, audio=has_audio)
    with torch.autocast(device.type, dtype=torch.float16):
        latent = codecs.vae.encode((pixels - mean) / std).latent_dist.mode().float()
    mean = latent.new_tensor(codecs.vae.config.latents_mean).view(1, 24, 1, 1, 1)
    std = latent.new_tensor(codecs.vae.config.latents_std).view(1, 24, 1, 1, 1)
    rows = patchify_video_latents((latent - mean) / std, (1, 2, 2))
    audio = rows.new_zeros((num_audio * 2, 32))
    sound = None
    if has_audio:
        decoded = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0",
                                           "-f", "f32le", "-ac", "2", "-ar", "32000", "pipe:1"])
        sound = np.frombuffer(decoded, dtype="<f4").reshape(-1, 2).T
        sound = sound[:, :round(frames * 32000 / 24)].copy()
        wave = torch.from_numpy(sound).to(device)
        samples = round(aligned * 32000 / 24)
        wave = pad(wave, (0, max(0, samples - wave.shape[-1])))[:, None, :samples]
        latent_audio = codecs.audio_vae.encode(wave, return_dict=False)[0].mode()
        mean = latent_audio.new_tensor(codecs.audio_vae.config.latents_mean).view(1, 32, 1)
        std = latent_audio.new_tensor(codecs.audio_vae.config.latents_std).view(1, 32, 1)
        latent_audio = (latent_audio - mean) / std
        latent_audio = pad(latent_audio, (0, max(0, num_audio - latent_audio.shape[-1])))
        audio = latent_audio[..., :num_audio].transpose(1, 2).reshape(num_audio * 2, 32).float()
    shape = (video_latent_num_frames(aligned), 48, 84)
    if tuple(latent.shape[-3:]) != shape:
        raise ValueError("Encoded draft latents do not match the source video clock")
    return rows, audio, {"latent_shape": shape, "num_audio": num_audio}, sound


REGENERATION_STEPS = (3, 4, 6, 8)


def shifted_sigma(strength):
    """Map a fraction of the unshifted schedule to the actual latent noise coefficient."""
    if not 0 < strength <= 1:
        raise ValueError("Base noise strength must be in (0, 1]")
    return VIDEO_SHIFT * strength / (1 + (VIDEO_SHIFT - 1) * strength)


def schedule(sigma, steps=3, kind="respace"):
    """Return the shifted video sigmas used with the diagonal Euler update."""
    if not 0 < sigma <= 1:
        raise ValueError("Regeneration sigma must be in (0, 1]")
    if steps not in REGENERATION_STEPS:
        raise ValueError(f"Regeneration forwards must be one of {REGENERATION_STEPS}")
    if kind == "native-tail":
        interior = [shifted_sigma(i / 8) for i in range(7, 0, -1)]
        available = [point for point in interior if point < sigma - 1e-6]
        if len(available) < steps - 1:
            raise ValueError(f"The native 8-step grid has only {len(available)+1} forwards available at sigma {sigma:.4f}")
        return (sigma, *available[-(steps-1):], 0.)
    if kind != "respace":
        raise ValueError(f"Unknown regeneration schedule {kind}")
    raw = sigma / (VIDEO_SHIFT - (VIDEO_SHIFT - 1) * sigma)
    return tuple(shifted_sigma(raw * remaining / steps) if remaining else 0.
                 for remaining in range(steps, -1, -1))


def configured_schedule(args, config):
    base_strength = getattr(args, "upscale_strength", None)
    sigma = args.upscale_sigma if args.upscale_sigma is not None else config["noise_sigma"]
    if base_strength is not None:
        sigma = shifted_sigma(base_strength)
    steps = getattr(args, "upscale_steps", None) or config["denoise_steps"]
    kind = getattr(args, "upscale_schedule", None) or "respace"
    return schedule(sigma, steps, kind), kind, base_strength


@torch.no_grad()
def regenerate(runtime, model, request, rebuilt, audio, sigmas, anchor):
    from torch.nn.functional import avg_pool3d

    video = runtime.scale_noise(rebuilt, 1 - sigmas[0], request.noise[0])
    for index, (sigma, next_sigma) in enumerate(zip(sigmas, sigmas[1:]), 1):
        velocity, _ = request.predict(model, video, audio, 1 - sigma, 1.0)
        if anchor:
            clean = video + sigma * velocity
            delta = request.as_video(rebuilt - clean)
            smooth = avg_pool3d(delta, (1, 5, 5), stride=1, padding=(0, 2, 2), count_include_pad=False)
            velocity = velocity + (anchor / sigma) * request.from_video(smooth)
        video = video + (sigma - next_sigma) * velocity
        runtime.emit("upscale_regenerate", completed_forwards=index, sigma=sigma, next_sigma=next_sigma)
    if not bool(video.isfinite().all()):
        raise FloatingPointError("Regeneration produced nonfinite latents")
    return video


def run(args, base, package, config, source_entry, source_record, video, audio, device,
        *, runtime, load_model, verify_model, decode):
    from conditioning import request_references

    width, padded_height = config["model_canvas"]
    final_width, final_height = config["output_size"]
    high_record = dict(source_record, resolution=[width, padded_height])
    prompt = args.prompt_text
    runtime.WEIGHTS = base
    cache = args.output.parent / "text_cache"
    with TemporaryDirectory(prefix="lynnreal-upscale-") as folder:
        caption = Path(folder) / "repair.txt"
        caption.write_text(repair_caption(prompt))
        repair, _ = text_entry(high_record, caption, cache, base, runtime, torch)
    refs = request_references(args) if args.case == "mixed" else ()
    high = prepare_regeneration(args.case, prompt, refs, high_record, cache, base, runtime, device)
    if high["latent_shape"] != repair["latent_shape"] or high["latent_shape"][0] != source_entry["latent_shape"][0]:
        raise ValueError("Resolution lift changed the draft or reference timeline")
    if high["num_audio"] != source_entry["num_audio"]:
        raise ValueError("Resolution lift changed the draft's audio clock")
    high_crop = (0, 0, final_height, final_width)
    high_record["resolution"] = [final_width, final_height]
    runtime.emit("upscale_conditions", task=args.case, conditioning=high_record["regeneration_conditioning"],
                 tokens=high["sequence_length"],
                 reference_rows=high["layout"].num_condition_video_rows)
    request = runtime.NativeRequest(repair, device, source_record["seed"])
    from diffusers.modular_pipelines.minimax_h3.packing import unpatchify_video_tokens

    source = unpatchify_video_tokens(video, *source_entry["latent_shape"], 24, (1, 2, 2))
    lifted = lift_latent(source, repair["latent_shape"][1:], package / config["latent_upsampler"])
    del source
    lifted_rows = request.from_video(lifted)
    del lifted
    runtime.release_memory()

    roomy = torch.cuda.get_device_properties(device).total_memory >= 120 * 2**30
    residents = args.resident_blocks if args.resident_blocks is not None else (43 if roomy else 18)
    base_recipe = read_json(base / "omni2_config.json")
    model = load_model(base, base_recipe, None, 1, device, residents,
                       configure=lambda role: overlay_reconstruction(role, package / config["reconstruction"]))
    runtime.set_padless(model, repair["layout"].token_tags)
    with torch.no_grad():
        rebuilt, _ = request.predict(model, lifted_rows, torch.zeros_like(audio), 0.0, 1.0)
    if rebuilt.shape != lifted_rows.shape or not bool(rebuilt.isfinite().all()):
        raise FloatingPointError("The one-step reconstruction produced invalid latents")
    del model, request, lifted_rows
    runtime.release_memory()
    runtime.emit("upscale_rebuild", completed_forwards=1, training_step=config["source_reconstruction"])
    if args.upscale_comparison:
        record = dict(high_record, refinement_stage="one_step_rebuild")
        decode(args.output.with_name(args.output.stem + ".rebuild.mp4"), rebuilt, audio, high, high_crop, record)
        runtime.release_memory()

    distill = package.parent / config["distill_lora"]
    _, distill_base, recipe, adapter, rank = verify_model(distill)
    if distill_base != base or recipe["steps"] != 8 or recipe["video_shift"] != VIDEO_SHIFT:
        raise ValueError("Regeneration requires the released Omni 2 eight-step distillation adapter")
    anchor = config["low_frequency_anchor"] if args.upscale_anchor is None else args.upscale_anchor
    scale = config["detail_lora_scale"] if args.upscale_detail_scale is None else args.upscale_detail_scale
    sigmas, kind, base_strength = configured_schedule(args, config)
    steps = len(sigmas) - 1
    if args.resident_blocks is None:
        residents = (36 if roomy else 9) if high["sequence_length"] > 85000 else (43 if roomy else 17)
    configure = (lambda role: add_detail_lora(role, package / config["detail_lora"], base, scale)) if scale else None
    model = load_model(base, recipe, adapter, rank, device, residents, configure=configure)
    runtime.set_padless(model, high["layout"].token_tags)
    request = runtime.NativeRequest(high, device, source_record["seed"])
    regeneration_audio = torch.zeros_like(audio) if args.case in WHITE else audio
    output = regenerate(runtime, model, request, rebuilt, regeneration_audio, sigmas, anchor)
    del model
    runtime.release_memory()
    high_record.update(
        second_pass_steps=1 + steps, reconstruction_forwards=1, regeneration_forwards=steps,
        reconstruction_clock=0.0,
        regeneration_sigmas=list(sigmas), regeneration_schedule=kind, regeneration_base_strength=base_strength,
        low_frequency_anchor=anchor, detail_lora_scale=scale,
        reconstruction_checkpoint=config["source_reconstruction"],
        detail_lora_checkpoint=config["source_detail_lora"] if scale else None,
        regeneration_distillation=config["distill_lora"], refinement_package=package.name,
        resolution_canvas=[width, padded_height], conditioning_packed_tokens=high["sequence_length"],
        audio_policy="preserve_first_stage",
    )
    return output, audio, high, high_crop, high_record
