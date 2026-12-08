import argparse
from contextlib import contextmanager
import hashlib
import json
import re
import tempfile
from datetime import timedelta
from pathlib import Path
from time import monotonic
from types import SimpleNamespace

from .placement import GIB, constrained_inference, free_ram, module_bytes, pin_offload_blocks, residence
from .state import DISTILL_MODELS, MODEL, Store, config, read, write


def frame_sizes(short, aspect_ratio):
    from .state import ASPECTS

    rw, rh = ASPECTS[aspect_ratio]
    width = round(short * rw / min(rw, rh) / 2) * 2
    height = round(short * rh / min(rw, rh) / 2) * 2
    return (width, height), ((width + 31) // 32 * 32, (height + 31) // 32 * 32)


def request_item(path, request):
    short = request["height"]
    (width, height), (native_width, native_height) = frame_sizes(short, request.get("aspect_ratio", "16:9"))
    left, top = (native_width - width) // 2, (native_height - height) // 2
    mode = request["mode"]
    pin_reference_start = request.get("_pin_reference_start", False)
    if pin_reference_start and (mode not in {"ref2v", "edit"} or len(request["references"]) < 2
                                or request["references"][0]["kind"] != "image"):
        raise ValueError("A pinned reference shot requires an opening image and a separate reference")
    references = [{"path": str(path.parent / item["name"])} for item in request["references"]]
    aligned = [index for index, item in enumerate(request["references"])
               if mode in {"white", "edit"} and item["kind"] == "video"]
    preview_reference_edge = request.get("_preview_reference_edge")
    if preview_reference_edge is not None and (
        mode != "ref2v"
        or not any(row["kind"] == "image" for row in request["references"])
        or any(row["kind"] not in {"image", "audio"} for row in request["references"])
        or type(preview_reference_edge) is not int or not 256 <= preview_reference_edge <= short
    ):
        raise ValueError("Reference sizing requires images and supports optional audio")
    frames = round(24 * request["seconds"])
    set_anchor = action_anchor = None
    if "_set_anchor" in request:
        from .set_anchor import request_files

        if mode not in {"i2v", "ref2v", "edit"} or not references:
            raise ValueError("Set anchoring requires a conditioned take")
        set_anchor = request_files(path.parent, request["_set_anchor"], frames)
    if "_action_anchor" in request:
        from .action_anchor import request_files

        if mode not in {"i2v", "ref2v", "edit"} or not references:
            raise ValueError("Action guidance requires a conditioned take")
        action_anchor = request_files(path.parent, request["_action_anchor"], frames)
    dialogue_window = None
    if "_dialogue_window" in request:
        from .dialogue_anchor import request_window

        dialogue_window = request_window(path.parent, request["_dialogue_window"], frames, mode,
                                         request["references"])
    return dict(id=path.parent.name, mode="ref2v" if mode in {"white", "edit"} else mode, request_mode=mode,
                prompt=request["prompt"],
                native_resolution=(native_width, native_height), frames=frames,
                aligned_indices=aligned, references=references, crop=(left, top, left + width, top + height),
                seed=request["seed"], **({"pin_reference_start": True} if pin_reference_start else {}),
                **({"reference_image_short_edge": preview_reference_edge} if preview_reference_edge is not None else {}),
                **({"set_anchor": set_anchor} if set_anchor is not None else {}),
                **({"action_anchor": action_anchor} if action_anchor is not None else {}),
                **({"dialogue_window": dialogue_window} if dialogue_window is not None else {}))


@contextmanager
def native_audio_references(tdm, item):
    if not any(Path(ref["path"]).suffix.lower() == ".wav" for ref in item.get("references", ())):
        yield
        return
    from diffusers.modular_pipelines.minimax_h3 import MiniMaxH3Reference

    original = tdm.references

    def references(paths):
        return [MiniMaxH3Reference(audio=str(Path(path).resolve(strict=True)))
                if Path(path).suffix.lower() == ".wav" else original((path,))[0] for path in paths]

    tdm.references = references
    try:
        yield
    finally:
        tdm.references = original


@contextmanager
def tiled_reference_codec(tdm, enable):
    if not enable:
        yield
        return
    original = tdm.Decoders

    def decoders(*args, **kwargs):
        result = original(*args, **kwargs)
        result.vae.enable_tiling()
        return result

    tdm.Decoders = decoders
    try:
        yield
    finally:
        tdm.Decoders = original


def profiled_head_geometry(item, encoder, preferred=None, *, backend=None, paired_steps=None):
    if not item.get("native_resolution"):
        return False
    frames = item["frames"]
    if item.get("mode") != "t2v":
        request_mode = item.get("request_mode", item.get("mode"))
        if not (request_mode and preferred and preferred.get("matched_request_mode") == request_mode
                and preferred.get("matched_frame_count") == frames):
            return False
        backends = preferred.get("text_encoder_backends", {"bf16": ("bf16",)}).get(encoder, ())
        return bool(backends and (backend is None or backend in backends)
                    and (paired_steps is None or paired_steps == preferred.get("encoder_paired_steps", 0)))
    if encoder != "bf16":
        return False
    return ((frames == 96 and tuple(item["native_resolution"]) in ((1280, 736), (1920, 1088)))
            or (preferred is not None and preferred.get("matched_frame_count") == frames))


def head_profiles(settings, dit):
    default = settings.get("bf16_head_profiles", {}) if dit == "bf16" else {}
    configured = settings.get("qkv_head_profiles", {}).get(dit)
    return default if configured is None else configured


def head_resolution_profile(profiles, gpu, item):
    shared = profiles.get(gpu, {})
    resolution = "x".join(map(str, item.get("native_resolution") or ()))
    shape = shared.get("by_resolution", {}).get(resolution, {})
    preferred = dict(shared, **shape)
    frames = item.get("frames")
    request_mode = item.get("request_mode", item.get("mode"))
    if request_mode not in {None, "t2v"}:
        specific = shape.get("by_request_mode", {}).get(request_mode, {})
        duration = specific.get("by_frames", {}).get(str(frames))
        if duration:
            preferred.update(specific)
            preferred.update(duration, matched_frame_count=frames, matched_request_mode=request_mode)
        return preferred
    duration = shape.get("by_frames", {}).get(str(frames))
    if duration:
        preferred.update(duration, matched_frame_count=frames)
    return preferred


def automatic_head_groups(settings, profile, item):
    dit = profile.get("dit", "bf16")
    if (profile.get("parallel_mode", settings.get("parallel_mode")) != "heads"
            or not profile.get("parallel_ffn", settings.get("parallel_ffn", False))
            or profile.get("parallel_qkv") is False
            or (dit != "bf16" and not profile.get("preserve_attention", False))):
        return {}
    profiles = head_profiles(settings, dit)
    groups = {}
    ada = "NVIDIA GeForce RTX 4090"
    for gpu in sorted(set(profiles) | {ada}):
        current = head_resolution_profile(profiles, gpu, item)
        if not profiled_head_geometry(item, profile.get("encoder", "bf16"), current):
            continue
        sizes = current.get("auto_device_counts")
        if sizes is None and gpu == ada and item["mode"] == "t2v" and tuple(item["native_resolution"]) == (1280, 736):
            sizes = (2,) if dit == "bf16" or profiles.get(gpu) else ()
        if gpu == ada and not settings.get("ada_head_parallel", True):
            continue
        if sizes:
            min_memory = current.get("min_gpu_memory_gib", 46 if gpu == ada else 0)
            groups[gpu] = sizes, min_memory
    return groups


def conditioned_head_options(settings, profile, item, *, gpu, encoder, world, conservative):
    if (world < 2 or conservative
            or profile.get("sequence_parallel", settings.get("sequence_parallel")) != "auto"
            or profile.get("parallel_mode", settings.get("parallel_mode")) != "heads"):
        return profile
    preferred = head_resolution_profile(head_profiles(settings, profile.get("dit", "bf16")), gpu, item)
    if (preferred.get("matched_request_mode") and world in preferred.get("auto_device_counts", ())
            and profiled_head_geometry(item, profile.get("encoder", "bf16"), preferred, backend=encoder,
                                       paired_steps=profile.get("encoder_nvfp4_late_steps", 0))):
        return dict(preferred.get("runtime_options", {}), **profile)
    return profile


def verified_norm_geometry(item, profile, gpu):
    if (gpu != "NVIDIA GeForce RTX 4090" or item.get("mode") != "t2v" or item.get("frames") != 96
            or item.get("references") or profile.get("encoder", "bf16") != "bf16"):
        return False
    resolution = item["native_resolution"]
    dit = profile.get("dit", "bf16")
    return (resolution == (960, 544) and dit in {"bf16", "fp8"}) or (resolution == (1280, 736) and dit == "bf16")


def conditioning_directory(path, settings):
    directory = path.parent / "conditioning"
    cache_root = settings.get("conditioning_cache_dir")
    if not cache_root:
        return directory
    for job in path.parents:
        if job.parent.name != "jobs" or not re.fullmatch("[0-9a-f]{32}", job.name):
            continue
        state = job / "state.json"
        if state.is_file():
            owner = read(state)["owner"]
            if re.fullmatch("[0-9a-f]{64}", owner):
                return Path(cache_root) / owner
            return job / "conditioning"
        break
    return directory


def packed_precision_steps(profile, key, steps, enabled):
    requested = profile.get(key)
    if requested is None:
        return None
    if (not enabled or not isinstance(requested, (list, tuple))
            or any(type(step) is not int or not 0 <= step < steps for step in requested)):
        raise ValueError(f"{key} requires a packed DiT and valid denoising steps")
    return frozenset(requested)


def paired_encoder_profile(profile, settings, item, *, encoder, gpu, memory_gib, fixture):
    """Apply a measured conditioning schedule to automatic precision requests."""
    if (profile.get("encoder") != "nvfp4-auto" or fixture is not None
            or any(key in profile for key in ("encoder_nvfp4_late_steps", "encoder_nvfp4_output_fraction",
                                              "encoder_projection_correction", "encoder_fit_scales",
                                              "encoder_fp4_residual"))):
        return profile
    request_mode = item.get("request_mode", item["mode"])
    model = profile.get("model", MODEL)
    dit = profile.get("dit", "bf16")
    for option in settings.get("paired_encoder_profiles", ()):
        models = option.get("models")
        matches_model = model in models if models is not None else model not in DISTILL_MODELS
        if (option["gpu"] == gpu and option["encoder"] == encoder and request_mode in option["modes"]
                and matches_model
                and dit in option.get("dits", (dit,))
                and memory_gib >= option["min_gpu_memory_gib"]
                and tuple(item["native_resolution"]) == tuple(option["native_resolution"])
                and item["frames"] == option["frames"]):
            return dict(profile, **option["profile"])
    return profile


def load_pruned_base(checkpoint, torch, pruned=None, *, temporal_only=False, packed=None, cast_temporal=False):
    from collections import defaultdict

    from accelerate import init_empty_weights
    from safetensors import safe_open
    from solarwm.backends.minimax_h3.model import SolarMiniMaxH3Transformer3DModel
    from solarwm.backends.minimax_h3.optional import H3_FP32_PARAMETER_NAMES

    from .temporal import is_temporal

    directory = checkpoint / "transformer"
    with init_empty_weights(include_buffers=False):
        model = SolarMiniMaxH3Transformer3DModel.from_config(read(directory / "config.json"))
    expected = model.state_dict()
    mapping = read(directory / "diffusion_pytorch_model.safetensors.index.json")["weight_map"]
    if expected.keys() != mapping.keys():
        raise ValueError("DiT checkpoint key set differs from the model")
    shards = defaultdict(set)
    for key, shard in mapping.items():
        shards[shard].add(key)
    skipped = {key for key in mapping if is_temporal(key) != temporal_only}
    values = {}
    storage = directory if pruned is None else pruned / "transformer"
    for name, keys in shards.items():
        active = keys - skipped
        if not active:
            continue
        if packed is not None:
            packed.load_shard(name, active, expected, values, torch, H3_FP32_PARAMETER_NAMES)
            continue
        with safe_open(str(storage / name), framework="pt", device="cpu") as tensors:
            if set(tensors.keys()) != (keys if pruned is None else active):
                raise ValueError("DiT shard keys differ from the checkpoint index")
            for key in active:
                tensor = tensors.get_tensor(key)
                dtype = torch.float32 if key in H3_FP32_PARAMETER_NAMES else torch.bfloat16
                if cast_temporal and temporal_only:
                    tensor = tensor.to(dtype=dtype)
                if tensor.dtype != dtype or tensor.shape != expected[key].shape:
                    raise ValueError(f"DiT checkpoint tensor has wrong dtype or shape: {key}")
                values[key] = tensor
    result = model.load_state_dict(values, strict=False, assign=True)
    if set(result.missing_keys) != skipped or result.unexpected_keys:
        raise ValueError("Pruned DiT checkpoint differs from the model")
    return model


class TimestepCacheError(RuntimeError):
    pass


def load_dit(checkpoint, device, tdm, torch, infer, *, meta_lora=False, schedule=None, pruned=None,
             temporal_only=False, adapter_path=None, adapter_rank=384, packed=None, cast_temporal=False,
             attention_mode="auto"):
    from peft import LoraConfig, get_peft_model
    from peft.tuners.lora import torchao as optional_torchao
    from solarwm.backends.minimax_h3.optional import load_transformer

    torch.manual_seed(42)
    torch.cuda.manual_seed_all(42)
    with torch.enable_grad():
        try:
            backend, report = tdm.training_attention(attention_mode)
        except torch.cuda.OutOfMemoryError:
            raise
        except RuntimeError:
            print("Warning: fused attention unavailable. Using PyTorch SDPA.", flush=True)
            backend, report = tdm.training_attention("native")
    if schedule or temporal_only:
        model = load_pruned_base(checkpoint, torch, pruned, temporal_only=temporal_only,
                                 packed=packed, cast_temporal=cast_temporal)
        model.set_attention_backend(backend)
        if temporal_only:
            model.enable_anyflow(.25)
    else:
        model = load_transformer(dict(checkpoint_path=str(checkpoint), torch_dtype="bfloat16",
                                      attention_backend=backend, local_files_only=True), device="cpu").transformer
        model.requires_grad_(False)
        model.enable_anyflow(.25)
    model.requires_grad_(False)
    tdm.preserve_native_precision(model)
    core = model
    targets = sorted(name for name, module in model.named_modules()
                     if isinstance(module, torch.nn.Linear)
                     and any(name == end or name.endswith("." + end) for end in tdm.LORA_TARGETS))
    if len(targets) != 368:
        raise ValueError("Incorrect video adapter target set")
    skipped_adapter, cursor, removed = {}, None, 0
    if schedule or temporal_only:
        from .temporal import is_temporal

        skipped_targets = [name for name in targets if is_temporal(name) != temporal_only]
        for name in skipped_targets:
            base = core.get_submodule(name)
            prefix = f"base_model.model.{name}"
            skipped_adapter[f"{prefix}.lora_A.weight"] = (adapter_rank, base.in_features)
            skipped_adapter[f"{prefix}.lora_B.weight"] = (base.out_features, adapter_rank)
        targets = [name for name in targets if is_temporal(name) == temporal_only]
        meta_lora = True
    if schedule:
        from safetensors import SafetensorError

        from .temporal import install_tables

        path, forwards = schedule
        try:
            cursor, removed = install_tables(core, path, forwards, device)
        except (KeyError, ValueError, OSError, SafetensorError) as exc:
            raise TimestepCacheError("Could not restore AdaLN tables") from exc
    optional_torchao.is_torchao_available = lambda: False
    adapters = LoraConfig(r=adapter_rank, lora_alpha=adapter_rank, lora_dropout=0., target_modules=targets,
                          bias="none", init_lora_weights=False)
    model = get_peft_model(model, adapters, autocast_adapter_dtype=False, low_cpu_mem_usage=meta_lora)
    adapter_path = adapter_path or (pruned or checkpoint) / "student/adapter_model.safetensors"
    if meta_lora:
        packed_parameters = ({f"base_model.model.{name}.base_layer.weight" for name in packed.projections}
                             if packed is not None else set())
        assign_adapter(model, adapter_path, torch, skipped_adapter, pruned=pruned is not None,
                       temporal_only=temporal_only, packed_parameters=packed_parameters)
    else:
        from peft import get_peft_model_state_dict

        for param in model.parameters():
            if param.requires_grad:
                param.data = param.data.to(torch.bfloat16)
        keys = get_peft_model_state_dict(model, state_dict=model.state_dict(keep_vars=True))
        infer.load_adapter({"params": keys}, adapter_path, torch)
    fp32_projections = ["proj_in", "audio_proj_in", "audio_proj_out", "proj_out"]
    if not schedule:
        fp32_projections.extend(("time_embedder", "time_embedder.linear_1", "time_embedder.linear_2"))
    for name in fp32_projections:
        core.get_submodule(name)._dmd_projection_dtype = torch.float32
    model._curriculum_anyflow = True
    model.requires_grad_(False).eval()
    return model, core, backend, report["implementation"], cursor, removed


def assign_adapter(model, path, torch, skipped_adapter, *, pruned=False, temporal_only=False, packed_parameters=()):
    """Assign the BF16 LoRA from mmap into the empty PEFT parameters."""
    from safetensors import safe_open

    expected = {name.removesuffix(".default.weight") + ".weight": (name, param)
                for name, param in model.named_parameters()
                if param.is_meta and name.endswith((".lora_A.default.weight", ".lora_B.default.weight"))}
    with safe_open(str(path), framework="pt", device="cpu") as mapped:
        keys = set(mapped.keys())
        if keys != expected.keys() | skipped_adapter.keys() and not (pruned and keys == expected.keys()):
            raise ValueError("Mapped adapter tensors differ from empty parameters")
        for key in skipped_adapter.keys() & keys:
            tensor = mapped.get_slice(key)
            if tensor.get_dtype() != "BF16" or tuple(tensor.get_shape()) != skipped_adapter[key]:
                raise ValueError("Skipped adapter tensor has the wrong dtype or shape")
        actual = {}
        for key, (name, expected_param) in expected.items():
            tensor = mapped.get_tensor(key)
            if tensor.dtype != torch.bfloat16 or tensor.shape != expected_param.shape:
                raise ValueError("Mapped adapter tensor has the wrong dtype or shape")
            actual[name] = tensor
        result = model.load_state_dict(actual, strict=False, assign=True)
        remaining = ((name, model.get_parameter(name)) for name in actual) if temporal_only else model.named_parameters()
        empty = {name for name, parameter in remaining if parameter.is_meta}
        if result.unexpected_keys or empty != set(packed_parameters):
            raise ValueError("Some LoRA parameters were not materialized")


def build_timestep_cache(path, forwards, checkpoint, device, tdm, torch, infer, **adapter):
    """Create one schedule table from the clock weights before loading the DiT."""
    from safetensors import SafetensorError

    from .state import lock
    from .temporal import prune_timestep_projections, save_tables

    start = monotonic()
    loaded = tables = None
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with lock(path.with_suffix(".lock")):
            if not path.is_file():
                loaded = load_dit(checkpoint, device, tdm, torch, infer, temporal_only=True, **adapter)
                _, removed, tables = prune_timestep_projections(loaded[1], forwards, device, capture=True)
                loaded = None
                save_tables(path, tables, removed)
    except (OSError, RuntimeError, ValueError, KeyError, SafetensorError) as exc:
        print(f"Could not prepare a separate AdaLN cache ({type(exc).__name__})", flush=True)
    finally:
        del loaded, tables
        tdm.release_memory()
    return monotonic() - start


def place(model, core, entry, device, tdm, torch, settings, conservative, cursor, bf16_steps,
          ffn_topology=None, ranks=1, resident_devices=None, head_topology=None, attention_rows=False,
          preserve_output_geometry=False, audio_reuse=None, lossless_cache=None):
    from accelerate import cpu_offload

    blocks = list(core.transformer_blocks)
    if len(blocks) != 50:
        raise ValueError("Unexpected transformer block count")
    tokens = int(entry["layout"].sequence_length)
    available = torch.cuda.mem_get_info(device)[0]
    modules = [(name, module) for name, module in core.named_children() if name != "transformer_blocks"]
    buffers = tuple(core.named_buffers(recurse=False))
    parameters = tuple(core.named_parameters(recurse=False))
    if parameters:
        raise ValueError("Unhandled transformer parameters")
    non_blocks = sum(module_bytes(module) for _, module in modules) + sum(
        tensor.numel() * tensor.element_size() for _, tensor in buffers
    )
    non_blocks += getattr(core, "_streamed_bf16_scratch", 0)
    pinned = (settings.get("overlap_offload", False) and not conservative and free_ram() >= 12 * GIB)
    width = core.config.num_attention_heads * core.config.attention_head_dim
    pointwise = settings.get("pointwise_kernel", tdm.pointwise_fused)
    if settings.get("fused_pointwise", True):
        from diffusers.models.activations import SwiGLU

        for unit in core.modules():
            if type(unit) in (tdm.h3.MiniMaxH3TransformerBlock, SwiGLU):
                unit._h3_pointwise_kernel = pointwise
    indexed = False
    if settings.get("fused_indexed_adaln", False):
        from .kernels import indexed_block, select_indexed_ada

        indexed = select_indexed_ada(str(device))
    settings["indexed_adaln_used"] = indexed
    low_memory = available < 32 * GIB
    large_norm = tokens * width * 4 > 2 * GIB
    norm_tokens = 2048 if low_memory or large_norm else 0
    settings["chunked_rmsnorm_layers"] = 0
    settings["inplace_lora_layers"] = 0
    fused_lora_calls = [0]
    settings["fused_lora_calls"] = fused_lora_calls
    if norm_tokens and tokens > norm_tokens:
        from .kernels import install_chunked_rmsnorm, install_inplace_lora

        settings["chunked_rmsnorm_layers"] = install_chunked_rmsnorm(core, norm_tokens)
        settings["inplace_lora_layers"] = install_inplace_lora(
            core, fused_calls=fused_lora_calls if settings.get("fused_lora_residual", False) else None,
        )
    norm_rounding = None
    norm_calls = [0]
    reduction_calls = [0]
    residual_norm_calls = [0]
    fused_reduction = False
    fused_residual = False
    norm_chunk_tokens = norm_tokens if settings["chunked_rmsnorm_layers"] else 0
    if indexed and settings.get("fused_norm_adaln", False) and (
        not norm_chunk_tokens or settings.get("fused_chunked_norm_adaln", False)
    ):
        from .kernels import select_normalized_ada

        norm_rounding = select_normalized_ada(str(device), width, blocks[0].norm1.eps, norm_chunk_tokens)
        if norm_rounding is not None and settings.get("fused_norm_reduction", False):
            from .kernels import select_fused_norm_reduction, select_residual_ada

            fused_reduction = select_fused_norm_reduction(str(device), width, blocks[0].norm1.eps, norm_rounding)
            if fused_reduction and settings.get("fused_residual_norm"):
                fused_residual = select_residual_ada(str(device), width, blocks[0].norm2.eps, norm_rounding)
    settings["norm_adaln_rounding"] = norm_rounding
    settings["norm_adaln_calls"] = norm_calls
    settings["norm_reduction_calls"] = reduction_calls
    settings["residual_norm_calls"] = residual_norm_calls
    chunk = min(tdm.CHUNK_TOKENS, 1024) if conservative or available < 36 * GIB else tdm.CHUNK_TOKENS
    chunk_limit = settings.get("ffn_chunk_tokens", chunk)
    if type(chunk_limit) is not int or chunk_limit <= 0:
        raise ValueError("FFN chunk size must be a positive integer")
    chunk = min(chunk, chunk_limit)
    shard = None
    if ffn_topology is not None:
        import torch.distributed as dist

        from .kernels import FeedForwardShard

        shared_chunk = torch.tensor(chunk if indexed else 0, device=device, dtype=torch.int32)
        dist.all_reduce(shared_chunk, op=dist.ReduceOp.MIN)
        chunk = int(shared_chunk.item())
        if not chunk:
            raise RuntimeError("Parallel FFN requires indexed AdaLN on all devices")
        rank, world = ffn_topology
        if tokens > min(tdm.CHUNK_THRESHOLD, 2 * chunk) and (tokens + chunk - 1) // chunk >= world:
            shard = FeedForwardShard(tokens, chunk, rank, world)
    settings["parallel_ffn_used"] = shard is not None
    settings["ffn_chunk_tokens_used"] = chunk
    shard_ffn_norm = False
    if shard is not None and not attention_rows and settings.get("parallel_ffn_norm"):
        # Preserve the reference normalization chunk boundaries on every rank.
        shard_ffn_norm = not norm_chunk_tokens or all(
            rows % norm_chunk_tokens == 0 for rows in shard.sizes[:-1]
        )
        ready = torch.tensor(int(shard_ffn_norm), device=device, dtype=torch.int32)
        dist.all_reduce(ready, op=dist.ReduceOp.MIN)
        shard_ffn_norm = bool(ready.item())
    settings["parallel_ffn_norm_used"] = shard_ffn_norm
    if attention_rows and (head_topology is None or shard is None):
        raise ValueError("Sharded attention output requires sharded QKV and feed-forward rows")
    if preserve_output_geometry and not attention_rows:
        raise ValueError("Preserving the output projection geometry requires sharded attention output")
    calls = [0]
    if head_topology is not None:
        from .head_parallel import shard_qkv

        calls = shard_qkv(core, *head_topology, output_rows=shard if attention_rows else None,
                          preserve_output_geometry=preserve_output_geometry)
    settings["fused_qk_rotary_calls"] = [0]
    if settings.get("fused_qk_rotary", False) and not conservative:
        from .kernels import install_qk_norm_rotary

        settings["fused_qk_rotary_calls"] = install_qk_norm_rotary(core, tdm, device)
    residents = residence(available, [module_bytes(block) for block in blocks], non_blocks, tokens, width,
                          transfer_overlap=pinned, conservative=conservative)
    for block in blocks:
        block.set_training_feed_forward_chunking(chunk, min(tdm.CHUNK_THRESHOLD, 2 * chunk))
        block._training_ff_assembly = "split_cat"
        block._training_adaln_lookup = "index_select"
        if indexed:
            block.forward = indexed_block(block, tdm.chunked_ffn, shard=shard, attention_rows=attention_rows,
                                          shard_ffn_norm=shard_ffn_norm,
                                          norm_rounding=norm_rounding, norm_calls=norm_calls,
                                          norm_chunk_tokens=norm_chunk_tokens,
                                          norm_reduction_calls=reduction_calls if fused_reduction else None,
                                          residual_norm_calls=residual_norm_calls if fused_residual else None)
    if audio_reuse is not None:
        audio_reuse.install(core, tdm)
    if any(settings.get(key, False) for key in ("protect_audio_rows", "protect_packed_audio_rows",
                                                "protect_packed_attention_audio_rows")):
        from .quantization import protect_ff_rows, protect_packed_attention_rows
        from solarwm.backends.minimax_h3.distributed import contiguous_packed_bounds, get_sp_rank, get_sp_size

        tags = entry["layout"].token_tags
        rows = shard.rows if shard is not None else slice(*contiguous_packed_bounds(
            len(tags), sp_rank=get_sp_rank(), sp_size=get_sp_size(),
        ))
        tags = tags[rows].to(device)
        if settings.get("protect_audio_rows", False) or settings.get("protect_packed_audio_rows", False):
            protect_ff_rows(core, tags, cursor, bf16_steps=bf16_steps,
                            audio_steps=settings.get("packed_audio_ffn_steps"))
        if settings.get("protect_packed_attention_audio_rows", False):
            protect_packed_attention_rows(core, tags, cursor, audio_steps=settings.get("packed_audio_attention_steps"))
    settings["lossless_bf16_saved_bytes"] = 0
    settings["lossless_bf16_packed_blocks"] = 0
    if (settings.get("lossless_bf16_weights", False) and not conservative
            and ranks == 1 and resident_devices is None and residents < len(blocks)):
        from .bf16_packing import pack_feed_forward

        block_sizes = [module_bytes(block) for block in blocks]
        prefetch_padding = tokens * width * 4 if pinned and low_memory else 0
        restore_budget = 0
        for index, block in enumerate(blocks):
            saved, restored = pack_feed_forward(block, cache=lossless_cache, index=index)
            if not saved:
                continue
            settings["lossless_bf16_saved_bytes"] += saved
            settings["lossless_bf16_packed_blocks"] += 1
            restore_budget = max(restore_budget, restored)
            block_sizes[index] -= saved
            residents = residence(available, block_sizes, non_blocks + restore_budget + prefetch_padding, tokens, width,
                                  transfer_overlap=pinned, conservative=False)
            if residents == len(blocks):
                break
    # The caller synchronizes before denoising. Queue resident weights on the
    # same stream instead of waiting for each individual parameter copy.
    async_placement = bool(settings.get("non_blocking_placement")) and not conservative and resident_devices is None
    settings["non_blocking_placement_used"] = async_placement
    for _, module in modules:
        module.to(device, non_blocking=async_placement)
    for name, tensor in buffers:
        setattr(core, name, tensor.to(device, non_blocking=async_placement))
    settings["resident_devices"] = None
    settings["prepin_offload_bytes"] = 0
    settings["packed_resident_bytes"] = 0
    settings["resident_weight_readers_used"] = 0
    if resident_devices is not None and not conservative:
        from .device_placement import install_resident_split

        # Non-block modules and clock tables are already on the primary GPU.
        distribution = install_resident_split(blocks, resident_devices, tokens, width)
        if distribution is not None:
            settings["resident_devices"] = distribution
            return len(blocks), None, calls
    if settings.get("pinned_resident_placement", False) and not conservative:
        from .placement import packed_resident_weights

        packed, readers = packed_resident_weights(
            blocks[:residents], device, ranks, readers=settings.get("resident_weight_readers", 1),
        )
        settings["packed_resident_bytes"] = packed
        settings["resident_weight_readers_used"] = readers
    if not settings["packed_resident_bytes"]:
        for block in blocks[:residents]:
            block.to(device, non_blocking=async_placement)
    streamed = pinned and residents <= len(blocks) - 2
    if streamed:
        from diffusers.hooks import apply_group_offloading

        pin_limit = int(settings.get("prepin_offload_max_gib", 0) * GIB)
        if pin_limit > 0:
            # Reserve host space for both the decoded frames and the temporary
            # pinned copies of any blocks outside the persistent budget.
            host_budget = max(0, free_ram() - 24 * GIB) // ranks
            settings["prepin_offload_bytes"] = pin_offload_blocks(
                blocks[residents:], min(pin_limit, host_budget),
            )

        class StreamedDenoiser(torch.nn.Module):
            def __init__(self):
                super().__init__()
                self.blocks = torch.nn.ModuleList(blocks[residents:])
                self.register_buffer("stream_guard", torch.empty(0), persistent=False)
                self._curriculum_anyflow = True

            def forward(self, **inputs):
                return model(**inputs)

        offload = StreamedDenoiser()
        apply_group_offloading(offload, onload_device=device, offload_device=torch.device("cpu"),
                               offload_type="block_level", num_blocks_per_group=1,
                               use_stream=True, record_stream=True, low_cpu_mem_usage=True)
        return residents, offload, calls
    for block in blocks[residents:]:
        cpu_offload(block, execution_device=device, offload_buffers=True,
                    preload_module_classes=[type(block).__name__])
    return residents, None, calls


def optimize(settings, device, torch):
    from .kernels import euler, select_euler

    use_fusion = settings.get("fused_euler", True) and select_euler(str(device))
    if settings.get("compile_euler", False) and not use_fusion:
        def eager(current, drift, delta):
            return current + drift * delta

        compiled = torch.compile(eager, fullgraph=True, dynamic=True)
        x = torch.randn(3333, device=device)
        v = torch.randn_like(x)
        dt = torch.tensor(.015, device=device)
        try:
            torch.testing.assert_close(compiled(x, v, dt), eager(x, v, dt), rtol=0, atol=0)
            return compiled, "inductor"
        except (RuntimeError, AssertionError):
            pass

    def update(current, drift, delta):
        return euler(current, drift, delta, fused=use_fusion)

    return update, "triton" if use_fusion else "eager"


def pin_reference_latent(entry, item, device, tdm, torch):
    from PIL import Image, ImageOps
    from diffusers.modular_pipelines.minimax_h3.encoders import MiniMaxH3KeyframeVaeEncoderStep
    from diffusers.modular_pipelines.minimax_h3.packing import prepare_keyframe_image

    width, height = item["native_resolution"]
    with Image.open(item["references"][0]["path"]) as image:
        first = prepare_keyframe_image(ImageOps.exif_transpose(image).convert("RGB"), height, width, stretch=True)
    codec = tdm.Decoders(device, audio=False)
    with torch.inference_mode():
        entry["first_video_latent"] = MiniMaxH3KeyframeVaeEncoderStep.encode_keyframes(
            SimpleNamespace(vae=codec.vae, patch_size=(1, 2, 2), vae_latent_channels=24),
            [first], device,
        )
    del codec
    tdm.release_memory()


def reference_opening_schedule(trajectory, anchor, video, clocks, torch):
    from diffusers.modular_pipelines.minimax_h3.packing import MINIMAX_H3_KEYFRAME_NOISE_AUG

    frames, height, width = trajectory.entry["latent_shape"]
    rows = (height // 2) * (width // 2)
    generated = trajectory.indices["video_indices"][trajectory.num_condition_video_rows:]
    if generated.numel() != frames * rows or anchor.shape != (rows, video.shape[1]) or video.shape[0] != frames * rows:
        raise ValueError("Reference opening does not match the generated frame geometry")
    first = generated[:rows].to(video.device)
    forwards = []
    for video_time, audio_time in clocks:
        kwargs = trajectory.forward_kwargs(video_time, audio_time)
        times = kwargs["timestep"][kwargs["timestep_indices"]]
        times[first] = MINIMAX_H3_KEYFRAME_NOISE_AUG
        kwargs["timestep"], kwargs["timestep_indices"] = torch.unique(times, sorted=True, return_inverse=True)
        forwards.append(kwargs)
    return anchor.to(video), forwards


def denoise_plan(entry, device, item, tdm, torch, infer, steps=30):
    request = tdm.NativeRequest(entry, device, item["seed"])
    video, audio = request.noise
    _, vt, at = tdm.tdm_schedule(device, steps)
    times = list(zip(vt[:-1].tolist(), at[:-1].tolist(), strict=True))
    trajectory = request.trajectory
    anchor = entry.get("first_video_latent")
    count = trajectory.num_condition_video_rows
    if anchor is not None:
        if item.get("pin_reference_start"):
            anchor, forwards = reference_opening_schedule(trajectory, anchor, video, times, torch)
        else:
            anchor, forwards, _ = infer.first_latent_schedule(trajectory, anchor, video, times, torch)
        video[:len(anchor)].copy_(anchor)
        count += len(anchor)
    else:
        forwards = [trajectory.forward_kwargs(tv, ta) for tv, ta in times]
    if alternate := entry.get("late_nvfp4_conditioning"):
        embeds, first = alternate
        native = forwards[0]["encoder_hidden_states"]
        if native.shape != embeds.shape or not 0 < first < len(forwards):
            raise ValueError("The paired text conditioning differs from the denoising schedule")
        replacement = embeds.to(device=native.device, dtype=native.dtype)
        for index in range(first, len(forwards)):
            forwards[index] = dict(forwards[index], encoder_hidden_states=replacement)
    set_projection = action_projection = None
    if "set_anchor" in item:
        from .set_anchor import prepare_set_projection

        set_projection = prepare_set_projection(item, entry, video, int(anchor is not None), device, tdm, torch)
    if "action_anchor" in item:
        from .action_anchor import prepare_projection

        action_projection = prepare_projection(item, entry, video, int(anchor is not None), device, tdm, torch)
    dialogue = None
    if "dialogue_window" in item:
        from diffusers.modular_pipelines.minimax_h3.packing import audio_latent_num_frames

        from .dialogue_anchor import prepare_projection

        start_frame, frame_count = item["dialogue_window"]
        start = audio_latent_num_frames(start_frame)
        length = audio_latent_num_frames(start_frame + frame_count) - start
        dialogue = prepare_projection(audio, entry["audio_condition"], start, length, torch)
    return SimpleNamespace(request=request, video=video, audio=audio, anchor=anchor, forwards=forwards,
                           indices=trajectory.indices["video_indices"][count:], deltas=(vt.diff(), at.diff()),
                           times=times, set_projection=set_projection, action_projection=action_projection,
                           dialogue_projection=dialogue, dialogue_times=at[1:].tolist() if dialogue is not None else (),
                           projection_times=vt[1:].tolist()
                           if set_projection is not None or action_projection is not None else ())


def velocity_reuse_weights(times, evaluations):
    if evaluations is None:
        return {}
    if (any(type(step) is not int or not 0 <= step < len(times) for step in evaluations)
            or list(evaluations) != sorted(set(evaluations)) or list(evaluations[:2]) != [0, 1]):
        raise ValueError("Velocity reuse requires ascending evaluation indices starting at steps 0 and 1")
    weights = {}
    previous = latest = None
    for step, clocks in enumerate(times):
        if step in evaluations:
            previous, latest = latest, clocks
        else:
            weights[step] = tuple((time - before) / (current - before)
                                  for time, before, current in zip(clocks, previous, latest, strict=True))
    return weights


def denoise(model, device, plan, folder, tdm, torch, settings, cursor=None, *, reuse=None, graph=None,
            step_events=None, stop_after=None, audio_reuse=None):
    from .set_anchor import project

    update, engine = optimize(settings, device, torch)
    trajectory = plan.request.trajectory
    video, audio = plan.video, plan.audio
    reuse = reuse or {}
    previous_velocity = velocity = None
    for index, kwargs in enumerate(plan.forwards):
        if step_events is not None:
            start, stop = (torch.cuda.Event(enable_timing=True) for _ in range(2))
            start.record()
        if cursor is not None:
            cursor.step = index
        if index in reuse:
            video_weight, audio_weight = reuse[index]
            previous_video, previous_audio = previous_velocity
            last_video, last_audio = velocity
            dv = torch.lerp(previous_video, last_video, video_weight)
            if audio_reuse is None:
                da = torch.lerp(previous_audio, last_audio, audio_weight)
            else:
                audio_reuse.begin_step()
                v, a = trajectory.with_generated(video, audio)
                vel_video, vel_audio = tdm.predict_curriculum(model, v[None], a[None], kwargs, plan.indices)
                _, da = trajectory.generated(vel_video[0], vel_audio[0].float())
                audio_reuse.finish_step(index)
        else:
            v, a = trajectory.with_generated(video, audio)
            if graph is None:
                vel_video, vel_audio = tdm.predict_curriculum(model, v[None], a[None], kwargs, plan.indices)
            else:
                vel_video, vel_audio = graph(v[None], a[None], index)
            dv, da = trajectory.generated(vel_video[0].float(), vel_audio[0].float())
            if reuse:
                previous_velocity, velocity = velocity, (dv, da)
        video = plan.request.clamp(update(video, dv, plan.deltas[0][index]))
        if plan.set_projection is not None:
            project(video, plan.set_projection, plan.projection_times[index])
        if plan.action_projection is not None and index < len(plan.forwards) // 2:
            project(video, plan.action_projection, plan.projection_times[index])
        if plan.anchor is not None:
            video[:len(plan.anchor)].copy_(plan.anchor)
        audio = update(audio, da, plan.deltas[1][index])
        if plan.dialogue_projection is not None:
            project(audio, plan.dialogue_projection, plan.dialogue_times[index])
        if step_events is not None:
            stop.record()
            step_events.append((start, stop))
        if folder is not None:
            write(folder / "progress.json", {"step": index + 1, "steps": len(plan.forwards)})
        if index == stop_after:
            break
    if not bool(video.isfinite().all() and audio.isfinite().all()):
        raise FloatingPointError("Nonfinite generated latents")
    return video, audio, engine


def track_global_attention(tokens, heads_per_rank):
    from solarwm.backends.minimax_h3 import model as solar_model

    reference = solar_model.dispatch_attention_fn
    calls = [0]

    def dispatch(q, k, v, **kwargs):
        if q.shape[1:3] == k.shape[1:3] == (tokens, heads_per_rank):
            calls[0] += 1
        return reference(q, k, v, **kwargs)

    solar_model.dispatch_attention_fn = dispatch
    return calls


def split_attention_heads(tdm, num_heads, tokens, rank, world, torch):
    import torch.distributed as dist
    from solarwm.backends.minimax_h3 import model as solar_model

    reference = tdm.h3.dispatch_attention_fn
    heads = num_heads // world
    first = rank * heads
    calls = [0]

    def dispatch(q, k, v, **kwargs):
        if (q.shape[1:3] != (tokens, num_heads) or q.shape != k.shape or q.shape != v.shape
                or kwargs.get("attn_mask") is not None or kwargs.get("parallel_config") is not None
                or kwargs.get("is_causal") or kwargs.get("dropout_p")):
            return reference(q, k, v, **kwargs)
        group = [tensor.narrow(2, first, heads) for tensor in (q, k, v)]
        local = reference(*group, **kwargs).permute(2, 0, 1, 3).contiguous()
        output = local.new_empty((num_heads, *local.shape[1:]))
        dist.all_gather_into_tensor(output, local)
        calls[0] += 1
        return output.permute(1, 2, 0, 3).contiguous()

    tdm.h3.dispatch_attention_fn = solar_model.dispatch_attention_fn = dispatch
    return calls


def decode_frames(codecs, video, entry, frames, crop, np):
    x0, y0, x1, y1 = crop
    pixels = codecs.video(video, entry)[0, :, :, y0:y1, x0:x1].permute(1, 2, 3, 0)
    result = np.empty((frames, y1 - y0, x1 - x0, 3), dtype=np.uint8)
    for offset in range(0, frames, 8):
        slab = pixels[offset:offset + 8]
        if not bool(slab.isfinite().all()):
            raise FloatingPointError("Nonfinite decoded video")
        result[offset:offset + 8] = (slab * 255).round().byte().cpu().numpy()
    return result


def prefetch_decoders(background, tdm, torch, *, decoder_only=False, local_weights=None):
    from concurrent.futures import ThreadPoolExecutor

    from .decoders import h3_decoders

    shards = [path for component in ("vae", "audio_vae") for path in (tdm.WEIGHTS / component).glob("*.safetensors")]
    if not shards or free_ram() < 2 * sum(path.stat().st_size for path in shards) + 8 * GIB:
        return None

    def load():
        with torch.no_grad():
            return h3_decoders(tdm, torch.device("cpu"), decoder_only=decoder_only, local_weights=local_weights)

    return background.enter_context(ThreadPoolExecutor(max_workers=1)).submit(load)


def generate(path, settings, item, *, conservative=False, profile=None, fixture=None, calibration=None,
             device_index=0, rank=0, world=1):
    import os
    import sys
    from contextlib import ExitStack, nullcontext

    import numpy as np
    import torch

    from .cuda_memory import CudaMemoryPhases, resident_storage

    torch.set_num_threads(4)
    torch.cuda.set_device(device_index)
    if not torch.cuda.is_bf16_supported(including_emulation=False):
        raise RuntimeError("A GPU with hardware BF16 is required")
    device = torch.device("cuda", device_index)
    from .hardware import gpu_family, nvfp4_backend, nvfp4_runtime_key, use_native_attention_libraries

    family = gpu_family(torch.cuda.get_device_capability(device))
    if family == "blackwell" or os.environ.get("DRAMA_NATIVE_ATTENTION") == "1":
        use_native_attention_libraries()
    sys.path.insert(0, str(Path(settings["sampler"]).resolve(strict=True)))
    import infer
    import tdm30_runtime as tdm

    published = Path(settings["checkpoint"])
    checkpoint = weights = published
    profile = profile or {}
    model_name = profile.get("model", MODEL)
    distilled = model_name in DISTILL_MODELS
    steps = 8 if distilled else 30
    adapter = {}
    packed = None
    if distilled:
        if fixture or profile.get("dit", "bf16") != DISTILL_MODELS[model_name]:
            raise ValueError("The eight-step model must use its configured precision and live inputs")
        from .distill import describe, digest, stage

        local = settings.get("streaming_weight_cache") or settings.get("local_weight_cache")
        local = Path(local) if local else Path(tempfile.gettempdir()) / f"drama-weights-{os.getuid()}"
        packed_path = profile.get("dit_packed_path", settings.get("packed_dit", {}).get(model_name))
        if packed_path:
            from .packed_dit import PackedDiT

            checkpoint, path_to_adapter, rank_of_adapter, identity, _, _ = describe(settings.get("distill"))
            if digest(path_to_adapter) != identity[1]:
                raise ValueError("The eight-step adapter failed SHA-256 verification")
            weights = checkpoint
            packed = PackedDiT(packed_path, identity, DISTILL_MODELS[model_name])
            if settings.get("packed_dit_stage_local", False):
                packed = packed.stage_local(local)
        else:
            checkpoint, weights, path_to_adapter, rank_of_adapter, identity = stage(settings.get("distill"), local)
        adapter = {"adapter_path": path_to_adapter, "adapter_rank": rank_of_adapter}
    else:
        identity = infer.verify_export(checkpoint, False)
    adapter_sha = identity[1]
    if not distilled and settings.get("reuse_staged_weights", True):
        from stage_omni20_weights import staged

        cache = staged(checkpoint, identity[0])
        if cache is not None:
            if infer.verify_export(cache, False) != identity:
                raise ValueError("Worker-local DiT or LoRA differs from the checkpoint")
            weights = cache
    runtime = read(published / "code/runtime_source.json")
    if infer.sha256(Path(tdm.__file__)) != runtime["bundled_sha256"]:
        raise ValueError("The inference runtime differs from the checkpoint receipt")
    tdm.WEIGHTS = checkpoint if distilled and settings.get("distill", {}).get("release") else Path(settings["conditioning_root"])
    for component in ("text_encoder", "processor", "vae", "audio_vae"):
        if (tdm.WEIGHTS / component).resolve() != (checkpoint / component).resolve():
            raise ValueError("Conditioning and VAE components must belong to the export")
    available_ram = free_ram()
    available_gpu = torch.cuda.mem_get_info(device)[0]
    low_memory = profile.get("low_memory_inference", False) or constrained_inference(available_ram, available_gpu, settings)
    minimum_ram = settings.get("streaming_ram_gib", 16) if low_memory else settings.get("min_ram_gib", 82)
    if profile.get("embeddings_only"):
        minimum_ram = min(minimum_ram, 38)
    if available_ram < minimum_ram * GIB:
        raise MemoryError(f"Available host memory {available_ram/GIB:.1f} GiB, need {minimum_ram} GiB")
    dit = profile.get("dit", "bf16")
    weight_fraction = profile.get("dit_weight_fraction", settings.get("dit_weight_fraction"))
    if (low_memory or distilled) and weight_fraction is None:
        weight_fraction = .81
    wide_quantization = dit != "bf16" and weight_fraction is not None and not profile.get("embeddings_only")
    if low_memory or wide_quantization or distilled:
        local_cache = (settings.get("streaming_weight_cache") or settings.get("local_weight_cache")
                       or Path(tempfile.gettempdir()) / f"drama-weights-{os.getuid()}")
        cache_dir = settings.get("timestep_cache_dir") or Path(local_cache) / "timestep"
        settings = dict(settings, local_weight_cache=local_cache, timestep_cache_dir=cache_dir, cache_timestep=True)
    if low_memory:
        print(f"Streaming weights: GPU free {available_gpu/GIB:.1f} GiB, host available {available_ram/GIB:.1f} GiB",
              flush=True)
        settings = dict(settings, prefetch_decoders=False, serving_prefetch_decoders=False,
                        prune_text_encoder_on_load=True, overlap_offload=False, cache_request_features=True)
    if wide_quantization:
        profile = dict(profile, bf16_edges=1, preserve_attention=False, protect_audio_rows=False,
                       protected_steps=(), parallel_qkv=False, parallel_attention_output=False,
                       cache_quantized_weights=True, fused_qk_rotary=False)
    gpu = torch.cuda.get_device_name(device)
    encoder = profile.get("encoder", "bf16")
    if encoder == "nvfp4-auto":
        encoder = nvfp4_backend(family, device)
        if calibration is None and settings.get("paired_encoder_profiles"):
            from .replay import matching_t2v_fixture

            profile = paired_encoder_profile(
                profile, settings, item, encoder=encoder, gpu=gpu,
                memory_gib=torch.cuda.get_device_properties(device).total_memory / GIB,
                fixture=None if distilled else fixture or matching_t2v_fixture(checkpoint, item, infer),
            )
        if calibration is None:
            correction_path = settings.get("encoder_calibration", {}).get(encoder)
            if correction_path and not profile.get("encoder_nvfp4_late_steps"):
                calibration = Path(correction_path)
    if fixture is None:
        profile = conditioned_head_options(settings, profile, item, gpu=gpu, encoder=encoder,
                                           world=world, conservative=conservative)
    parallel_mode = profile.get("parallel_mode", settings.get("parallel_mode", "sequence")) if world > 1 else "single"
    if world > 1 and parallel_mode not in {"sequence", "heads"}:
        raise ValueError("Unknown video parallel mode")
    tuned = ("fused_euler", "fused_pointwise", "overlap_offload", "compile_euler",
             "cache_timestep", "timestep_cache_dir", "cache_request_features", "kernel_backend", "fused_indexed_adaln",
             "fused_rope", "fused_norm_adaln", "protect_audio_rows", "prepin_offload_max_gib", "non_blocking_placement",
             "pinned_resident_placement", "lossless_bf16_weights", "ffn_chunk_tokens", "fused_lora_residual",
             "fused_qk_rotary", "fused_chunked_norm_adaln", "fused_norm_reduction", "parallel_ffn_norm",
             "fused_residual_norm", "resident_weight_readers")
    settings = dict(settings, **{name: profile[name] for name in tuned if name in profile})
    from .accelerator_probe import device_policy

    accelerator_status = ({"devices": []} if os.environ.get("DRAMA_DISABLE_VIDEO_ACCELERATION") == "1"
                          else settings.get("accelerator_status"))
    acceleration = device_policy(accelerator_status, torch.cuda.get_device_capability(device))
    attention_mode = "auto"
    if acceleration is not None and not acceleration.get("triton"):
        attention_mode = "native"
        settings.update(fused_euler=False, compile_euler=False, fused_pointwise=False, fused_indexed_adaln=False,
                        fused_rope=False, fused_qk_rotary=False, fused_lora_residual=False)
    serving = path.with_name("state.json").is_file()
    if (world == 1 and not conservative and serving
            and verified_norm_geometry(item, profile, gpu)):
        if settings.get("serving_fused_norm_adaln") and "fused_norm_adaln" not in profile:
            settings["fused_norm_adaln"] = True
        if ("fused_norm_reduction" not in profile and item["native_resolution"] == (960, 544)
                and profile.get("dit", "bf16") in settings.get("serving_fused_norm_reduction", ())):
            settings["fused_norm_reduction"] = True
        if (settings.get("serving_pinned_resident_placement") and "pinned_resident_placement" not in profile
                and item["native_resolution"] == (960, 544)):
            settings["pinned_resident_placement"] = True
    if settings.get("overlap_offload", "auto") == "auto":
        settings["overlap_offload"] = (family in {"ada", "blackwell"} and
                                       torch.cuda.get_device_properties(device).total_memory < 68 * GIB)
    if family == "ada":
        settings.setdefault("prepin_offload_max_gib", 8)
    conditioning_dir = conditioning_directory(path, settings)
    reference_directory = conditioning_dir / "reference-conditioning"
    fit_encoder_scales = profile.get("encoder_fit_scales", False)
    encoder_residual = profile.get("encoder_fp4_residual", False)
    encoder_output_fraction = profile.get("encoder_nvfp4_output_fraction", 1.0)
    native_encoder_runtime = nvfp4_runtime_key(torch, device) if encoder == "nvfp4" else None
    projection_correction = correction_key = None
    projection_path = profile.get("encoder_projection_correction", {}).get(encoder)
    if projection_path:
        # Key the embedding cache by the correction actually applied to the projection.
        with Path(projection_path).open("rb") as source:
            correction_key = hashlib.file_digest(source, "sha256").hexdigest()
            source.seek(0)
            receipt = torch.load(source, weights_only=True, map_location="cpu")
        if (tuple(receipt["checkpoint"]) != identity or receipt["encoder"] != encoder
                or receipt["fraction"] != encoder_output_fraction or fit_encoder_scales or encoder_residual
                or receipt.get("native_runtime") != native_encoder_runtime
                or set(receipt["projections"]) != set(profile.get("encoder_selected") or ())):
            raise ValueError("Text projection correction differs from the checkpoint or quantization policy")
        projection_correction = receipt["projections"]
    late_encoder_steps = profile.get("encoder_nvfp4_late_steps", 0)
    paired_projection = "layers.49.mlp.down_proj"
    if (type(late_encoder_steps) is not int or not 0 <= late_encoder_steps < steps
            or (late_encoder_steps and (encoder == "bf16" or calibration is not None
                                        or set(projection_correction or ()) != {paired_projection}))):
        raise ValueError("Late NVFP4 conditioning requires a calibrated final text projection")
    if encoder != "bf16":
        policy = (encoder, profile.get("encoder_preserve_attention", False), profile.get("encoder_selected"))
        if fit_encoder_scales:
            policy += ("fitted_scales",)
        if encoder_residual:
            policy += ("fp4_residual",)
        if encoder_output_fraction != 1:
            policy += ("output_fraction", encoder_output_fraction)
        if correction_key is not None:
            policy += ("projection_correction", correction_key)
        if native_encoder_runtime is not None:
            policy += native_encoder_runtime
        if late_encoder_steps:
            policy += ("paired-final-projection", 1)
        digest = hashlib.sha256(json.dumps(policy).encode()).hexdigest()[:16]
        conditioning_dir /= f"{encoder}-{digest}"
    conditioning_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.environ["OMNI20_CONDITIONING_DIR"] = str(conditioning_dir)
    import sample_omni20 as sampler

    conditioning = nullcontext({})
    encoder_loader = nullcontext({})
    encoder_placement = nullcontext({})
    if profile.get("prune_text_encoder_on_load", settings.get("prune_text_encoder_on_load", False)):
        from .text_encoder import load_conditioning_prefix

        local_text_cache = profile.get("local_text_weight_cache", settings.get("local_text_weight_cache"))
        encoder_loader = load_conditioning_prefix(tdm, local_cache=local_text_cache,
                                                   trim_inference=low_memory,
                                                   text_only=not item.get("references") and fixture is None)
    text_offload = profile.get("one_way_text_offload", settings.get("one_way_text_offload", False))
    if text_offload == "auto":
        text_offload = family == "ada" and item.get("mode") == "t2v" and not item.get("references")
    paired_video = bool(late_encoder_steps and any(
        Path(ref["path"]).suffix.lower() not in tdm.IMAGE_SUFFIXES for ref in item["references"]
    ))
    reference_count = len(item.get("references", ()))
    visual_headroom = reference_count >= 3 and available_gpu < 56 * GIB
    if low_memory or text_offload or paired_video or visual_headroom or (conservative and reference_count):
        from .text_encoder import one_way_conditioning_offload

        reserve = (24 if conservative else 18) if paired_video and not low_memory else 8
        if conservative and reference_count:
            reserve = max(reserve, 10)
        if visual_headroom:
            reserve = max(reserve, min(18, 8 + 2 * reference_count))
            print(f"Text conditioning reserve: {reserve} GiB for {reference_count} references", flush=True)
        encoder_placement = one_way_conditioning_offload(
            tdm, minimum_reserve_gib=reserve, minimum_resident_layers=int(encoder != "bf16"),
        )
    if encoder != "bf16" and not late_encoder_steps:
        from .quantization import nvfp4_conditioner

        conditioning = nvfp4_conditioner(tdm, native=encoder == "nvfp4",
                                        preserve_attention=profile.get("encoder_preserve_attention", False),
                                        selected=profile.get("encoder_selected"), fit_scales=fit_encoder_scales,
                                        residual=encoder_residual, output_fraction=encoder_output_fraction,
                                        projection_correction=projection_correction, correction_key=correction_key)
    elif calibration is not None:
        raise ValueError("Output calibration is meant for NVFP4")
    memory = CudaMemoryPhases(torch.cuda, device)
    memory.begin("conditioning")
    started = monotonic()
    if rank == 0:
        write(path.parent / "progress.json", {"step": 0, "steps": steps})
    archived_conditioning = False
    conditioning_cache_hit = False
    reference_cache_hit = False
    encoder_forward_seconds = None
    shared_encoder_stats = {}
    with torch.no_grad(), ExitStack() as background:
        payload = None
        if rank == 0:
            from .shared_text_encoder import use_shared_encoder

            with (native_audio_references(tdm, item), tiled_reference_codec(tdm, low_memory),
                  conditioning as encoder_stats, encoder_loader as encoder_loading,
                  encoder_placement as encoder_offload, ExitStack() as paired,
                  use_shared_encoder(tdm, settings, item, low_memory and encoder == "bf16" and not fixture,
                                     torch) as shared_encoder_stats):
                from .replay import frozen_entry, matching_t2v_fixture

                match = None if distilled else (fixture or matching_t2v_fixture(checkpoint, item, infer))
                if late_encoder_steps and match:
                    raise ValueError("Paired NVFP4 is unavailable for an archived encoder replay")
                if late_encoder_steps:
                    from .quantization import cache_paired_nvfp4_conditioning, paired_nvfp4_conditioner

                    capture = paired.enter_context(paired_nvfp4_conditioner(
                        tdm, projection_correction[paired_projection], encoder_output_fraction,
                        native=encoder == "nvfp4",
                    ))
                    pair = paired.enter_context(cache_paired_nvfp4_conditioning(tdm, capture))
                if match:
                    entry, replay_item, encoder_compare = frozen_entry(
                        match, checkpoint, sampler, path, tdm, torch, infer, encoder != "bf16",
                    )
                    if fixture:
                        item = replay_item
                    archived_conditioning = encoder == "bf16"
                else:
                    reference_cache_policy = profile.get(
                        "cache_reference_conditioning", settings.get("cache_reference_conditioning", False),
                    )
                    if item["references"] and reference_cache_policy:
                        from .reference_cache import prepare

                        entry, conditioning_receipt = prepare(
                            item, device, sampler, tdm, torch, reference_directory,
                            across_prompts=reference_cache_policy == "media",
                        )
                    else:
                        entry, conditioning_receipt = sampler.prepare_entry(item, device, tdm, torch)
                    conditioning_cache_hit = conditioning_receipt["cache_hit"]
                    reference_cache_hit = conditioning_receipt.get("reference_cache_hit", False)
                    encoder_forward_seconds = conditioning_receipt.get("seconds")
                    encoder_compare = None
                    if late_encoder_steps:
                        entry["late_nvfp4_conditioning"] = pair["embeddings"], steps - late_encoder_steps
                        encoder_stats.update(layers=1, projections=[paired_projection], output_channels={
                            paired_projection: {"nvfp4": pair["rows"], "total": pair["width"]},
                        })
            if calibration is not None:
                correction = torch.load(calibration, weights_only=True, map_location="cpu")
                if (correction["encoder"] != encoder or
                        correction.get("preserve_attention", False) != profile.get("encoder_preserve_attention", False) or
                        correction.get("selected") != profile.get("encoder_selected") or
                        correction.get("fit_scales", False) != fit_encoder_scales or
                        correction.get("fp4_residual", False) != encoder_residual or
                        correction.get("nvfp4_output_fraction", 1.0) != encoder_output_fraction or
                        correction.get("projection_correction_sha256") != correction_key):
                    raise ValueError("Wrong text encoder calibration")
                from .quantization import apply_output

                entry["prompt"] = apply_output(entry["prompt"], correction)
            heldout = entry.pop("baseline_prompt", None)
            if heldout is not None and calibration is not None:
                error = (entry["prompt"].float() - heldout.float()).norm() / heldout.float().norm().clamp_min(1e-8)
                encoder_compare["aligned_relative_error"] = error.item()
            if profile.get("save_embeddings") or profile.get("embeddings_only"):
                torch.save(entry["prompt"].cpu(), path.parent / "embeddings.pt")
                if late_encoder_steps:
                    torch.save(entry["late_nvfp4_conditioning"][0], path.parent / "late-embeddings.pt")
            if world > 1:
                shared_entry = {key: value.cpu() if torch.is_tensor(value) else value
                                for key, value in entry.items()}
                if late_pair := shared_entry.get("late_nvfp4_conditioning"):
                    shared_entry["late_nvfp4_conditioning"] = (late_pair[0].cpu(), late_pair[1])
                payload = item, shared_entry
        if profile.get("embeddings_only"):
            memory.end("conditioning")
            write(path.parent / "metrics.json", {"encoder": encoder, "seconds": monotonic()-started,
                                                "vram_peak": memory.peak, "vram_phases": memory.phases,
                                                "encoder_replay": encoder_compare,
                                                "calibrated": calibration is not None,
                                                "encoder_fit_scales": fit_encoder_scales,
                                                "encoder_fp4_residual": encoder_residual,
                                                "encoder_projection_calibrated": correction_key is not None,
                                                "encoder_nvfp4_late_steps": late_encoder_steps,
                                                "encoder_nvfp4_output_fraction": encoder_output_fraction,
                                                "encoder_output_channels": encoder_stats.get("output_channels", {}),
                                                "encoder_loading": encoder_loading,
                                                "encoder_offload": encoder_offload,
                                                "encoder_forward_seconds": encoder_forward_seconds,
                                                "reference_cache_hit": reference_cache_hit,
                                                "encoder_quantized_projections": encoder_stats.get("projections", []),
                                                "encoder_quantized_linears": encoder_stats.get("layers", 0)})
            return
        if world > 1:
            import torch.distributed as dist
            from solarwm.backends.minimax_h3.distributed import init_sequence_parallel

            message = [payload]
            dist.broadcast_object_list(message, src=0, device=device)
            item, entry = message[0]
            if parallel_mode == "sequence":
                init_sequence_parallel(world)
        tdm.release_memory()
        if item.get("pin_reference_start"):
            pin_reference_latent(entry, item, device, tdm, torch)
        memory.end("conditioning")
        memory.begin("dit_setup")
        conditioned = monotonic()
        print("Conditioning ready", flush=True)
        preferred = head_resolution_profile(head_profiles(settings, dit), gpu, item)
        packed_tokens = int(entry["layout"].sequence_length)
        automatic_parallel = profile.get("sequence_parallel", settings.get("sequence_parallel")) == "auto"
        tested_device_counts = preferred.get("auto_device_counts")
        requested_encoder = profile.get("encoder", "bf16")
        eligible_geometry = profiled_head_geometry(
            item, requested_encoder, preferred, backend=encoder, paired_steps=late_encoder_steps,
        ) and (
            not automatic_parallel or tested_device_counts is None or world in tested_device_counts
        )
        token_limits = (
            preferred.get("max_tokens", float("inf")),
            preferred.get("ffn_max_tokens", float("inf")),
        )
        if (parallel_mode == "heads" and automatic_parallel and tested_device_counts and world in tested_device_counts
                and profiled_head_geometry(item, requested_encoder, preferred)):
            if not eligible_geometry:
                raise ValueError("Text conditioning differs from the automatic head-parallel profile")
            if packed_tokens > min(token_limits):
                raise ValueError("Packed request exceeds the tested automatic head-parallel shape")
        tdm.load_runtime(SimpleNamespace(solarwm=tdm.SOLARWM, attention_backend="auto"))
        fused_rope = False
        if settings.get("fused_rope"):
            from .kernels import install_rotary

            fused_rope = install_rotary(tdm, device)
        plan = denoise_plan(entry, device, item, tdm, torch, infer, steps)
        reuse = velocity_reuse_weights(plan.times, profile.get("velocity_evaluation_steps"))
        if parallel_mode == "sequence":
            for forward in plan.forwards:
                forward["packed_sequence_parallel"] = True
                # Unmasked SolarWM attention enters Ulysses through H3AttentionControl.
                forward.setdefault("fused_prope", False)
        cache = None
        if settings.get("cache_timestep", True) and settings.get("timestep_cache_dir"):
            from .temporal import cache_path

            # A verified local copy has the same projections as its source checkpoint.
            cache = cache_path(settings["timestep_cache_dir"], checkpoint, identity, runtime, device, plan.forwards,
                               adapter=adapter.get("adapter_path"))
        cache_warm = cache is not None and cache.is_file()
        prebuild_policy = profile.get("prebuild_timestep_tables", settings.get("prebuild_timestep_tables", False))
        if prebuild_policy == "auto":
            prebuild_policy = (
                world == 1 and dit == "bf16" and gpu == "NVIDIA GeForce RTX 4090"
                and 46 * GIB <= torch.cuda.get_device_properties(device).total_memory <= 49 * GIB
                and item["mode"] == "t2v" and not item.get("references") and encoder == "bf16"
                and item["native_resolution"] == (960, 544) and item["frames"] == 96
            )
        if low_memory or wide_quantization or distilled:
            prebuild_policy = "source"
        prebuild = bool(prebuild_policy and cache is not None and not cache_warm
                        and (not conservative or low_memory or wide_quantization or distilled))
        meta_lora = profile.get("meta_lora", settings.get("meta_lora", False))
        load_started = monotonic()
        pruned = None
        prebuild_seconds = 0.0
        manifest = settings.get("pruned_weight_manifest") if not distilled else None
        local_weights = settings.get("local_weight_cache")
        if (cache_warm or prebuild) and manifest and local_weights and settings.get("reuse_staged_weights", True):
            from .pruned_weights import staged as staged_pruned

            try:
                pruned = staged_pruned(checkpoint, Path(manifest), Path(local_weights))
            except (OSError, ValueError, KeyError):
                print("Pruned weight manifest unavailable, using the original checkpoint", flush=True)
        if prebuild and (pruned is not None or prebuild_policy == "source"):
            prebuild_seconds = build_timestep_cache(cache, plan.forwards, weights if distilled else checkpoint,
                                                     device, tdm, torch, infer, cast_temporal=packed is not None,
                                                     attention_mode=attention_mode,
                                                     **adapter)
            if cache.is_file():
                print(f"Prepared a separate AdaLN cache in {prebuild_seconds:.2f}s", flush=True)
        schedule = (cache, plan.forwards) if cache is not None and cache.is_file() else None
        if schedule is None and (low_memory or wide_quantization or distilled):
            raise RuntimeError("The pruned DiT requires a writable, valid AdaLN schedule cache")
        if schedule is None:
            pruned = None
        try:
            loaded_model = None
            if pruned is not None:
                from safetensors import SafetensorError

                try:
                    loaded_model = load_dit(weights, device, tdm, torch, infer, meta_lora=meta_lora,
                                            schedule=schedule, pruned=pruned, attention_mode=attention_mode, **adapter)
                except (OSError, ValueError, KeyError, SafetensorError):
                    print("Pruned weight cache unavailable, using the original checkpoint", flush=True)
                    pruned = None
                    tdm.release_memory()
            if loaded_model is None:
                loaded_model = load_dit(weights, device, tdm, torch, infer, meta_lora=meta_lora, schedule=schedule,
                                        packed=packed, attention_mode=attention_mode, **adapter)
        except TimestepCacheError:
            print("Rebuilding unusable AdaLN cache", flush=True)
            schedule = None
            pruned = None
            loaded_model = None
        if loaded_model is None:
            if low_memory or wide_quantization or distilled:
                raise TimestepCacheError("Rebuild the invalid AdaLN table before loading the pruned DiT")
            tdm.release_memory()
            loaded_model = load_dit(weights, device, tdm, torch, infer, meta_lora=meta_lora,
                                    attention_mode=attention_mode, **adapter)
        model, core, backend, attention, cursor, pruned_bytes = loaded_model
        del loaded_model
        weights_mapped = monotonic()
        meta_lora = bool(schedule) or meta_lora
        prep_seconds = 0.0
        use_sgl = settings.get("kernel_backend") == "sglang"
        if acceleration is not None and not acceleration.get("sgl"):
            use_sgl = False
        sgl_pointwise = False
        attention_blocks = profile.get("attention_precision_blocks")
        if use_sgl:
            from .sgl_video import install_attention, pointwise

            attention_modules = None
            if attention_blocks is not None:
                if (not attention_blocks or any(type(index) is not int or not 0 <= index < len(core.transformer_blocks)
                                                for index in attention_blocks)
                        or len(set(attention_blocks)) != len(attention_blocks)):
                    raise ValueError("Invalid low-precision attention block indices")
                attention_modules = [core.transformer_blocks[index].attn for index in attention_blocks]
            protected_queries = None
            if profile.get("attention_protect_audio_rows", False):
                if parallel_mode == "sequence":
                    raise ValueError("Protected attention queries require full packed sequences on each rank")
                from diffusers.modular_pipelines.minimax_h3.packing import MINIMAX_H3_VIDEO_TAG

                protected_queries = entry["layout"].token_tags != MINIMAX_H3_VIDEO_TAG
            candidate = install_attention(tdm, backend, device, int(entry["layout"].sequence_length),
                                          core.config.num_attention_heads // world,
                                          precision=profile.get("attention_precision", "bf16"),
                                          protected_rows=protected_queries, modules=attention_modules)
            if candidate:
                attention = candidate
            if settings.get("fused_pointwise", True):
                settings["pointwise_kernel"], sgl_pointwise = pointwise(tdm, device)
        converted = []
        protect_audio = settings.get("protect_audio_rows", False)
        audio_steps = {}
        enable_step_precision = packed is not None and cursor is not None and world == 1
        for projections in ("ffn", "attention"):
            audio_steps[projections] = packed_precision_steps(
                profile, f"dit_packed_audio_{projections}_steps", steps, enable_step_precision,
            )
            settings[f"packed_audio_{projections}_steps"] = audio_steps[projections]
        protect_packed_audio = packed is not None and (
            profile.get("protect_packed_audio_rows", False) or bool(audio_steps["ffn"])
        )
        settings["protect_packed_audio_rows"] = protect_packed_audio
        protect_packed_audio_attention = packed is not None and (
            profile.get("protect_packed_attention_audio_rows", False) or bool(audio_steps["attention"])
        )
        settings["protect_packed_attention_audio_rows"] = protect_packed_audio_attention
        preserve_attention = profile.get("preserve_attention", False)
        ffn_limit = settings.get("parallel_ffn_max_tokens", float("inf"))
        if dit == "bf16" and family == "hopper":
            ffn_limit = settings.get("parallel_ffn_bf16_max_tokens", ffn_limit)
        if eligible_geometry and parallel_mode == "heads":
            ffn_limit = preferred.get("ffn_max_tokens", ffn_limit)
            if "ffn_chunk_tokens" in preferred:
                settings.setdefault("ffn_chunk_tokens", preferred["ffn_chunk_tokens"])
        qualified_ffn = settings.get("parallel_ffn", False) and packed_tokens <= ffn_limit
        ffn_parallel = profile.get("parallel_ffn", qualified_ffn)
        qualified_qkv = (
            eligible_geometry and (dit == "bf16" or preserve_attention)
            and packed_tokens <= preferred.get("max_tokens", 0)
        )
        sharded_qkv = parallel_mode == "heads" and profile.get("parallel_qkv", qualified_qkv)
        if ("fused_qk_rotary" not in settings and encoder == "bf16"
                and profile.get("attention_precision", "bf16") == "bf16"
                and item["mode"] == "t2v" and not item.get("references")
                and (world == 1 or (sharded_qkv and ffn_parallel))):
            qk_profiles = settings.get("qk_norm_rotary_profiles", {}).get(dit, {}).get(gpu, ())
            settings["fused_qk_rotary"] = any(
                world == geometry.get("parallel_devices", 1)
                and tuple(item["native_resolution"]) == tuple(geometry["native_resolution"])
                and item["frames"] == geometry["frames"] and packed_tokens <= geometry["max_tokens"]
                for geometry in qk_profiles
            )
        qualified_rows = sharded_qkv and qualified_qkv and ffn_parallel and preferred.get("shard_output", False)
        attention_rows = parallel_mode == "heads" and profile.get("parallel_attention_output", qualified_rows)
        preserve_output_geometry = parallel_mode == "heads" and profile.get("preserve_attention_output_geometry", False)
        preserve_protected_geometry = protect_audio and profile.get(
            "preserve_protected_geometry", family in {"ada", "blackwell"},
        )
        if sharded_qkv and dit != "bf16" and not preserve_attention:
            raise ValueError("Sharded QKV requires BF16 attention projections")
        bf16_steps = frozenset(profile.get("protected_steps", ()))
        if protect_audio and (dit == "bf16" or not preserve_attention):
            raise ValueError("Protected FFN rows require a quantized FFN and BF16 attention")
        if any(type(step) is not int or not 0 <= step < steps for step in bf16_steps) or (bf16_steps and not protect_audio):
            raise ValueError("Invalid step list for protected FFN precision")
        collect_activations = profile.get("collect_dit_activation_stats", ())
        if collect_activations and (dit != "bf16" or world != 1):
            raise ValueError("Capture activation calibration with the single-device BF16 reference")
        dit_calibration = profile.get("dit_smoothquant")
        smooth_alpha = profile.get("dit_smoothquant_alpha", .5)
        outlier_columns = profile.get("dit_bf16_input_columns", 0)
        selected = profile.get("dit_selected")
        activation_maxima = None
        weight_caches = {}
        coverage = {}
        phase_steps = frozenset()
        precise_activation_steps = frozenset()
        quantize_seconds = 0.
        if outlier_columns and dit_calibration is None:
            raise ValueError("BF16 input columns require a DiT activation calibration receipt")
        if dit_calibration is not None:
            if dit == "bf16" or not selected:
                raise ValueError("SmoothQuant requires explicitly selected low-precision projections")
            receipt = torch.load(dit_calibration, weights_only=True, map_location="cpu")
            if tuple(receipt["checkpoint"]) != identity:
                raise ValueError("DiT activation scales were collected for a different checkpoint")
            activation_maxima = receipt["maxima"]
        if dit != "bf16":
            from .quantization import quantize_dit, select_dit_weights

            quantize_on = device if use_sgl and not conservative else None
            correct = profile.get("correct", True)
            weight_group = profile.get("int8_weight_group", 0)
            attention_group = 0
            grouped_cache = False
            if packed is not None:
                selected = packed.projections
                correct = False
                weight_group = 0
                original_bytes = packed.receipt["bf16_bytes"]
                quantized_bytes = packed.receipt["quantized_source_bytes"]
                requested_steps = profile.get("dit_packed_bf16_steps", ())
                if any(type(step) is not int or not 0 <= step < len(plan.forwards) for step in requested_steps):
                    raise ValueError("Invalid BF16 activation step for the packed model")
                precise_activation_steps = frozenset(requested_steps)
                coverage = {"dit_original_weight_bytes": original_bytes, "dit_quantized_weight_bytes": quantized_bytes,
                            "dit_quantized_weight_fraction": quantized_bytes / original_bytes,
                            "dit_packed_bytes": packed.receipt["packed_bytes"],
                            "dit_packed_adapter_bytes": packed.receipt["non_temporal_adapter_bytes"],
                            "dit_packed_bf16_steps": sorted(precise_activation_steps),
                            "dit_streamed_bf16_steps": [], "dit_grouped_weight_cache": False}
            elif wide_quantization:
                if activation_maxima is not None or outlier_columns:
                    raise ValueError("High-coverage DiT requires its own activation calibration")
                selected, original_bytes, quantized_bytes = select_dit_weights(core, weight_fraction)
                attention_group = profile.get("dit_attention_weight_group", 64)
                weight_group = profile.get("dit_ffn_weight_group", 64)
                quality_steps = profile.get("dit_streamed_bf16_steps", (0, 1, 7) if distilled else (*range(6), 28, 29))
                if any(type(step) is not int or not 0 <= step < len(plan.forwards) for step in quality_steps):
                    raise ValueError("Invalid streamed BF16 step index")
                phase_steps = frozenset(quality_steps)
                qualified = any(
                    model_name == rule["model"] and gpu == rule["gpu"] and item["mode"] == rule["mode"]
                    and encoder == rule["encoder"] and item["frames"] == rule["frames"]
                    and tuple(item["native_resolution"]) == tuple(rule["native_resolution"])
                    and packed_tokens <= rule["max_tokens"] and available_gpu >= rule["min_free_gib"] * GIB
                    for rule in settings.get("grouped_weight_cache_profiles", ())
                )
                grouped_cache = profile.get("dit_cache_grouped_weight", qualified and not conservative)
                coverage = {"dit_original_weight_bytes": original_bytes, "dit_quantized_weight_bytes": quantized_bytes,
                            "dit_quantized_weight_fraction": quantized_bytes / original_bytes,
                            "dit_streamed_bf16_steps": sorted(phase_steps), "dit_grouped_weight_cache": grouped_cache}
            cache_quantized = profile.get("cache_quantized_weights",
                                          serving and settings.get("cache_quantized_weights", False))
            if packed is None and cache_quantized and activation_maxima is None and settings.get("local_weight_cache"):
                from .quantized_cache import QuantizedWeightCache

                for group in {weight_group, attention_group}:
                    weight_caches[group] = QuantizedWeightCache(settings["local_weight_cache"], identity, dit,
                                                               quantize_on, torch, correct=correct, use_sgl=use_sgl,
                                                               weight_group=group)
            quantize_started = monotonic()
            converted = quantize_dit(core, dit, correct=correct,
                                     edge=profile.get("bf16_edges", 2),
                                     preserve_attention=preserve_attention,
                                     use_sgl=use_sgl or (packed is not None and
                                                         (acceleration is None or acceleration.get("sgl"))),
                                     quantize_on=quantize_on,
                                     selected=selected, retain_bf16=protect_audio,
                                     weight_group=weight_group,
                                     activation_maxima=activation_maxima, smooth_alpha=smooth_alpha,
                                     preserve_protected_geometry=preserve_protected_geometry,
                                     outlier_columns=outlier_columns, weight_cache=weight_caches,
                                     attention_weight_group=attention_group,
                                     mapped_cache=wide_quantization and low_memory,
                                     phase_cursor=cursor, phase_steps=phase_steps, cache_grouped_weight=grouped_cache,
                                     packed_weights=packed.weights if packed is not None else None,
                                     prefer_torch_int8=(packed is not None and family == "ada" and dit == "int8"
                                                        and not low_memory and not conservative),
                                     preserve_packed_ff_activations=protect_packed_audio,
                                     preserve_packed_attention_activations=protect_packed_audio_attention,
                                     precise_activation_steps=precise_activation_steps,
                                     share_int8_qkv_activations=(packed is not None and world == 1 and profile.get(
                                         "share_int8_qkv_activations",
                                         family == "ada" and not low_memory and not conservative,
                                     )),
                                     accelerated_gemm=acceleration is None or acceleration.get(dit, False))
            if packed is not None:
                packed.weights.clear()
            quantize_seconds = monotonic() - quantize_started
        quantize_metrics = {
            **coverage,
            "dit_quantization_seconds": quantize_seconds,
            "dit_quantization_cache_hits": sum(cache.hits for cache in weight_caches.values()),
            "dit_quantization_cache_writes": sum(cache.writes for cache in weight_caches.values()),
        }
        print("DiT and adapter ready", flush=True)
        if schedule:
            print(f"Restored AdaLN tables, skipped {pruned_bytes} parameter bytes", flush=True)
        elif settings.get("cache_timestep", True):
            from safetensors import SafetensorError

            from .temporal import prune_timestep_projections, save_tables

            before = monotonic()
            cursor, pruned_bytes, tables = prune_timestep_projections(
                core, plan.forwards, device, capture=cache is not None and rank == 0,
            )
            torch.cuda.synchronize()
            prep_seconds = monotonic() - before
            print(f"Prepared AdaLN tables in {prep_seconds:.2f}s, removed {pruned_bytes} parameter bytes", flush=True)
            if tables:
                try:
                    save_tables(cache, tables, pruned_bytes)
                except (OSError, SafetensorError) as exc:
                    print(f"Could not store AdaLN tables ({type(exc).__name__})", flush=True)
                del tables
        if protect_audio and cursor is None:
            from .temporal import StepCursor

            cursor = StepCursor()
        ffn_topology = (rank, world) if parallel_mode == "heads" and ffn_parallel else None
        if (ffn_topology is not None and eligible_geometry and not conservative
                and "parallel_ffn_norm" not in profile and "parallel_ffn_norm" not in settings):
            settings["parallel_ffn_norm"] = world in preferred.get("parallel_ffn_norm_devices", ())
        resident_devices = None
        if profile.get("two_device_residence", False) and not conservative:
            if world != 1 or not settings.get("cache_timestep", True) or torch.cuda.device_count() != 2:
                raise ValueError("Two-device placement requires two GPUs and cached timestep projections")
            peer = torch.device("cuda", 1 - device_index)
            if (torch.cuda.get_device_name(peer) != torch.cuda.get_device_name(device)
                    or torch.cuda.get_device_capability(peer) != torch.cuda.get_device_capability(device)):
                raise ValueError("Two-device placement requires matching GPU models")
            resident_devices = (device, peer)
        audio_reuse = None
        if profile.get("audio_only_velocity_reuse", False):
            if (not reuse or world != 1 or cursor is None or resident_devices is not None or conservative
                    or profile.get("cuda_graph_denoise", False) or profile.get("sparse_attention_audit")
                    or profile.get("sparse_attention_profile") or profile.get("denoise_kernel_audit_step") is not None
                    or collect_activations or dit != "bf16" or profile.get("attention_precision", "bf16") != "bf16"
                    or item["mode"] != "t2v" or item.get("references")):
                raise ValueError("Audio-only steps require an unmasked single-device BF16 T2V run")
            from .audio_reuse import AudioReuse

            audio_reuse = AudioReuse(core, cursor, plan, reuse)
        placement_started = monotonic()
        lossless_cache = None
        weight_storage = settings.get("local_weight_cache")
        if settings.get("lossless_bf16_weights", False) and weight_storage and world == 1 and not conservative:
            from .bf16_packing import LosslessBF16Cache

            lossless_cache = LosslessBF16Cache(weight_storage, identity)
        residents, overlap, calls = place(
            model, core, entry, device, tdm, torch, settings, conservative, cursor, bf16_steps,
            ffn_topology=ffn_topology, ranks=world, resident_devices=resident_devices,
            head_topology=(rank, world) if sharded_qkv else None, attention_rows=attention_rows,
            preserve_output_geometry=preserve_output_geometry, audio_reuse=audio_reuse, lossless_cache=lossless_cache,
        )
        if settings.get("cache_request_features", False):
            from .temporal import reuse_request_features

            reuse_request_features(core, plan.forwards[0], plan.forwards[-1]["encoder_hidden_states"])
        print(f"Resident blocks {residents}/50, synchronous offload={overlap is None and residents < 50}", flush=True)
        tdm.set_padless(model, entry["layout"].token_tags)
        torch.cuda.synchronize()
        if settings["resident_devices"] is not None:
            torch.cuda.synchronize(resident_devices[1])
        loaded = monotonic()
        audio_reuse_cache = (audio_reuse.assign_cache(profile.get("audio_reuse_cache", "auto"))
                             if audio_reuse is not None else None)
        if parallel_mode == "sequence":
            calls = track_global_attention(int(entry["layout"].sequence_length), core.config.num_attention_heads // world)
        elif parallel_mode == "heads" and not sharded_qkv:
            calls = split_attention_heads(tdm, core.config.num_attention_heads, int(entry["layout"].sequence_length),
                                         rank, world, torch)
        if collect_activations:
            from .quantization import capture_dit_activations

            captured = capture_dit_activations(core, collect_activations)
        sparse_audit = profile.get("sparse_attention_audit")
        sparse_profile = profile.get("sparse_attention_profile")
        sparse_calls = [0]
        if sparse_audit or sparse_profile:
            if (world != 1 or profile.get("attention_precision", "bf16") != "bf16"
                    or (sparse_audit and (dit != "bf16" or sparse_profile))):
                raise ValueError("Sparse attention requires single-device BF16 attention and a separate audit")
            from .sparse_attention import audit_sparse_attention, install_sparse_attention
            from .temporal import StepCursor

            if cursor is None:
                cursor = StepCursor()
            protected = torch.ones(packed_tokens, dtype=torch.bool, device=device)
            protected[plan.indices] = False
            if sparse_audit:
                audit_sparse_attention(core, tdm, cursor, protected, sparse_audit,
                                       path.with_name("sparse_attention_audit.json"))
            else:
                sparse_calls = install_sparse_attention(core, tdm, cursor, protected, sparse_profile)
        audit_step = profile.get("denoise_kernel_audit_step")
        kernel_audit = None
        if audit_step is not None:
            if (type(audit_step) is not int or not 0 < audit_step < len(plan.forwards) or cursor is None
                    or sparse_audit or sparse_profile or reuse or profile.get("cuda_graph_denoise", False)):
                raise ValueError("Kernel timing requires a warmed eager denoising step")
            from .kernel_audit import KernelAudit

            kernel_audit = KernelAudit(core, tdm, cursor, audit_step)
        codec_prefetch = None
        prefetch = profile.get("prefetch_decoders", settings.get("prefetch_decoders", False))
        decoder_only = profile.get("decoder_only", settings.get(
            "decoder_only", low_memory or (serving and settings.get("serving_decoder_only", False)),
        ))
        local_codec_weights = settings.get("local_codec_weight_cache")
        prefetch_parallel = profile.get("prefetch_parallel_decoders", False)
        if rank == 0 and (world == 1 or prefetch_parallel) and not conservative and prefetch and kernel_audit is None:
            codec_prefetch = prefetch_decoders(background, tdm, torch, decoder_only=decoder_only,
                                               local_weights=local_codec_weights)
        graph = None
        if profile.get("cuda_graph_denoise", False):
            if (world != 1 or overlap is not None or residents != len(core.transformer_blocks)
                    or settings["resident_devices"] is not None or cursor is None
                    or reuse or sparse_audit or sparse_profile or collect_activations):
                raise ValueError("CUDA Graph denoising requires one fully resident DiT and cached AdaLN")
            from .denoise_graph import DenoiseGraph

            graph = DenoiseGraph(model, core, tdm, plan, cursor, bf16_steps)
        dit_resident_storage = resident_storage(core, device)
        memory.end("dit_setup")
        memory.begin("denoise")
        step_events = [] if kernel_audit is not None or profile.get("measure_denoise_steps", False) else None
        denoise_started = monotonic()
        video, audio, kernel = denoise(overlap if overlap is not None else model, device, plan,
                                      path.parent if rank == 0 else None,
                                      tdm, torch, settings, cursor, reuse=reuse, graph=graph,
                                      step_events=step_events, stop_after=audit_step, audio_reuse=audio_reuse)
        torch.cuda.synchronize()
        denoised = monotonic()
        memory.end("denoise")
        step_milliseconds = [start.elapsed_time(stop) for start, stop in step_events] if step_events is not None else None
        if kernel_audit is not None:
            if world > 1 and calls[0] != (audit_step + 1) * len(core.transformer_blocks):
                raise RuntimeError("The audit did not attend to every packed row")
            if rank != 0:
                return
            report = kernel_audit.report(step_milliseconds[audit_step])
            report.update(gpu=gpu, packed_tokens=packed_tokens, attention_engine=attention,
                          resident_blocks=residents, dit=dit, quantized_projections=converted,
                          vram_peak=memory.peak, vram_phases=memory.phases, dit_resident_storage=dit_resident_storage,
                          parallel_devices=world, parallel_ffn=settings["parallel_ffn_used"], parallel_qkv=sharded_qkv,
                          parallel_ffn_norm=settings["parallel_ffn_norm_used"],
                          ffn_chunk_tokens=settings["ffn_chunk_tokens_used"],
                          global_attention_calls=calls[0],
                          packed_resident_bytes=settings["packed_resident_bytes"],
                          resident_weight_readers=settings["resident_weight_readers_used"],
                          lossless_bf16_saved_bytes=settings["lossless_bf16_saved_bytes"],
                          lossless_bf16_packed_blocks=settings["lossless_bf16_packed_blocks"],
                          lossless_bf16_cache_hits=lossless_cache.hits if lossless_cache is not None else 0,
                          lossless_bf16_cache_writes=lossless_cache.writes if lossless_cache is not None else 0,
                          chunked_rmsnorm_layers=settings["chunked_rmsnorm_layers"],
                          fused_norm_adaln_calls=settings["norm_adaln_calls"][0],
                          fused_norm_reduction_calls=settings["norm_reduction_calls"][0],
                          fused_residual_norm_calls=settings["residual_norm_calls"][0],
                          inplace_lora_layers=settings["inplace_lora_layers"],
                          fused_lora_calls=settings["fused_lora_calls"][0],
                          fused_qk_rotary_calls=settings["fused_qk_rotary_calls"][0],
                          placement_seconds=loaded-placement_started,
                          model_load_seconds=loaded-conditioned,
                          timestep_cache_hit=bool(schedule) and cache_warm,
                          timestep_prebuild_seconds=prebuild_seconds,
                          timestep_prebuild_used=bool(schedule and prebuild_seconds),
                          staged_pruned_weights=pruned is not None,
                          sglang_quantized_linears=sum(bool(getattr(layer, "used_sgl", False)) for layer in core.modules()),
                          triton_fp8_linears=sum(bool(getattr(layer, "used_triton_fp8", False)) for layer in core.modules()),
                          weight_only_linears=sum(bool(getattr(layer, "used_weight_only", False)) for layer in core.modules()))
            if profile.get("save_latents", False):
                torch.save({"video": video.cpu(), "audio": audio.cpu()}, path.parent / "latents.pt")
                initial = plan.video.detach().contiguous().view(torch.uint8).cpu()
                report["initial_video_sha256"] = hashlib.sha256(initial.numpy()).hexdigest()
                initial = plan.audio.detach().contiguous().view(torch.uint8).cpu()
                report["initial_audio_sha256"] = hashlib.sha256(initial.numpy()).hexdigest()
            write(path.with_name("kernel-audit.json"), report | quantize_metrics)
            return
        graph_replays = graph.replays if graph is not None else 0
        graph_capture_seconds = graph.capture_seconds if graph is not None else None
        graph_replay_indices = sorted(graph.steps) if graph is not None else []
        del graph
        elapsed = denoised - denoise_started
        forwards = len(plan.forwards) - len(reuse)
        audio_only_forwards = len(reuse) if audio_reuse is not None else 0
        if audio_reuse is not None and audio_reuse.calls != audio_only_forwards * len(core.transformer_blocks):
            raise RuntimeError("Audio-only denoising did not run every transformer block")
        if world > 1 and calls[0] != forwards * len(core.transformer_blocks):
            raise RuntimeError("Sequence parallelism did not attend to every packed row")
        if rank != 0:
            return
        if collect_activations:
            if set(captured) != set(collect_activations):
                raise RuntimeError("Some activation calibration projections were not run")
            destination = path.with_name("dit_activation_stats.pt")
            pending = destination.with_suffix(".pending")
            torch.save({"checkpoint": list(identity), "maxima": {name: value.cpu() for name, value in captured.items()}},
                       pending)
            pending.replace(destination)
        if profile.get("save_latents", False):
            torch.save({"video": video.cpu(), "audio": audio.cpu()}, path.parent / "latents.pt")
        embedding = entry["prompt"].detach().contiguous().view(torch.uint8).cpu()
        embedding_sha256 = hashlib.sha256(embedding.numpy()).hexdigest()
        del embedding
        sgl_linears = sum(bool(getattr(layer, "used_sgl", False)) for layer in core.modules())
        triton_fp8_linears = sum(bool(getattr(layer, "used_triton_fp8", False)) for layer in core.modules())
        scaled_fp8_linears = sum(bool(getattr(layer, "used_scaled_mm", False)) for layer in core.modules())
        int8_gemm_linears = sum(bool(getattr(layer, "used_int8_gemm", False)) for layer in core.modules())
        int8_qkv_activation_hits = sum(getattr(layer, "int8_attention_activation_hits", 0)
                                      for layer in core.modules())
        precise_activation_linears = sum(bool(getattr(layer, "used_precise_activation", False)) for layer in core.modules())
        grouped_triton_linears = sum(bool(getattr(layer, "used_grouped_triton", False)) for layer in core.modules())
        weight_only_linears = sum(bool(getattr(layer, "used_weight_only", False)) for layer in core.modules())
        streamed_bf16_bytes = sum(layer.phase_source.nbytes for layer in core.modules()
                                  if getattr(layer, "phase_source", None) is not None)
        del model, core, overlap
        codec_started = monotonic()
        tdm.release_memory()
        memory.begin("decode")
        if codec_prefetch is None:
            from .decoders import h3_decoders

            codecs = h3_decoders(tdm, device, decoder_only=decoder_only, local_weights=local_codec_weights)
        else:
            codecs = codec_prefetch.result()
            codecs.vae.to(device)
            codecs.audio_vae.to(device)
            codecs.device = device
        video_decode_started = monotonic()
        removed_encoder_bytes = getattr(codecs, "removed_encoder_bytes", 0)
        tiled = low_memory or conservative or (item["native_resolution"][1] >= 1080 and
                                 torch.cuda.mem_get_info(device)[0] - removed_encoder_bytes < 56 * GIB)
        if tiled:
            codecs.vae.enable_tiling()
        tile_pixels = codecs.vae.tile_sample_min_height if tiled else 0
        candidates = [tile_pixels]
        candidates.extend(size for size in (256, 192, 128) if not tile_pixels or size < tile_pixels)
        for attempt, tile in enumerate(candidates):
            if attempt:
                tdm.release_memory()
                print(f"Retrying decoding with {tile}px VAE tiles", flush=True)
                codecs.vae.enable_tiling(tile_sample_min_height=tile, tile_sample_min_width=tile)
            try:
                frames = decode_frames(codecs, video, entry, item["frames"], item["crop"], np)
                tile_pixels = tile
                break
            except torch.cuda.OutOfMemoryError:
                if attempt == len(candidates) - 1:
                    raise
        x0, y0, x1, y1 = item["crop"]
        if low_memory:
            del codecs.vae
            tdm.release_memory()
        audio_decode_started = monotonic()
        sound = codecs.audio(audio, entry).cpu().numpy()
        memory.end("decode")
    mux_started = monotonic()
    infer.encode_video(path.parent / "video.mp4", frames, sound, {
        "resolution": (x1-x0, y1-y0), "fps": item.get("fps", "24"), "frames": item["frames"],
    })
    completed = monotonic()
    write(path.parent / "metrics.json",
          dict(resident_blocks=residents, adapter_verified=bool(adapter_sha), dtype="bfloat16", model=model_name,
               low_memory_inference=low_memory, gpu_available_bytes=available_gpu, host_available_bytes=available_ram,
               text_encoder_weights_removed=encoder_loading.get("removed_inference_bytes", 0),
               text_encoder_offloaded_layers=encoder_offload.get("layers", 0),
               reference_audio_rows=entry["layout"].num_condition_audio_rows,
               reference_video_rows=entry["layout"].num_condition_video_rows,
               dit=dit, dit_quantized_linears=len(converted), dit_quantized_projections=converted,
               dit_smoothquant_alpha=smooth_alpha if activation_maxima is not None else None,
               dit_bf16_input_columns=outlier_columns, encoder=encoder,
               encoder_quantized_projections=encoder_stats.get("projections", []),
               encoder_quantized_linears=encoder_stats.get("layers", 0),
               encoder_replay=encoder_compare, calibrated=calibration is not None,
               encoder_projection_calibrated=correction_key is not None,
               encoder_nvfp4_late_steps=late_encoder_steps,
               meta_lora=meta_lora, forwards=forwards, schedule_steps=len(plan.forwards),
               **({"set_anchor_fraction": plan.set_projection.fraction,
                   "set_anchor_strength": item["set_anchor"]["strength"],
                   **({"set_anchor_cut_frames": plan.set_projection.cut_frames}
                      if hasattr(plan.set_projection, "cut_frames") else {})}
                  if plan.set_projection is not None else {}),
               **({"action_anchor_frames": plan.action_projection.frames,
                   "action_anchor_rows": plan.action_projection.rows.numel()}
                  if plan.action_projection is not None else {}),
               **({"dialogue_window": list(item["dialogue_window"]),
                   "dialogue_audio_rows": plan.dialogue_projection.rows.numel()}
                  if plan.dialogue_projection is not None else {}),
               audio_only_forwards=audio_only_forwards, audio_reuse_cache=audio_reuse_cache,
               graph_replays=graph_replays, graph_capture_seconds=graph_capture_seconds,
               graph_replay_indices=graph_replay_indices,
               denoise_step_milliseconds=step_milliseconds,
               reused_velocity_steps=sorted(reuse), fused_pointwise=settings.get("fused_pointwise", True),
               resolution=[x1-x0, y1-y0], frames=item["frames"], fps=item.get("fps", "24"), seed=item["seed"],
               prompt_sha256=hashlib.sha256(entry["caption"].encode("utf-8")).hexdigest(),
               embedding_sha256=embedding_sha256,
               packed_tokens=int(entry["layout"].sequence_length), archived_conditioning=archived_conditioning,
               conditioning_cache_hit=conditioning_cache_hit,
               reference_cache_hit=reference_cache_hit,
               shared_text_encoder_used=shared_encoder_stats.get("used", False),
               shared_text_encoder_warning=shared_encoder_stats.get("warning"),
               encoder_loading=encoder_loading,
               encoder_offload=encoder_offload, encoder_forward_seconds=encoder_forward_seconds,
               encoder_fit_scales=fit_encoder_scales,
               encoder_fp4_residual=encoder_residual,
               encoder_nvfp4_output_fraction=encoder_output_fraction,
               encoder_output_channels=encoder_stats.get("output_channels", {}),
               attention=attention, attention_precision_requested=profile.get("attention_precision", "bf16"),
               attention_precision_blocks=attention_blocks,
               sparse_attention_profile=sparse_profile, sparse_attention_calls=sparse_calls[0],
               kernel=kernel, staged_weights=weights != checkpoint or pruned is not None,
               staged_pruned_weights=pruned is not None,
               gpu=torch.cuda.get_device_name(device), gpu_family=family, parallel_mode=parallel_mode,
               sequence_parallel=world if parallel_mode == "sequence" else 1, parallel_devices=world,
               parallel_ffn=settings["parallel_ffn_used"],
               parallel_ffn_norm=settings["parallel_ffn_norm_used"],
               ffn_chunk_tokens=settings["ffn_chunk_tokens_used"],
               parallel_qkv=sharded_qkv, parallel_attention_output=attention_rows,
               preserve_attention_output_geometry=preserve_output_geometry,
               preserve_protected_geometry=preserve_protected_geometry,
               resident_devices=settings["resident_devices"],
               global_attention_calls=calls[0],
               conservative=conservative, tiled_decode=bool(tile_pixels), vae_tile_pixels=tile_pixels,
               prepin_offload_bytes=settings["prepin_offload_bytes"],
               packed_resident_bytes=settings["packed_resident_bytes"],
               resident_weight_readers=settings["resident_weight_readers_used"],
               lossless_bf16_saved_bytes=settings["lossless_bf16_saved_bytes"],
               lossless_bf16_packed_blocks=settings["lossless_bf16_packed_blocks"],
               lossless_bf16_cache_hits=lossless_cache.hits if lossless_cache is not None else 0,
               lossless_bf16_cache_writes=lossless_cache.writes if lossless_cache is not None else 0,
               chunked_rmsnorm_layers=settings["chunked_rmsnorm_layers"],
               inplace_lora_layers=settings["inplace_lora_layers"],
               fused_lora_calls=settings["fused_lora_calls"][0],
               fused_qk_rotary_calls=settings["fused_qk_rotary_calls"][0],
               fused_rope=fused_rope,
               fused_indexed_adaln=settings.get("indexed_adaln_used", False),
               fused_norm_adaln_rounding=settings["norm_adaln_rounding"],
               fused_norm_adaln_calls=settings["norm_adaln_calls"][0],
               fused_norm_reduction_calls=settings["norm_reduction_calls"][0],
               fused_residual_norm_calls=settings["residual_norm_calls"][0],
               sglang_quantized_linears=sgl_linears, triton_fp8_linears=triton_fp8_linears, sglang_pointwise=sgl_pointwise,
               torch_scaled_fp8_linears=scaled_fp8_linears, grouped_triton_linears=grouped_triton_linears,
               native_int8_gemm_linears=int8_gemm_linears,
               int8_qkv_activation_hits=int8_qkv_activation_hits,
               packed_bf16_activation_linears=precise_activation_linears,
               weight_only_linears=weight_only_linears, dit_resident_storage=dit_resident_storage,
               dit_streamed_bf16_bytes_per_step=streamed_bf16_bytes,
               timestep_projection_bytes_removed=pruned_bytes,
               timestep_precompute_seconds=prep_seconds if not schedule else 0.0,
               timestep_cache_hit=bool(schedule) and cache_warm,
               timestep_prebuild_seconds=prebuild_seconds,
               timestep_prebuild_used=bool(schedule and prebuild_seconds),
               protected_audio_rows=protect_audio or protect_packed_audio or protect_packed_audio_attention,
               dit_packed_audio_ffn_steps=sorted(audio_steps["ffn"] or ()),
               dit_packed_audio_attention_steps=sorted(audio_steps["attention"] or ()),
               protected_steps=sorted(bf16_steps),
               conditioning_seconds=conditioned-started, model_load_seconds=loaded-conditioned,
               weight_mapping_seconds=weights_mapped-load_started,
               dit_setup_seconds=placement_started-weights_mapped,
               placement_seconds=loaded-placement_started,
               non_blocking_placement=settings["non_blocking_placement_used"],
               codec_prefetched=codec_prefetch is not None,
               local_codec_weights=bool(getattr(codecs, "local_codec_weights", False)),
               removed_encoder_bytes=removed_encoder_bytes,
               denoise_seconds=elapsed, codec_setup_seconds=video_decode_started-codec_started,
               video_decode_seconds=audio_decode_started-video_decode_started,
               audio_decode_seconds=mux_started-audio_decode_started, mux_seconds=completed-mux_started,
               elapsed=completed-started, vram_peak=memory.peak, vram_phases=memory.phases,
               peer_vram_peak=(torch.cuda.max_memory_allocated(resident_devices[1])
                               if settings["resident_devices"] is not None else None),
               **quantize_metrics))


def parallel_rank(rank, devices, rendezvous, memory_failure, path, settings, item, options):
    import torch
    import torch.distributed as dist

    device_index = devices[rank]
    torch.cuda.set_device(device_index)
    dist.init_process_group("nccl", init_method=rendezvous, rank=rank, world_size=len(devices),
                            timeout=timedelta(minutes=10))
    try:
        generate(path, settings, item, **options, device_index=device_index, rank=rank, world=len(devices))
    except torch.cuda.OutOfMemoryError:
        memory_failure.touch()
        raise
    finally:
        dist.destroy_process_group()


def sample_request(torch, path, settings, item, *, profile, fixture, **options):
    from .hardware import sequence_devices

    if not torch.cuda.device_count():
        raise RuntimeError("No CUDA device is assigned")
    requested = profile.get("sequence_parallel", settings.get("sequence_parallel", 1))
    legacy_distill = profile.get("model") in DISTILL_MODELS and not settings.get("distill", {}).get("release")
    if profile.get("embeddings_only") or legacy_distill:
        requested = 1
    if requested == "auto" and (profile.get("low_memory_inference")
            or constrained_inference(free_ram(), torch.cuda.mem_get_info(0)[0], settings)
            or (profile.get("dit", "bf16") != "bf16"
                and profile.get("dit_weight_fraction", settings.get("dit_weight_fraction")) is not None)):
        requested = 1
    metadata = read(Path(settings["checkpoint"]) / "transformer" / "config.json")
    head_groups = automatic_head_groups(settings, profile, item) if requested == "auto" else None
    devices = sequence_devices(torch, requested, item, int(metadata["num_attention_heads"]),
                               head_groups=head_groups)
    if requested == "auto" and not torch.distributed.is_nccl_available():
        devices = (0,)
    options.update(profile=profile, fixture=fixture)
    if len(devices) == 1:
        device_index = devices[0]
        if (torch.cuda.get_device_name(device_index) == "NVIDIA GeForce RTX 4090"
                and 46 * GIB <= torch.cuda.get_device_properties(device_index).total_memory <= 49 * GIB
                and profile.get("dit", "bf16") == "bf16"):
            # Multi-reference storyboard renders on this card hit the memory retry before step one.
            storyboard = (path.parent.name == "still" and item.get("request_mode") == "ref2v"
                          and len(item.get("references", ())) >= 3)
            qualified_1080p = (path.with_name("state.json").is_file()
                               and profiled_head_geometry(item, profile.get("encoder", "bf16"))
                               and tuple(item["native_resolution"]) == (1920, 1088))
            if storyboard or qualified_1080p:
                options["conservative"] = True
        generate(path, settings, item, **options, device_index=device_index)
    else:
        with tempfile.TemporaryDirectory(prefix="drama-nccl-") as scratch:
            rendezvous = (Path(scratch) / "store").as_uri()
            memory_failure = Path(scratch) / "oom"
            try:
                torch.multiprocessing.spawn(
                    parallel_rank, nprocs=len(devices),
                    args=(devices, rendezvous, memory_failure, path, settings, item, options),
                )
            except (torch.multiprocessing.ProcessRaisedException, torch.multiprocessing.ProcessExitedException):
                if requested != "auto":
                    raise
                print("Retrying parallel inference on one GPU", flush=True)
                retry = dict(options, conservative=options.get("conservative", False) or memory_failure.is_file())
                generate(path, settings, item, **retry, device_index=devices[0])


def main():
    from .models import discover

    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("file", type=Path)
    parser.add_argument("--conservative", action="store_true")
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--fixture", choices=("t2v", "mixed", "white-with-image"))
    parser.add_argument("--calibration", type=Path)
    args = parser.parse_args()
    deployment = discover(config(args.config))
    settings = deployment["video"]
    if settings.get("shared_text_encoder"):
        settings["_shared_language_model"] = deployment["llm"]
    request = {} if args.fixture else read(args.file)
    item = {} if args.fixture else request_item(args.file, request)
    profile = read(args.profile) if args.profile else request.get("_precision_profile",
                                                               settings.get("precision_profile", {}))
    encoder = profile.get("encoder", "bf16")
    dit = profile.get("dit", "bf16")
    if encoder not in {"bf16", "nvfp4", "nvfp4-emulated", "nvfp4-auto"} or dit not in {"bf16", "fp8", "int8"}:
        parser.error("Unknown text-encoder or DiT precision")
    calibration = args.calibration
    if calibration is None and profile.get("calibration"):
        calibration = Path(profile["calibration"])
    import torch

    try:
        sample_request(torch, args.file, settings, item, conservative=args.conservative, profile=profile,
                       fixture=args.fixture, calibration=calibration)
    except torch.cuda.OutOfMemoryError:
        if args.conservative:
            raise
        import os
        import sys

        print("Retrying with smaller chunks, lower residency and tiled decoding", flush=True)
        os.execv(sys.executable, [sys.executable, "-u", "-m", "drama.video_worker",
                                  *sys.argv[1:], "--conservative"])
    if request.get("project") and args.file.with_name("state.json").is_file():
        from .assets import publish_video

        job = read(args.file.with_name("state.json"))
        try:
            publish_video(Store(deployment["state"]), job["owner"], args.file.with_name("video.mp4"), job)
        except OSError:
            import logging

            logging.exception("Could not also publish this video to the project library")


if __name__ == "__main__":
    main()
