"""Load the Qwen decoder prefix used by H3's conditioning hook."""
from contextlib import ExitStack, contextmanager
from copy import deepcopy
from pathlib import Path
import re


@contextmanager
def restore_cpu_conditioning_weights(tdm):
    """Keep the original CPU storage when a resident text request stages weights on CUDA."""
    import torch

    original = tdm.conditioning_device

    @contextmanager
    def place(pipe, *args, **kwargs):
        encoder = pipe.text_encoder
        weights = encoder.state_dict()
        if any(tensor.device.type != "cpu" for tensor in weights.values()):
            raise ValueError("CPU-resident conditioning requires a CPU checkpoint")
        try:
            with original(pipe, *args, **kwargs) as staged:
                yield staged
        finally:
            torch.cuda.current_stream().synchronize()
            # Assign the original mapped storage after the offload hooks are removed.
            encoder.load_state_dict(weights, strict=True, assign=True)

    tdm.conditioning_device = place
    try:
        yield
    finally:
        tdm.conditioning_device = original


@contextmanager
def one_way_conditioning_offload(tdm, *, minimum_reserve_gib=8, minimum_resident_layers=0):
    """Reuse CPU weights when running text layers with limited VRAM."""
    from accelerate import cpu_offload
    from accelerate.hooks import remove_hook_from_module
    import torch

    from .placement import GIB, module_bytes

    original = tdm.conditioning_device
    report = {}

    @contextmanager
    def place(pipe, offload_blocks=None, *, reserve_gib=8):
        device = torch.device("cuda", torch.cuda.current_device())
        decoder = pipe.text_encoder.model.language_model
        layers = decoder.layers
        if reserve_gib < 8:
            raise ValueError("conditioning must reserve at least 8 GiB for transient work")
        reserve_gib = max(reserve_gib, minimum_reserve_gib)
        if offload_blocks is None:
            torch.cuda.empty_cache()
            needed = resident = 0
            for parameter in pipe.text_encoder.parameters():
                size = parameter.numel() * parameter.element_size()
                needed += size
                if parameter.is_cuda:
                    resident += size
            budget = max(0, torch.cuda.mem_get_info(device)[0] + resident - reserve_gib * GIB)
            offload_blocks = 0
            for block in layers[:len(layers) - minimum_resident_layers]:
                if needed <= budget:
                    break
                needed -= sum(t.numel() * t.element_size() for t in block.parameters())
                offload_blocks += 1

        if not 0 <= offload_blocks <= len(layers):
            raise ValueError("Invalid text encoder offload count")
        report.update(layers=offload_blocks, cpu_weight_bytes=sum(module_bytes(block) for block in layers[:offload_blocks]))
        if not offload_blocks:
            with original(pipe, 0, reserve_gib=reserve_gib) as staged:
                yield staged
            return

        decoder.layers = type(layers)(list(layers[offload_blocks:]))
        try:
            pipe.to(device)
        finally:
            decoder.layers = layers

        with ExitStack() as cleanup:
            for block in layers[:offload_blocks]:
                block.cpu()
                cleanup.callback(remove_hook_from_module, block, recurse=True)
                cpu_offload(block, execution_device=device, offload_buffers=True,
                            preload_module_classes=[type(block).__name__])
            yield offload_blocks

    tdm.conditioning_device = place
    try:
        yield report
    finally:
        tdm.conditioning_device = original


@contextmanager
def load_conditioning_prefix(tdm, *, local_cache=None, trim_inference=False, text_only=False):
    from transformers import Qwen3VLConfig, Qwen3VLForConditionalGeneration

    model_class = Qwen3VLForConditionalGeneration
    original = model_class.from_pretrained
    descriptor = model_class.__dict__.get("from_pretrained")
    encoder_path = (tdm.WEIGHTS / "text_encoder").resolve()
    depth = tdm.MINIMAX_H3_TEXT_ENCODER_LAYER
    details = {}

    def load(cls, source, *args, **kwargs):
        if source is None:
            return original(source, *args, **kwargs)
        path = Path(source) / (kwargs.get("subfolder") or "")
        if path.resolve() != encoder_path:
            return original(source, *args, **kwargs)
        cfg = kwargs.get("config")
        if cfg is None:
            cfg = Qwen3VLConfig.from_pretrained(encoder_path, local_files_only=True)
        if type(cfg) is not Qwen3VLConfig:
            raise ValueError("Unexpected config for the H3 text encoder")
        cfg = deepcopy(cfg)
        text = cfg.text_config
        full_depth = text.num_hidden_layers
        layer_types = getattr(text, "layer_types", None)
        if not 0 < depth < full_depth:
            raise ValueError("The H3 text encoder prefix is outside the checkpoint")
        text.num_hidden_layers = depth
        if layer_types is not None:
            text.layer_types = layer_types[:depth]
        want_info = kwargs.get("output_loading_info", False)
        kwargs.update(config=cfg, output_loading_info=True)
        if local_cache:
            from .text_cache import verified_copy

            if local := verified_copy(encoder_path, local_cache):
                source = str(local)
                kwargs.pop("subfolder", None)
                details["worker_local_checkpoint"] = True
        model, info = original(source, *args, **kwargs)
        if any(info.get(name) for name in ("missing_keys", "mismatched_keys", "error_msgs", "conversion_errors")):
            raise ValueError("The retained Qwen weights did not load exactly")
        for name in info["unexpected_keys"]:
            match = re.match(r"model\.language_model\.layers\.(\d+)\.", name)
            if not match or not depth <= int(match[1]) < full_depth:
                raise ValueError(f"Unexpected Qwen checkpoint tensor: {name}")
        if len(model.model.language_model.layers) != depth:
            raise ValueError("Loaded Qwen decoder differs from the H3 conditioning depth")
        if trim_inference:
            from torch.nn import Identity

            from .placement import module_bytes

            language = model.model.language_model
            unused = [(model, "lm_head"), (language, "norm")]
            if text_only:
                unused.append((model.model, "visual"))
            details["removed_inference_bytes"] = sum(module_bytes(getattr(parent, name)) for parent, name in unused)
            for parent, name in unused:
                setattr(parent, name, Identity())
        # H3 checks the original decoder depth before its forward hook
        # captures the prefix output. Match the original trimmed runtime.
        for metadata in (model.config.text_config, model.model.config.text_config, model.model.language_model.config):
            metadata.num_hidden_layers = full_depth
            if layer_types is not None:
                metadata.layer_types = layer_types
        details.update(loaded_layers=depth, checkpoint_layers=full_depth)
        return (model, info) if want_info else model

    model_class.from_pretrained = classmethod(load)
    try:
        yield details
    finally:
        if descriptor is None:
            del model_class.from_pretrained
        else:
            model_class.from_pretrained = descriptor
