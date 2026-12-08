"""Fit an NVFP4 projection residual on the text encoder's actual activations."""
import argparse
from contextlib import contextmanager, nullcontext
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

from .quant_bench import CALIBRATION
from .state import config, read, write


def fit_residual(inputs, residual, rank, ridge=.01):
    import torch

    if inputs.ndim != 2 or residual.ndim != 2 or len(inputs) != len(residual) or rank < 1:
        raise ValueError("Projection regression requires paired activation matrices and a positive rank")
    x, error = inputs.float(), residual.float()
    rank = min(rank, *error.shape)
    with torch.random.fork_rng(devices=[x.device] if x.is_cuda else []):
        torch.random.default_generator.manual_seed(127)
        if x.is_cuda:
            torch.cuda.default_generators[x.device.index].manual_seed(127)
        _, _, basis = torch.pca_lowrank(error, q=min(rank + 8, *error.shape), center=False, niter=3)
    right = basis[:, :rank].contiguous()
    gram = x @ x.T
    gram.diagonal().add_(ridge * gram.diagonal().mean().clamp_min(1e-8))
    left = (x.T @ torch.linalg.solve(gram, error @ right)).T.contiguous()
    return left, right


def fit_weight_residual(samples, residual, rank, *, context=None):
    """Fit a matrix residual using the activation energy of each input channel."""
    import torch

    moments = [sample.to(residual.device, dtype=torch.float32).square().mean(0) for sample in samples]
    energy = torch.stack(moments).mean(0)
    target = residual
    if context is not None:
        metric = context.T @ context
        metric.diagonal().add_(metric.diagonal().mean().clamp_min(1e-8) * 1e-4)
        factor = torch.linalg.cholesky(metric).T
        target = factor @ residual
    weighted = target * energy.clamp_min(1e-8).sqrt()
    _, vectors = torch.linalg.eigh(weighted @ weighted.T)
    directions = vectors[:, -min(rank, residual.shape[0]):].contiguous()
    right = directions if context is None else torch.linalg.solve_triangular(factor, directions, upper=True)
    return (directions.T @ target).contiguous(), right.contiguous()


def context_projection(checkpoint, device, adapter=None):
    import torch
    from safetensors import safe_open

    directory = Path(checkpoint) / "transformer"
    weight_map = json.loads((directory / "diffusion_pytorch_model.safetensors.index.json").read_text())["weight_map"]
    name = "context_embedder.weight"
    with safe_open(directory / weight_map[name], framework="pt") as shard:
        weight = shard.get_tensor(name)
        if adapter is not None:
            weight = weight.to(device, dtype=torch.bfloat16)
        weight = weight.to(device, dtype=torch.float32)
    if adapter is not None:
        # The verified eight-step adapter has alpha == rank and load scale 1.
        prefix = "base_model.model.context_embedder"
        with safe_open(adapter, framework="pt") as shard:
            a = shard.get_tensor(f"{prefix}.lora_A.weight").to(weight)
            b = shard.get_tensor(f"{prefix}.lora_B.weight").to(weight)
        weight.addmm_(b, a)
    return weight


def activation_tile_errors(samples, weight, bias, approximate, *, context=None):
    """Rank each tile by its worst normalized error across calibration prompts."""
    import torch
    from torch.nn.functional import linear

    errors = []
    for sample in samples:
        sample = sample.to(weight.device)
        target = linear(sample, weight, bias).float()
        delta = approximate(sample).float() - target
        tiles = delta.reshape(len(sample), -1, 128)
        if context is None:
            error = tiles.square().mean((0, 2))
        else:
            projected = tiles.transpose(0, 1) @ context.reshape(context.shape[0], -1, 128).permute(1, 2, 0)
            error = projected.square().mean((1, 2))
            target = linear(target, context)
        errors.append(error / target.square().mean().clamp_min(1e-8))
    return torch.stack(errors).amax(0)


