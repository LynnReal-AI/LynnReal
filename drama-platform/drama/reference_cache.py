"""Reuse native VAE conditioning while keeping each request's prompt and layout."""
from contextlib import contextmanager
import hashlib
from inspect import getfile
import json
import os
from pathlib import Path
import pickle
import tempfile

from .text_cache import snapshot


def cache_key(item, device, sampler, tdm, torch, packing, *, across_prompts=False):
    from diffusers import AutoencoderKLMiniMaxH3, AutoencoderKLMiniMaxH3Audio
    from PIL import __version__ as pillow_version

    sources = []
    for reference in item["references"]:
        path = Path(reference["path"])
        with path.open("rb") as source:
            sources.append((path.suffix.lower(), hashlib.file_digest(source, "sha256").hexdigest()))
    geometry = {key: item.get(key) for key in (
        "mode", "native_resolution", "frames", "aligned_indices", "reference_image_short_edge",
        "reference_initialization_only", "reference_motion_with_style", "pin_video_start",
    )}
    files = [Path(module.__file__) for module in (sampler, tdm, packing)]
    files.extend(Path(getfile(codec)) for codec in (AutoencoderKLMiniMaxH3, AutoencoderKLMiniMaxH3Audio))
    files.extend(Path(packing.__file__).with_name(name) for name in ("packing_ref2va.py", "before_encoder.py", "encoders.py"))
    stats = [(file.name, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
             for file in files if (stat := file.stat())]
    execution = (
        torch.__version__, torch.version.cuda, torch.cuda.get_device_name(device),
        torch.cuda.get_device_capability(device), torch.backends.cudnn.version(),
        torch.backends.cudnn.allow_tf32, torch.backends.cudnn.deterministic, torch.backends.cudnn.benchmark,
        torch.backends.cuda.matmul.allow_tf32, torch.backends.cuda.matmul.allow_bf16_reduced_precision_reduction,
        os.environ.get("DRAMA_NATIVE_ATTENTION"), pillow_version,
    )
    prompt_scope = ("media", 1) if across_prompts else item["prompt"].strip()
    key = (geometry, sources, prompt_scope, execution, stats,
           [snapshot(tdm.WEIGHTS / name) for name in ("vae", "audio_vae")])
    return hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()


def save(path, entry, torch, references=None):
    fields = {key: value for key, value in entry.items() if key not in {"caption", "prompt", "layout"}}
    fields["layout"] = vars(entry["layout"])
    record = {"key": path.stem, "entry": fields}
    if references is not None:
        record["references"] = references
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".conditioning-")
    try:
        with os.fdopen(fd, "wb") as stream:
            torch.save(record, stream)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)
    latest = sorted(path.parent.glob("*.pt"), key=lambda candidate: candidate.stat().st_mtime_ns, reverse=True)
    for candidate in latest[4:]:
        candidate.unlink(missing_ok=True)


@contextmanager
def capture_reference_geometry():
    from diffusers.modular_pipelines.minimax_h3 import packing_ref2va

    native = packing_ref2va.build_ref2va_packed_sequence
    geometry = []

    def capture(text_token_tags, references, *args, **kwargs):
        layout = native(text_token_tags, references, *args, **kwargs)
        properties = ("kind", "has_audio", "num_latent_frames", "latent_height", "latent_width", "num_audio_latents")
        geometry[:] = [{name: getattr(reference, name) for name in properties} for reference in references]
        return layout

    packing_ref2va.build_ref2va_packed_sequence = capture
    try:
        yield geometry
    finally:
        packing_ref2va.build_ref2va_packed_sequence = native


def rebuild_layout(mode, text_tags, fields, references, packing):
    shape, audio_frames, patch = fields["latent_shape"], fields["num_audio"], (1, 2, 2)
    if mode in {"i2v", "fl2v"}:
        anchors = ("first", "last") if mode == "fl2v" else ("first",)
        return packing.build_packed_sequence(text_tags, *shape, audio_frames, patch, anchors)
    if references:
        from diffusers.modular_pipelines.minimax_h3 import packing_ref2va

        prepared = [packing_ref2va.MiniMaxH3PreparedReference(**reference) for reference in references]
        return packing_ref2va.build_ref2va_packed_sequence(text_tags, prepared, *shape, audio_frames, patch)
    return None


def prepare(item, device, sampler, tdm, torch, cache, *, across_prompts=False):
    from diffusers.modular_pipelines.minimax_h3 import packing

    mode = item["mode"]
    across_prompts = (across_prompts and mode in {"i2v", "fl2v", "ref2v"}
                      and not (item.get("reference_initialization_only") or item.get("reference_motion_with_style")))
    path = None
    cached_tags = None
    try:
        key = cache_key(item, device, sampler, tdm, torch, packing, across_prompts=across_prompts)
        path = cache / f"{key}.pt"
        if path.is_file():
            record = torch.load(path, weights_only=True, map_location="cpu", mmap=True)
            if record["key"] != path.stem:
                raise ValueError("Reference conditioning cache key mismatch")
            fields = record["entry"]
            layout = packing.MiniMaxH3PackedSequence(**fields["layout"])
            cached_tags = layout.token_tags[layout.text_indices]
    except (OSError, EOFError, AttributeError, KeyError, ValueError, RuntimeError, TypeError,
            IndexError, pickle.UnpicklingError):
        pass
    if cached_tags is not None:
        text, receipt = sampler.encode_prompt(item, tdm)
        text_tags = text["text_token_tags"].cpu()
        if not torch.equal(cached_tags, text_tags):
            layout = None
            if across_prompts:
                try:
                    layout = rebuild_layout(mode, text_tags, fields, record.get("references"), packing)
                except (KeyError, TypeError, ValueError, RuntimeError, IndexError):
                    pass
        if layout is not None:
            receipt["cache_file"] = str(sampler.CONDITIONING_CACHE / f"{receipt['key']}.pt")
            receipt["reference_cache_hit"] = True
            return dict(fields, layout=layout, prompt=text["prompt_embeds"], caption=item["prompt"].strip()), receipt

    references = None
    if across_prompts and mode == "ref2v":
        with capture_reference_geometry() as references:
            entry, receipt = sampler.prepare_entry(item, device, tdm, torch)
    else:
        entry, receipt = sampler.prepare_entry(item, device, tdm, torch)
    receipt["reference_cache_hit"] = False
    if path is not None:
        try:
            save(path, entry, torch, references)
        except (OSError, RuntimeError, TypeError) as exc:
            print(f"Could not cache reference conditioning ({type(exc).__name__})", flush=True)
    return entry, receipt
