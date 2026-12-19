"""LynnReal-Omni 2 local inference for standard and Flash H3 checkpoints."""

import argparse
from collections import defaultdict
from functools import partial
import gc
import hashlib
import json
import os
from pathlib import Path

import torch
from safetensors import safe_open
import runtime
from weights import ADAPTER_NAME, BASE_NAME, FLASH3_NAME, FLASH_NAME, embedded_key, load_projections, read_index
from conditioning import REFERENCE_TASKS, WHITE, prepare_entry, request_references, validate_media
from prompt_rewrite import rewrite
from reference import (
    ARCHIVED_TASKS, encode_video, load_adapter, read_json, text_entry,
    write_sampling_receipt, relative_record, run_euler,
)

CODE = Path(__file__).resolve().parent
RELEASE = CODE.parent
MODELS = (BASE_NAME, ADAPTER_NAME, FLASH_NAME, FLASH3_NAME)


def verify_model(supplied):
    package = supplied if supplied.is_absolute() or supplied.exists() else RELEASE / supplied
    package = package.resolve(strict=True)
    recipe = read_json(package / "omni2_config.json")
    adapter, rank = None, 1
    if recipe.get("adapter"):
        adapter = package / recipe["adapter"]
        configuration = read_json(adapter.parent / "adapter_config.json")
        rank = recipe["rank"]
        expected_base = recipe.get("base_model", package.name)
        if (configuration["base_model_name_or_path"], configuration["r"], configuration["lora_alpha"]) != (
            expected_base, rank, rank
        ):
            raise ValueError(f"Adapter base, rank, or scale differs in {adapter.parent}")
        with safe_open(str(adapter), framework="pt", device="cpu") as state:
            if len(state.keys()) != 2 * len(configuration["target_modules"]):
                raise ValueError(f"Incomplete adapter tensor inventory in {adapter}")
    base = package
    if recipe["mode"] == "adapter":
        base = (package.parent / recipe["base_model"])
        if not base.is_dir():
            base = RELEASE / recipe["base_model"]
        base = base.resolve(strict=True)
        base_recipe = read_json(base / "omni2_config.json")
        if base.name != BASE_NAME or base_recipe["backend"] != "standard" or base_recipe["mode"] != "base":
            raise ValueError(f"Expected the Omni 2 standard DiT base at {base}")
    transformer = base / "transformer"
    index = read_index(transformer)
    if any(not (transformer / shard).is_file() for shard in set(index.values())):
        raise FileNotFoundError(f"Incomplete Hugging Face transformer shards in {transformer}")
    if not (transformer / "config.json").is_file():
        raise FileNotFoundError(transformer / "config.json")
    if recipe["backend"] == "flash":
        rank = read_json(transformer / "config.json")["projection_aux_rank"]
        if adapter is not None or sum(embedded_key(key) is not None for key in index) != 624:
            raise ValueError("Expected the complete Flash transformer")
    return package, base, recipe, adapter, rank


def prepared_input(args, package):
    from diffusers.modular_pipelines.minimax_h3.packing import MiniMaxH3PackedSequence

    source = args.prepared_input
    if source is None:
        if not os.environ.get("LYNNREAL_FIXTURES"):
            raise ValueError("Supply --prompt-file, --prepared-input, or LYNNREAL_FIXTURES")
        source = Path(os.environ["LYNNREAL_FIXTURES"]) / package.name / f"{args.case}.pt"
    source = source.resolve(strict=True)
    payload = torch.load(source, map_location="cpu", weights_only=True, mmap=True)
    if payload["version"] != 1:
        raise ValueError(f"Unsupported conditioning format in {source.name}")
    entry, crop, record = payload["entry"], tuple(payload["crop"]), payload["record"]
    entry["layout"] = MiniMaxH3PackedSequence(**entry["layout"])
    if entry["sequence_length"] != entry["layout"].sequence_length:
        raise ValueError(f"Packed sequence length differs in {source.name}")
    entry["source"] = str(source)
    return entry, crop, record