def conditioning_tile_errors(samples, shortcuts, weight, bias, low, *, context=None):
    """Rank quantized tiles after the final text layer's BF16 residual addition."""
    import torch
    from torch.nn.functional import linear

    from .quantization import eager_nvfp4, emulated_nvfp4

    prompts = []
    for sample, shortcut in zip(samples, shortcuts, strict=True):
        sample = sample.to(weight.device)
        shortcut = shortcut.to(weight.device)
        baseline = linear(sample, weight, bias) + shortcut
        first = eager_nvfp4(sample.float())
        refined = first + eager_nvfp4(sample.float() - first)
        metric = baseline.float() if context is None else linear(baseline.float(), context)
        energy = metric.square().mean().clamp_min(1e-8)
        prompts.append((first, refined, shortcut, baseline, energy))
    scores = []
    for start in range(0, weight.shape[0], 128):
        rows = slice(start, start + 128)
        first_weight = low[rows].float()
        second_weight = emulated_nvfp4(weight[rows].float() - first_weight)
        bias_tile = None if bias is None else bias[rows].float()
        context_tile = None if context is None else context[:, rows]
        errors = []
        for first, refined, shortcut, baseline, energy in prompts:
            projected = linear(refined, first_weight, bias_tile) + linear(first, second_weight)
            final = projected.to(weight.dtype) + shortcut[:, rows]
            delta = final.float() - baseline[:, rows].float()
            if context_tile is not None:
                delta = linear(delta, context_tile)
            errors.append(delta.square().mean() / energy)
        scores.append(torch.stack(errors).amax())
    return torch.stack(scores)


def sensitive_input_tiles(samples, weight_error, fraction):
    """Identify input tiles that contribute most to projection error."""
    import torch

    tile = 128
    if weight_error.shape[-1] % tile or weight_error.shape[-1] < 2 * tile:
        raise ValueError("Mixed NVFP4 input requires at least two complete input tiles")
    energies = []
    for sample in samples:
        value = sample.to(weight_error.device, torch.float32).square().mean(0)
        energies.append(value / value.mean().clamp_min(1e-8))
    activation_energy = torch.stack(energies).amax(0)
    error_energy = weight_error.float().square().mean(0)
    scores = (activation_energy * error_energy).reshape(-1, tile).sum(1)
    count = min(len(scores) - 1, max(1, round(fraction * len(scores))))
    return scores.argsort(descending=True, stable=True)[:count].sort().values


