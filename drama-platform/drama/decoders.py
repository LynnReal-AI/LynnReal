"""Load only the pretrained parameters used by the H3 output decoders."""
from collections import defaultdict

from .state import read


def load_decoder(model_class, directory, unused, torch):
    from accelerate import init_empty_weights
    from safetensors import safe_open

    with init_empty_weights(include_buffers=False):
        model = model_class.from_config(model_class.load_config(directory, local_files_only=True))
    expected = model.state_dict()
    skipped = {name for name in expected if name.split(".", 1)[0] in unused}
    if not skipped:
        raise ValueError("The codec exposes no matching encoder components")
    index = directory / "diffusion_pytorch_model.safetensors.index.json"
    files = defaultdict(set)
    if index.is_file():
        entries = read(index)["weight_map"]
        if entries.keys() != expected.keys():
            raise ValueError("Codec checkpoint index differs from the model")
        for name, shard in entries.items():
            files[shard].add(name)
    else:
        files["diffusion_pytorch_model.safetensors"] = set(expected)

    state = {}
    for shard, keys in files.items():
        active = keys - skipped
        if not active:
            continue
        with safe_open(str(directory / shard), framework="pt", device="cpu") as data:
            if set(data.keys()) != keys:
                raise ValueError("Codec shard contains unexpected weights")
            for name in active:
                value = data.get_tensor(name)
                original = expected[name]
                if value.shape != original.shape:
                    raise ValueError(f"Codec tensor shape differs for {name}")
                dtype = torch.float32 if original.is_floating_point() else original.dtype
                state[name] = value.to(dtype=dtype)
    for name in unused:
        delattr(model, name)
    model.load_state_dict(state, strict=True, assign=True)
    removed = sum(expected[name].numel() * expected[name].element_size() for name in skipped)
    return model.eval(), removed


def h3_decoders(tdm, device, *, decoder_only=False, local_weights=None):
    if not decoder_only:
        return tdm.Decoders(device)

    import torch
    from diffusers import AutoencoderKLMiniMaxH3, AutoencoderKLMiniMaxH3Audio
    from safetensors import SafetensorError

    video_source = tdm.WEIGHTS / "vae"
    audio_source = tdm.WEIGHTS / "audio_vae"
    video_dir, audio_dir = video_source, audio_source
    if local_weights:
        from .text_cache import verified_copy

        try:
            video_dir = verified_copy(video_source, local_weights) or video_source
            audio_dir = verified_copy(audio_source, local_weights) or audio_source
        except (OSError, ValueError):
            video_dir, audio_dir = video_source, audio_source
    try:
        vae, video_bytes = load_decoder(AutoencoderKLMiniMaxH3, video_dir, ("encoder", "quant_conv"), torch)
        audio, audio_bytes = load_decoder(AutoencoderKLMiniMaxH3Audio, audio_dir,
                                          ("encoder", "pre_block", "logs_proj", "mean_proj"), torch)
    except (KeyError, OSError, ValueError, RuntimeError, SafetensorError) as exc:
        print(f"Decoder-only checkpoint load unavailable ({type(exc).__name__})", flush=True)
        vae = None
    if vae is None:
        return tdm.Decoders(device)
    codecs = tdm.Decoders.__new__(tdm.Decoders)
    codecs.device = device
    codecs.vae = vae.to(device)
    codecs.audio_vae = audio.to(device)
    codecs.native_attention(codecs.vae, codecs.audio_vae)
    codecs.removed_encoder_bytes = video_bytes + audio_bytes
    codecs.local_codec_weights = video_dir != video_source or audio_dir != audio_source
    return codecs