def local_flash_modules(base, attention):
    import flash_transformer
    from solarwm.backends.minimax_h3.optional import H3RuntimeModules

    transformer = base / "transformer"
    config = read_json(transformer / "config.json")
    config.pop("projection_aux_rank", None)
    model = flash_transformer.construct_meta(config)
    by_shard = defaultdict(set)
    for key, name in read_index(transformer).items():
        if embedded_key(key) is None:
            by_shard[name].add(key)
    values = {}
    for name, keys in by_shard.items():
        with safe_open(str(transformer / name), framework="pt", device="cpu") as stream:
            if keys != set(stream.keys()):
                raise ValueError(f"Flash index tensor inventory differs in {name}")
            values.update((key, stream.get_tensor(key)) for key in keys)
    model.load_state_dict(values, strict=True, assign=True)
    if any(value.is_meta for value in (*model.parameters(), *model.buffers())):
        raise RuntimeError("Flash export left unmaterialized tensors")
    model.set_attention_backend(attention)
    return H3RuntimeModules(
        transformer=model.requires_grad_(False),
        transformer_block_cls=flash_transformer.MiniMaxH3TransformerBlock,
        fp32_fsdp_units=tuple(model.get_submodule(name) for name in flash_transformer.FP32_OWNERS),
    )


def pack_flash_once(blocks, device):
    from w8a8 import TARGETS, PackedLinear, weight_quant
    from flash_transformer import flash_quantized_forward

    with torch.no_grad():
        for block in blocks:
            for target in TARGETS:
                layer = block.get_submodule(target)
                base = layer.get_base_layer()
                if getattr(base.forward, "__func__", None) is not flash_quantized_forward:
                    raise ValueError(f"Expected Flash W8A8 projection at {target}")
                weights, scale = weight_quant(base.weight.to(device=device, dtype=torch.float32))
                packed = PackedLinear(weights, scale)
                # Include the empty dtype marker when Accelerate stages nested buffers.
                packed.register_buffer("_dtype_token", packed.weight, persistent=True)
                layer.base_layer = packed.to("cpu")


def load_model(base, recipe, adapter, rank, device, residents, *, configure=None):
    from accelerate import cpu_offload
    from solarwm.backends.minimax_h3.optional import load_transformer

    flash = recipe["backend"] == "flash"
    if flash and recipe["steps"] == 3:
        import determinism
        determinism.enable(runtime)
    runtime.load_runtime()
    backend, attention = runtime.inference_attention(device)
    torch.manual_seed(42)
    torch.cuda.manual_seed_all(42)
    if flash:
        modules = local_flash_modules(base, backend)
    else:
        modules = load_transformer(dict(
            checkpoint_path=str(base), torch_dtype="bfloat16",
            attention_backend=backend, local_files_only=True,
        ), device="cpu")
    role = runtime.prepare_inference_role(modules.transformer, rank, device, flash)
    if flash:
        load_projections(role, base / "transformer", torch)
    elif adapter is not None:
        load_adapter(role, adapter, torch)
    if configure is not None:
        configure(role)
    model = role["model"]
    blocks = runtime.find_training_recompute_blocks(model)
    if len(blocks) != (42 if flash else 50):
        raise ValueError("Checkpoint transformer block count differs from the variant")
    model.to("cpu")
    core = next(unit for unit in model.modules() if isinstance(unit, runtime.h3.MiniMaxH3Transformer3DModel))
    if flash:
        if recipe["steps"] == 3:
            core.fast_adaln = core.fp32_adaln = True
        if recipe["steps"] == 30:
            pack_flash_once(blocks, device)
    for name, child in core.named_children():
        if name != "transformer_blocks":
            child.to(device)
    for i, block in enumerate(blocks):
        block.set_training_feed_forward_chunking(runtime.CHUNK_TOKENS, runtime.CHUNK_THRESHOLD)
        block._training_ff_assembly = "split_cat"
        block._training_adaln_lookup = "index_select"
        if i < residents:
            block.to(device)
        else:
            cpu_offload(block, execution_device=device, preload_module_classes=[type(block).__name__],
                        offload_buffers=flash and recipe["steps"] == 30)
    return model