def calibrate(settings, output, heldout, projection, fraction, rank, *,
              encoder="nvfp4-emulated", training=CALIBRATION, selection="weights", preserve_input_fraction=0.,
              residual_method="activation-ridge", context_weighted=False, emulate_refinement=False,
              emulate_weight_residual=False, activation_residual_rank=0, distilled=False):
    import torch
    from torch.nn.functional import linear

    from .hardware import gpu_family, nvfp4_backend, nvfp4_runtime_key, use_native_attention_libraries
    from .quantization import (
        MixedNVFP4Output, corrected_projection_rows, emulated_nvfp4, native_corrected_projection_rows,
        native_nvfp4_linear, nvfp4_output_rows, refined_fp4_activations, retain_nvfp4_input_tiles,
    )
    from .text_encoder import load_conditioning_prefix, one_way_conditioning_offload

    training = tuple(dict.fromkeys(prompt.strip() for prompt in training))
    heldout = tuple(dict.fromkeys(prompt.strip() for prompt in heldout))
    if (not 0 < fraction <= 1 or rank < 1 or not training or not heldout or "" in (*training, *heldout)
            or set(training) & set(heldout)):
        raise ValueError("Calibration and held-out prompts must be disjoint and NVFP4 fraction must be in (0, 1]")
    if encoder not in {"nvfp4", "nvfp4-emulated"}:
        raise ValueError("Unknown NVFP4 calibration backend")
    if selection not in {"weights", "activations", "post-residual", "post-residual-context"} or (
        selection != "weights" and fraction >= 1
    ):
        raise ValueError("Activation-based selection requires partial NVFP4 output rows")
    if (not 0 <= preserve_input_fraction < 1
            or (preserve_input_fraction and (encoder != "nvfp4-emulated" or fraction >= 1))):
        raise ValueError("Input tile protection requires partial emulated NVFP4 output rows")
    if residual_method not in ("activation-ridge", "weighted-svd"):
        raise ValueError("Unknown projection residual method")
    weighted_svd = residual_method == "weighted-svd"
    if weighted_svd and selection == "weights":
        raise ValueError("Weighted residuals require activation-selected output rows")
    if context_weighted and not weighted_svd:
        raise ValueError("DiT context weighting requires the weighted projection residual")
    if emulate_refinement and (encoder != "nvfp4-emulated" or not weighted_svd or preserve_input_fraction):
        raise ValueError("Simulated refinement requires an emulated NVFP4 tile with quantized activations")
    if emulate_weight_residual and not emulate_refinement:
        raise ValueError("The NVFP4 weight residual requires simulated activation refinement")
    post_residual_context = selection == "post-residual-context"
    post_residual = selection == "post-residual" or post_residual_context
    if post_residual_context and not context_weighted:
        raise ValueError("Post-residual context selection requires the DiT context weights")
    if post_residual and (not emulate_weight_residual or projection != "layers.49.mlp.down_proj"):
        raise ValueError("Post-residual selection requires the two-component NVFP4 down projection in the last H3 text layer")
    if activation_residual_rank and (not post_residual or not 1 <= activation_residual_rank <= 128):
        raise ValueError("Activation residual refinement requires post-residual selection and a rank in [1, 128]")
    torch.set_num_threads(4)
    device = torch.device("cuda", 0)
    torch.cuda.set_device(device)
    family = gpu_family(torch.cuda.get_device_capability(device))
    native_runtime = None
    if family == "blackwell":
        use_native_attention_libraries()
    if encoder == "nvfp4":
        if nvfp4_backend(family, device) != "nvfp4":
            raise RuntimeError("Native NVFP4 is unavailable on this GPU and runtime")
        native_runtime = nvfp4_runtime_key(torch, device)

    sys.path.insert(0, settings["sampler"])
    import infer
    import tdm30_runtime as tdm

    adapter = None
    if distilled:
        from .distill import describe

        checkpoint, adapter, _, identity, _, _ = describe(settings.get("distill"))
    else:
        checkpoint = Path(settings["checkpoint"])
        identity = infer.verify_export(checkpoint, False)

    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    tdm.WEIGHTS = Path(settings["conditioning_root"])
    for component in ("text_encoder", "processor"):
        if (tdm.WEIGHTS / component).resolve(strict=True) != (checkpoint / component).resolve(strict=True):
            raise ValueError("NVFP4 calibration requires the selected checkpoint's conditioning components")
    activations = []
    shortcuts = []
    params = {}

    def capture_input(module, args):
        (value,) = args
        flat = value.detach().reshape(-1, value.shape[-1])
        # Native activation scales depend on every row of the prompt.
        activations.append(flat.cpu())

    def capture_shortcut(module, args):
        (value,) = args
        shortcuts.append(value.detach().flatten(0, -2).cpu())

    @contextmanager
    def observe(model):
        with tdm.conditioning_layer(model):
            layer = model.language_model.get_submodule(projection)
            if not params:
                params["weight"] = layer.weight.detach().cpu()
                params["bias"] = layer.bias.detach().cpu() if layer.bias is not None else None
            handle = layer.register_forward_pre_hook(capture_input)
            shortcut_handle = (model.language_model.layers[49].post_attention_layernorm
                               .register_forward_pre_hook(capture_shortcut)) if post_residual else None
            try:
                yield
            finally:
                handle.remove()
                if shortcut_handle is not None:
                    shortcut_handle.remove()

    captures = []
    shortcut_captures = []
    placement = one_way_conditioning_offload(tdm) if (
        torch.cuda.mem_get_info()[0] < 64 * 2**30 and settings.get("one_way_text_offload")
    ) else nullcontext()
    pipe = None
    try:
        with (torch.no_grad(), load_conditioning_prefix(tdm, local_cache=settings.get("local_text_weight_cache")),
              placement):
            # Run H3's text-only step with the same placement for every prompt.
            # The request path returns resident weights to CPU after each prompt.
            pipe = tdm.MiniMaxH3TextEncoderStep().init_pipeline(
                str(tdm.WEIGHTS), components_manager=tdm.ComponentsManager(),
            )
            pipe.load_components(dtype=torch.bfloat16, pretrained_model_name_or_path=str(tdm.WEIGHTS),
                                 local_files_only=True)
            decoder = pipe.text_encoder.model.language_model
            decoder.layers = type(decoder.layers)(list(decoder.layers[:tdm.MINIMAX_H3_TEXT_ENCODER_LAYER]))
            with tdm.conditioning_device(pipe), observe(pipe.text_encoder.model):
                for prompt in (*training, *heldout):
                    activations.clear()
                    shortcuts.clear()
                    pipe(prompt=prompt, output=["prompt_embeds", "text_token_tags"], keyframes=[])
                    if not activations:
                        raise RuntimeError("Calibration must observe a fresh text encoder forward")
                    captures.append(torch.cat(activations))
                    if post_residual:
                        if len(shortcuts) != len(activations):
                            raise RuntimeError("Could not pair text projection inputs with the last residual")
                        shortcut_captures.append(torch.cat(shortcuts))
            del decoder
    finally:
        del pipe
        tdm.release_memory()

    with torch.no_grad():
        weight = params["weight"].cuda()
        bias = params["bias"]
        bias = None if bias is None else bias.cuda()
        context = context_projection(checkpoint, device, adapter) if context_weighted else None
        if context is not None and context.shape[1] != weight.shape[0]:
            raise ValueError("The text encoder output is incompatible with the DiT context projection")
        tiles = None
        input_tiles = None
        train_captures = captures[:len(training)]
        if encoder == "nvfp4":
            layer = torch.nn.Linear(weight.shape[1], weight.shape[0], bias=bias is not None, device="meta")
            layer.weight = torch.nn.Parameter(weight, requires_grad=False)
            if bias is not None:
                layer.bias = torch.nn.Parameter(bias, requires_grad=False)
            if fraction < 1:
                errors = None
                if selection == "activations":
                    full = native_nvfp4_linear(deepcopy(layer))
                    errors = activation_tile_errors(train_captures, weight, bias, full)
                    del full
                rows, retained = nvfp4_output_rows(weight, emulated_nvfp4(weight), fraction, errors=errors)
                approximate_projection = MixedNVFP4Output(layer, rows, retained)
            else:
                approximate_projection = native_nvfp4_linear(layer)
        else:
            low = emulated_nvfp4(weight)

            def approximate_projection(value):
                return linear(value, low, bias)

            if fraction < 1:
                scale_probe = approximate_projection
                if emulate_refinement and not post_residual:
                    low_fp32 = low.float()
                    probe_bias = None if bias is None else bias.float()

                    def scale_probe(sample):
                        inputs = refined_fp4_activations(sample.float())
                        return linear(inputs, low_fp32, probe_bias).to(sample.dtype)
                if post_residual:
                    errors = conditioning_tile_errors(
                        train_captures, shortcut_captures[:len(training)], weight, bias, low,
                        context=context if post_residual_context else None,
                    )
                else:
                    errors = (activation_tile_errors(train_captures, weight, bias, scale_probe, context=context)
                              if selection == "activations" else None)
                if emulate_refinement and not post_residual:
                    del low_fp32
                rows, retained = nvfp4_output_rows(weight, low, fraction, errors=errors)
                low.index_copy_(0, retained, weight.index_select(0, retained))
                if preserve_input_fraction:
                    weight_error = weight.index_select(0, rows).float() - low.index_select(0, rows).float()
                    input_tiles = sensitive_input_tiles(train_captures, weight_error, preserve_input_fraction)
                    retain_nvfp4_input_tiles(weight, low, rows, input_tiles)

        if selection != "weights":
            tiles = (rows[::128] // 128).cpu()
        weight_residual = None
        if weighted_svd:
            if encoder == "nvfp4":
                low_weight = approximate_projection.low.weight
                low_bias = approximate_projection.low.bias
                restored_weight = low_weight.dequantize(torch.float32)
                corrected_rows = native_corrected_projection_rows
            else:
                low_weight = restored_weight = low.index_select(0, rows).float()
                low_bias = None if bias is None else bias.index_select(0, rows).float()
                corrected_rows = corrected_projection_rows
            delta = weight.index_select(0, rows).float() - restored_weight
            if emulate_weight_residual:
                weight_residual = emulated_nvfp4(delta)
                delta = delta - weight_residual
            selected_context = None if context is None else context.index_select(1, rows)
            left, right = fit_weight_residual(train_captures, delta, rank, context=selected_context)
            train_count = sum(len(sample) for sample in train_captures)
        else:
            train_rows, train_residuals = [], []
            for sample in train_captures:
                sample = sample.cuda()
                stride = max(1, (len(sample) + 511) // 512)
                difference = linear(sample, weight, bias).float() - approximate_projection(sample).float()
                train_rows.append(sample[::stride])
                train_residuals.append(difference[::stride])
            train = torch.cat(train_rows)
            train_count = len(train)
            residual = torch.cat(train_residuals)
            left, right = fit_residual(train, residual, rank)
        weight_left, weight_right = left, right
        if activation_residual_rank:
            target_weight = weight.index_select(0, rows)
            target_bias = None if bias is None else bias.index_select(0, rows)
            sampled_rows, sampled_errors = [], []
            limit = max(1, 1536 // len(training))
            for sample, shortcut in zip(train_captures, shortcut_captures[:len(training)], strict=True):
                sample = sample.to(weight.device)
                shortcut = shortcut.to(weight.device).index_select(1, rows)
                target = linear(sample, target_weight, target_bias) + shortcut
                predicted = corrected_projection_rows(
                    sample, low_weight, low_bias, weight_left, weight_right,
                    emulate_refinement=True, weight_residual=weight_residual,
                ) + shortcut
                stride = max(1, (len(sample) + limit - 1) // limit)
                sampled_rows.append(sample[::stride])
                sampled_errors.append(target[::stride].float() - predicted[::stride].float())
            extra_left, extra_right = fit_residual(
                torch.cat(sampled_rows), torch.cat(sampled_errors), activation_residual_rank, ridge=.05,
            )
            left = torch.cat((left, extra_left))
            right = torch.cat((right, extra_right), dim=1)
        report = []
        for prompt, sample in zip(heldout, captures[len(training):], strict=True):
            sample = sample.cuda()
            target = linear(sample, weight, bias)
            approximate = approximate_projection(sample)
            if weighted_svd:
                if emulate_refinement:
                    inputs = refined_fp4_activations(sample.float())
                    raw_tile = linear(inputs, low_weight, low_bias).to(target.dtype)
                    approximate = approximate.index_copy(-1, rows, raw_tile)
                    corrected = corrected_rows(sample, low_weight, low_bias, left, right, emulate_refinement=True,
                                               weight_residual=weight_residual)
                else:
                    corrected = corrected_rows(sample, low_weight, low_bias, left, right)
                aligned = approximate.index_copy(-1, rows, corrected)
            else:
                aligned = (approximate.float() + linear(linear(sample.float(), left), right)).to(target.dtype)
            denominator = target.float().norm().clamp_min(1e-8)
            metrics = {
                "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
                "rows": len(sample),
                "quantized_relative_error": ((approximate.float() - target.float()).norm() / denominator).item(),
                "corrected_relative_error": ((aligned.float() - target.float()).norm() / denominator).item(),
                "exact_bf16_element_fraction": (aligned == target).float().mean().item(),
            }
            if context is not None:
                projected = linear(target.float(), context)
                denominator = projected.norm().clamp_min(1e-8)
                metrics["corrected_dit_context_error"] = (
                    linear(aligned.float() - target.float(), context).norm() / denominator
                ).item()
            if post_residual:
                shortcut = shortcut_captures[len(training) + len(report)].to(weight.device)
                reference_embedding = target + shortcut
                aligned_embedding = aligned + shortcut
                denominator = reference_embedding.float().norm().clamp_min(1e-8)
                metrics["conditioning_relative_error"] = (
                    (aligned_embedding.float() - reference_embedding.float()).norm() / denominator
                ).item()
                metrics["exact_conditioning_fraction"] = (aligned_embedding == reference_embedding).float().mean().item()
                if context is not None:
                    denominator = linear(reference_embedding.float(), context).norm().clamp_min(1e-8)
                    metrics["conditioning_context_relative_error"] = (
                        linear(aligned_embedding.float() - reference_embedding.float(), context).norm() / denominator
                    ).item()
                if activation_residual_rank:
                    before = corrected_projection_rows(
                        sample, low_weight, low_bias, weight_left, weight_right,
                        emulate_refinement=True, weight_residual=weight_residual,
                    )
                    prior = approximate.index_copy(-1, rows, before) + shortcut
                    metrics["weight_only_conditioning_relative_error"] = (
                        (prior.float() - reference_embedding.float()).norm()
                        / reference_embedding.float().norm().clamp_min(1e-8)
                    ).item()
            report.append(metrics)
    factors = {"left": left.cpu(), "right": right.cpu()}
    if weighted_svd:
        factors["method"] = residual_method
    if emulate_refinement:
        factors["emulate_refinement"] = True
    if emulate_weight_residual:
        factors["emulate_weight_residual"] = True
    if tiles is not None:
        factors["tiles"] = tiles
    if input_tiles is not None:
        factors["input_tiles"] = input_tiles.cpu()
    artifact = {"checkpoint": list(identity), "encoder": encoder, "fraction": fraction,
                "native_runtime": native_runtime,
                "projections": {projection: factors}}
    pending = output / ".projection-correction.pending"
    torch.save(artifact, pending)
    pending.replace(output / "projection-correction.pt")
    write(output / "heldout.json", {"encoder": encoder, "rank": left.shape[0], "train_rows": train_count,
                                    "residual_method": residual_method,
                                    "activation_residual_rank": activation_residual_rank,
                                    "context_weighted": context_weighted,
                                    "emulate_refinement": emulate_refinement,
                                    "emulate_weight_residual": emulate_weight_residual,
                                    "selection": selection, "tiles": tiles.tolist() if tiles is not None else None,
                                    "bf16_input_tiles": input_tiles.tolist() if input_tiles is not None else [],
                                    "train_prompts": len(training), "results": report})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--heldout-input", type=Path, action="append", required=True)
    parser.add_argument("--calibration-input", type=Path, action="append", default=[])
    parser.add_argument("--encoder", choices=("nvfp4", "nvfp4-emulated"), default="nvfp4-emulated")
    parser.add_argument("--projection", default="layers.49.mlp.down_proj")
    parser.add_argument("--fraction", type=float, default=.25)
    parser.add_argument("--rank", type=int, default=64)
    parser.add_argument("--selection", choices=("weights", "activations", "post-residual", "post-residual-context"),
                        default="weights")
    parser.add_argument("--preserve-input-fraction", type=float, default=0.)
    parser.add_argument("--residual-method", choices=("activation-ridge", "weighted-svd"), default="activation-ridge")
    parser.add_argument("--context-weighted", action="store_true")
    parser.add_argument("--emulate-refinement", action="store_true")
    parser.add_argument("--emulate-weight-residual", action="store_true")
    parser.add_argument("--activation-residual-rank", default=0, type=int)
    parser.add_argument("--distilled", action="store_true", help="Calibrate for the eight-step checkpoint and adapter")
    args = parser.parse_args()
    calibrate(config(args.config)["video"], args.output, tuple(read(p)["prompt"] for p in args.heldout_input),
              args.projection, args.fraction, args.rank, encoder=args.encoder, selection=args.selection,
              preserve_input_fraction=args.preserve_input_fraction,
              residual_method=args.residual_method,
              context_weighted=args.context_weighted,
              emulate_refinement=args.emulate_refinement,
              emulate_weight_residual=args.emulate_weight_residual,
              activation_residual_rank=args.activation_residual_rank,
              distilled=args.distilled,
              training=(*CALIBRATION, *(read(p)["prompt"] for p in args.calibration_input)))