def custom_input(args, base, runtime, device):
    refs = request_references(args)
    reuse_white_draft = args.upscale_draft is not None and args.case in WHITE
    details = [] if reuse_white_draft and not refs else validate_media(args.case, refs)
    if not args.prompt_file:
        raise ValueError("Custom sampling requires --prompt-file")
    prompt = args.prompt_text
    if not prompt:
        raise ValueError("Prompt is empty")
    frames = 120 if args.frames is None else args.frames
    width = 1344 if args.width is None else args.width
    height = 768 if args.height is None else args.height
    if not 2 <= frames <= 362 or min(width, height) < 32 or width % 32 or height % 32:
        raise ValueError("Use 2–362 frames and positive width/height multiples of 32")
    record = dict(frames=frames, resolution=[width, height], fps="24", seed=0, references=details,
                  prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
                  with_audio=not args.case.startswith("white-"))
    crop = 0, 0, height, width
    if args.dry_run or args.upscale_draft is not None:
        return None, crop, record
    if args.case == "t2v":
        entry, crop = text_entry(record, prompt,
                                 args.output.parent / "text_cache", base, runtime, torch)
    else:
        entry, crop = prepare_entry(args.case, refs, prompt, record, base, runtime, device,
                                    pose_lead_frames=args.pose_lead_frames)
    return entry, crop, record


def resident_blocks(args, recipe, device):
    if args.resident_blocks is not None:
        return args.resident_blocks
    roomy = torch.cuda.get_device_properties(device).total_memory >= 120 * 2**30
    if recipe["backend"] == "standard":
        if getattr(args, "stream_mode", None) == "latent" and roomy:
            return {"t2v": 44, "ti2v": 36, "ref-image": 34, "ref-video": 34}.get(args.case, 32)
        if getattr(args, "stream_mode", None) == "v2v" and roomy:
            return 44 if args.case == "t2v" else 34
        return (38 if roomy else 12) if args.case == "mixed" else (50 if roomy else 24)
    return 42 if roomy else (22 if args.case == "mixed" else 28)


def sample(args):
    package, base, recipe, adapter, rank = verify_model(args.weights)
    exact_projections = getattr(args, "exact_projections", None)
    if exact_projections is None:
        exact_projections = bool(recipe.get("projection_state"))
    projection_state = recipe.get("projection_state") if exact_projections else None
    configure = None
    loaded_rank = rank
    if exact_projections:
        if not projection_state or adapter is None or recipe["backend"] != "standard" or recipe["steps"] != 8:
            raise ValueError("The exact projection state applies to the eight-step adapter")
        from projection_precision import configure_projections, projection_configuration

        loaded_rank, files = projection_configuration(package, projection_state, rank)
        configure = partial(configure_projections, adapter=adapter, rank=loaded_rank, files=files)
    upscale_package = upscale_config = None
    if args.upscale is not None:
        import upscale

        upscale_package, upscale_config = upscale.configuration(args.upscale, RELEASE, base)
        planned_sigmas, planned_schedule, planned_strength = upscale.configured_schedule(args, upscale_config)
    runtime.WEIGHTS = base
    custom = (args.prompt_file or args.ref or args.first_image or args.last_image
              or any(v is not None for v in (args.frames, args.width, args.height))
              or args.case not in ARCHIVED_TASKS)
    device = torch.device("cuda", 0)
    if not args.dry_run:
        if torch.cuda.device_count() != 1:
            raise RuntimeError("Select one GPU with CUDA_VISIBLE_DEVICES")
        torch.cuda.set_device(device)
    prompt_record = {}
    if args.prompt_file:
        original = args.prompt_file.read_text().strip()
        if not original:
            raise ValueError("Prompt is empty")
        args.prompt_text = original
        if args.prompt_rewrite:
            args.prompt_text = rewrite(original, args.case, request_references(args), args.frames or 120)
        prompt_record["prompt_rewrite"] = dict(
            enabled=args.prompt_rewrite, applied=args.prompt_text != original,
            original_sha256=hashlib.sha256(original.encode()).hexdigest(),
        )
        if args.prompt_text != original and not (args.dry_run or args.prepare_only):
            effective = args.output.with_suffix(".prompt.txt")
            effective.parent.mkdir(parents=True, exist_ok=True)
            effective.write_text(args.prompt_text + "\n")
            prompt_record["effective_prompt"] = effective.name
    stream_mode = getattr(args, "stream_mode", None)
    if getattr(args, "pose_window_frames", None) is not None or stream_mode in {"v2v", "latent"}:
        record = dict(model=package.name,package=str(package),base=str(base),task=args.case,
                      adapter=str(adapter) if adapter else None,adapter_rank=rank if adapter else None,
                      forwards=recipe["steps"],second_pass_steps=0,video_shift=recipe["video_shift"],
                      audio_shift=recipe["audio_shift"],anyflow_gate=recipe["anyflow_gate"],
                      seed=0 if args.seed is None else args.seed,lossless_rgb=args.lossless_rgb)
        if projection_state:
            record.update(projection_state=projection_state,effective_adapter_rank=loaded_rank)
        record.update(prompt_record)

        def load():
            return load_model(base,recipe,None if configure else adapter,loaded_rank,device,
                              resident_blocks(args,recipe,device),configure=configure)

        if stream_mode in {"v2v", "latent"}:
            if recipe["backend"] != "standard" or recipe["steps"] != 8:
                raise ValueError("V2V streaming uses the standard Omni 2 eight-step distillation bundle")
            if stream_mode == "latent":
                from latent_stream import sample_latent
                return sample_latent(args, base, device, record, load)
            from v2v_stream import sample_v2v
            return sample_v2v(args,base,device,record,load)

        from continuous_pose import sample_continuous

        def decode(video,audio,entry,crop,details):
            return decode_sample(args.output,video,audio,entry,crop,details,base,device,pixel_block=34)

        return sample_continuous(args,base,runtime,device,record,load,decode)
    if custom and args.prepared_input:
        raise ValueError("Prepared inputs carry their own media, prompt and geometry")
    if custom:
        entry, crop, record = custom_input(args, base, runtime, device)
    else:
        entry, crop, record = prepared_input(args, package)
    record.update(prompt_record)
    record.update(model=package.name, package=str(package), base=str(base), task=args.case,
                  adapter=str(adapter) if adapter else None, adapter_rank=rank if adapter else None,
                  forwards=recipe["steps"], second_pass_steps=0, video_shift=recipe["video_shift"],
                  audio_shift=recipe["audio_shift"], anyflow_gate=recipe["anyflow_gate"],
                  seed=record["seed"] if args.seed is None else args.seed)
    if projection_state:
        record.update(projection_state=projection_state, effective_adapter_rank=loaded_rank)
    if getattr(args, "lossless_rgb", False):
        record["lossless_rgb"] = True
    if args.upscale_draft is not None:
        draft_size, has_audio = upscale.inspect_draft(args.upscale_draft, record)
        record.update(forwards=0, with_audio=has_audio, source_draft=str(args.upscale_draft.resolve()))
    if entry is not None:
        if (entry["output_frames"], (crop[3], crop[2])) != (record["frames"], tuple(record["resolution"])):
            raise ValueError("Prepared sample geometry differs from the requested sample")
        record.update(packed_tokens=entry["sequence_length"], input_cache=entry["source"])
    if upscale_package is not None and record["resolution"] != [1344, 768]:
        raise ValueError("Use the trained 1344x768 padded draft canvas for native 1080p regeneration")
    if upscale_package is not None:
        record.update(requested_upscale=upscale_package.name, planned_regeneration_sigmas=planned_sigmas,
                      planned_regeneration_schedule=planned_schedule, planned_regeneration_base_strength=planned_strength)
    print(json.dumps(relative_record(record, args.output.parent), ensure_ascii=False), flush=True)
    if args.dry_run or args.prepare_only:
        return
    sound = None
    if args.upscale_draft is not None:
        video, audio, entry, sound = upscale.encode_draft(
            args.upscale_draft, record, draft_size, has_audio, runtime, device
        )
        runtime.release_memory()
    else:
        model = load_model(base, recipe, None if configure else adapter, loaded_rank, device, resident_blocks(args,recipe,device),
                           configure=configure)
        video, audio = run_euler(args.case, model, entry, record, device, runtime, torch)
        del model
        gc.collect()
        torch.cuda.empty_cache()
    if upscale_package is not None:
        if args.upscale_comparison and args.upscale_draft is None:
            draft_record = dict(record, resolution=[1344, 756], refinement_stage="draft")
            decode_sample(args.output.with_name(args.output.stem + ".draft.mp4"),
                          video, audio, entry, (0, 0, 756, 1344), draft_record, base, device)
        video, audio, entry, crop, record = upscale.run(
            args, base, upscale_package, upscale_config, entry, record, video, audio, device,
            runtime=runtime, load_model=load_model, verify_model=verify_model,
            decode=lambda path, v, a, e, c, r: decode_sample(
                path, v, a, e, c, r, base, device, tile=True, source_sound=sound
            ),
        )
    decode_sample(args.output, video, audio, entry, crop, record, base, device,
                  tile=upscale_package is not None, source_sound=sound)


def encode_rgb(pixels):
    if not bool(pixels.isfinite().all()):
        raise FloatingPointError("Decoded video contains non-finite values")
    return (pixels * 255).round().to(torch.uint8).contiguous().cpu()


def decode_sample(output, video, audio, entry, crop, record, base, device, *, tile=False,
                  source_sound=None, pixel_block=None):
    record.update(video_latent_sha256=latent_digest(video), audio_latent_sha256=latent_digest(audio))
    runtime.WEIGHTS = base
    decoder = runtime.Decoders(device, audio=record["with_audio"] and source_sound is None)
    if tile:
        decoder.vae.enable_tiling()
    y, x, height, width = crop
    with torch.no_grad():
        if pixel_block is None:
            pixels = decoder.video(video, entry)[0, :, :, y:y+height, x:x+width].permute(1, 2, 3, 0)
            frames = encode_rgb(pixels).numpy()
        else:
            raw = decoder.raw_video(video, entry)[:, :, :, y:y+height, x:x+width]
            frames = torch.empty((record["frames"], height, width, 3), device="cpu", dtype=torch.uint8)
            if raw.shape[2] != len(frames):
                raise ValueError("The video decoder returned a different number of frames")
            for start in range(0,len(frames),pixel_block):
                end = min(len(frames),start+pixel_block)
                pixels = decoder.video_pixels(raw[:, :, start:end])[0].permute(1, 2, 3, 0)
                frames[start:end].copy_(encode_rgb(pixels))
            frames = frames.numpy()
        sound = decoder.audio(audio, entry).cpu().numpy() if decoder.audio_vae is not None else source_sound
    output.parent.mkdir(parents=True, exist_ok=True)
    encode_video(output, frames, sound, record)
    write_sampling_receipt(output, record)
    print(output, flush=True)


def latent_digest(value):
    return hashlib.sha256(value.detach().cpu().contiguous().view(torch.uint8).numpy()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", dest="case", choices=(*ARCHIVED_TASKS, *REFERENCE_TASKS), required=True)
    parser.add_argument("--weights", type=Path, default=Path(BASE_NAME), help="Release name or model directory")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--lossless-rgb", action="store_true",
                        help="Save lossless RGB H.264 for frame-level comparisons")
    parser.add_argument("--exact-projections", action=argparse.BooleanOptionalAction, default=None,
                        help="Use the packaged BF16 projection state when available. "
                             "--no-exact-projections uses the standalone adapter.")
    parser.add_argument("--prompt-file", type=Path)
    parser.add_argument("--prompt-rewrite", action=argparse.BooleanOptionalAction, default=True,
                        help="Structure natural-language prompts locally in the H3 format")
    parser.add_argument("--prepared-input", type=Path)
    parser.add_argument("--ref", action="append", default=[], metavar="KIND:PATH")
    parser.add_argument("--first-image", type=Path)
    parser.add_argument("--last-image", type=Path)
    parser.add_argument("--frames", type=int)
    parser.add_argument("--width", type=int)
    parser.add_argument("--height", type=int)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--pose-lead-frames", type=int, default=0, metavar="FRAMES",
                        help="Advance an aligned pose reference on the 24 fps input clock")
    parser.add_argument("--stream-window-frames", "--pose-window-frames", dest="pose_window_frames",
                        type=int, metavar="FRAMES", help="Sample each overlapping window once")
    parser.add_argument("--stream-overlap-frames", "--pose-overlap-frames", dest="pose_overlap_frames",
                        type=int, metavar="FRAMES", help="Reuse this overlap at every denoising step, default 34")
    parser.add_argument("--stream-prompts", type=Path, metavar="JSON",
                        help="Use one caption per window from a JSON list")
    parser.add_argument("--stream-texture", action=argparse.BooleanOptionalAction, default=True,
                        help="Limit texture drift in continuation windows after a single visual reference")
    parser.add_argument("--stream-mode", choices=("auto", "latent", "overlap", "v2v"),
                        help="Base 8 auto selects latent continuation for T2V, guide-only pose, "
                             "a single opening image or one reference video; otherwise use overlap")
    parser.add_argument("--stream-audio-overlap", type=int, metavar="LATENTS",
                        help="Audio history per stereo channel in V2V mode (default 20, 0.5 s)")
    parser.add_argument("--stream-history-noise", type=float, metavar="FRACTION",
                        help="Jointly denoise V2V history at this noise fraction (default 0, fixed history)")
    parser.add_argument("--pose-start-delay-frames", type=int, default=0, choices=range(-8,9),
                        help="Offset the initial pose reference, then return to the regular input clock")
    parser.add_argument("--pose-seam-retries", type=int, choices=(0,), default=0, help=argparse.SUPPRESS)
    parser.add_argument("--resident-blocks", type=int, choices=range(51), metavar="0–50")
    parser.add_argument("--upscale", nargs="?", type=Path, const=Path("Lynnreal-Omni-2-upscale-Regenerate"),
                        help="Lift the draft, reconstruct once, and regenerate native 1080p in three steps")
    parser.add_argument("--upscale-draft", type=Path, metavar="MP4",
                        help="Reuse a previously rendered 1344x756 or 1344x768 draft")
    noise = parser.add_mutually_exclusive_group()
    noise.add_argument("--upscale-sigma", type=float, metavar="SIGMA",
                       help="Actual noise coefficient after the video shift")
    noise.add_argument("--upscale-strength", type=float, metavar="FRACTION",
                       help="Unshifted fraction of the video noise schedule")
    parser.add_argument("--upscale-steps", type=int, choices=(3, 4, 6, 8),
                        help="Override the 1080p regeneration forwards")
    parser.add_argument("--upscale-schedule", choices=("respace", "native-tail"),
                        help="Use uniform unshifted intervals or the trained eight-step tail")
    parser.add_argument("--upscale-anchor", type=float, metavar="WEIGHT")
    parser.add_argument("--upscale-detail-scale", type=float, metavar="SCALE")
    parser.add_argument("--upscale-comparison", action="store_true",
                        help="Save the draft and one-step reconstruction alongside the final video")
    check = parser.add_mutually_exclusive_group()
    check.add_argument("--dry-run", action="store_true", help="Validate model manifest and media on CPU")
    check.add_argument("--prepare-only", action="store_true", help="Encode and inspect reference rows on GPU")
    args = parser.parse_args()
    if args.output is None:
        args.output = Path("output") / args.weights.name / args.case / "video.mp4"
    args.output = args.output.resolve()
    if args.output.suffix.lower() != ".mp4":
        parser.error("--output requires an MP4 path")
    if args.seed is not None and not 0 <= args.seed < 2**63:
        parser.error("--seed must be in [0, 2^63)")
    if args.stream_mode == "auto":
        plain = (args.case == "t2v" and not args.ref) or (
            args.case in {"hand-pose", "body-pose"} and len(args.ref) == 1
            and args.ref[0].startswith("aligned-video:")
        )
        if args.case == "ti2v":
            plain = not args.last_image and (bool(args.first_image) or (
                len(args.ref) == 1 and args.ref[0].startswith("image:")
            ))
        elif args.case in {"ref-image", "ref-video"}:
            kind = "image:" if args.case == "ref-image" else "video:"
            plain = len(args.ref) == 1 and args.ref[0].startswith(kind)
        use_latents = (
            plain and args.weights.name == ADAPTER_NAME and args.prompt_file and not args.prepare_only
            and not args.stream_prompts and not args.pose_lead_frames and not args.pose_start_delay_frames
            and args.pose_window_frames is None and args.pose_overlap_frames is None
            and (args.frames is None or args.frames % 120 == 0)
        )
        args.stream_mode = "latent" if use_latents else "overlap"
    if args.stream_mode == "overlap" and args.pose_window_frames is None:
        args.pose_window_frames = 136
    if args.stream_mode in {"v2v", "latent"}:
        from v2v_stream import AUDIO_LATENTS, CHUNK_FRAMES, V2V_TASKS

        tasks = V2V_TASKS
        if args.stream_mode == "latent":
            tasks = (*tasks, "ti2v", "ref-image", "ref-video")
        if (args.case not in tasks or not args.prompt_file or args.prepared_input or args.upscale
                or args.pose_window_frames is not None or args.pose_overlap_frames is not None
                or args.stream_prompts or args.pose_start_delay_frames or args.prepare_only):
            parser.error(f"{args.stream_mode} streaming takes one prompt and supports: {', '.join(tasks)}")
        if args.stream_mode == "latent":
            if args.pose_lead_frames or args.stream_history_noise not in (None, 0) or args.stream_audio_overlap not in (None, 65):
                parser.error("Latent streaming uses aligned pose, clean history and 65 audio latents per channel")
            args.stream_audio_overlap = 65
            if args.frames is None:
                args.frames = CHUNK_FRAMES
        args.frames = 2 * CHUNK_FRAMES if args.frames is None else args.frames
        if args.frames < CHUNK_FRAMES or args.frames % CHUNK_FRAMES:
            parser.error(f"{args.stream_mode} --frames must be a positive multiple of {CHUNK_FRAMES}")
        args.stream_audio_overlap = 20 if args.stream_audio_overlap is None else args.stream_audio_overlap
        args.stream_history_noise = 0.0 if args.stream_history_noise is None else args.stream_history_noise
        if not 0 <= args.stream_audio_overlap <= AUDIO_LATENTS:
            parser.error(f"--stream-audio-overlap must be in [0, {AUDIO_LATENTS}]")
        if not 0 <= args.stream_history_noise <= 1:
            parser.error("--stream-history-noise must be in [0, 1]")
    elif args.stream_audio_overlap is not None or args.stream_history_noise is not None:
        parser.error("V2V overlap and history options require --stream-mode v2v")
    if args.pose_window_frames is not None:
        from continuous_pose import STREAM_TASKS, window_plan

        if (args.case not in STREAM_TASKS or not args.prompt_file or args.prepared_input
                or args.upscale is not None):
            parser.error("Streaming requires a T2V, TI2V, ref-image, ref-video, mixed, pose or white-render prompt and direct decoding")
        if args.pose_overlap_frames is None:
            args.pose_overlap_frames=34
        try:
            window_plan(args.frames if args.frames is not None else 120,args.pose_window_frames,args.pose_overlap_frames)
        except ValueError as error:
            parser.error(str(error))
    elif args.pose_overlap_frames is not None:
        parser.error("--stream-overlap-frames requires --stream-window-frames")
    if args.stream_prompts and args.pose_window_frames is None:
        parser.error("--stream-prompts requires --stream-window-frames")
    if args.pose_start_delay_frames and args.pose_window_frames is None:
        parser.error("--pose-start-delay-frames requires --pose-window-frames")
    if args.pose_lead_frames and (
        (args.pose_window_frames is None and args.case not in {"body-pose", "hand-pose"})
        or abs(args.pose_lead_frames) > 8
    ):
        parser.error("--pose-lead-frames accepts -8 to 8 for body-pose and hand-pose")
    if args.upscale is not None:
        from upscale import TASKS

        if args.case not in TASKS or not args.prompt_file or args.prepared_input:
            parser.error("--upscale requires --prompt-file and supports T2V, white and mixed")
        if args.upscale_draft and args.prepare_only:
            parser.error("--upscale-draft supports production sampling and --dry-run")
        if args.upscale_sigma is not None and not 0 < args.upscale_sigma <= 1:
            parser.error("--upscale-sigma must be in (0, 1]")
        if args.upscale_strength is not None and not 0 < args.upscale_strength <= 1:
            parser.error("--upscale-strength must be in (0, 1]")
        if args.upscale_anchor is not None and not 0 <= args.upscale_anchor <= 1:
            parser.error("--upscale-anchor must be in [0, 1]")
        if args.upscale_detail_scale is not None and not 0 <= args.upscale_detail_scale <= 2:
            parser.error("--upscale-detail-scale must be in [0, 2]")
    elif args.upscale_comparison or any(v is not None for v in (
        args.upscale_draft, args.upscale_sigma, args.upscale_strength, args.upscale_steps, args.upscale_schedule,
        args.upscale_anchor, args.upscale_detail_scale
    )):
        parser.error("Upscale tuning options require --upscale")
    torch.set_num_threads(int(os.getenv("OMP_NUM_THREADS", "4")))
    sample(args)


if __name__ == "__main__":
    main()
