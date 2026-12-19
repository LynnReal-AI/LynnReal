"""Prepare custom MiniMax H3 reference inputs for Omni 2."""

from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
import json
import subprocess


REFERENCE_TASKS = ("ti2v", "ref-image", "ref-video", "audio-ref", "ref2v",
                   "body-pose", "hand-pose", "video-edit", "image-edit")
KINDS = ("image", "video", "aligned-video", "audio", "structure")
ALIGNED = {"aligned-video", "structure"}
WHITE = {"white-with-image", "white-without-image"}
UNIFORM_CONTROL = {"body-pose", "hand-pose", "video-edit"}


@dataclass(frozen=True)
class Reference:
    kind: str
    path: Path

    @property
    def media(self):
        return "video" if self.kind in ALIGNED else self.kind


def parse_reference(value):
    kind, separator, path = value.partition(":")
    if not separator or kind not in KINDS or not path:
        raise ValueError(f"Use --ref KIND:PATH with KIND in {', '.join(KINDS)}")
    return Reference(kind, Path(path).resolve(strict=True))


def request_references(args):
    if args.first_image or args.last_image:
        if args.case != "ti2v" or not args.first_image or args.ref:
            raise ValueError("Use --first-image and optional --last-image with ti2v")
        return [Reference("image", p.resolve(strict=True))
                for p in (args.first_image, args.last_image) if p]
    return [parse_reference(value) for value in args.ref]


def validate_media(case, refs):
    kinds = [ref.kind for ref in refs]
    media = [ref.media for ref in refs]
    if case == "t2v":
        if refs:
            raise ValueError("T2V uses text only")
        return []
    if not refs or all(kind == "audio" for kind in media):
        raise ValueError("Provide at least one image or video reference")
    if len(refs) > 12 or any(media.count(k) > n for k, n in (("image", 9), ("video", 3), ("audio", 3))):
        raise ValueError("Reference limits are 9 images, 3 videos, 3 audios and 12 total")
    if case == "ti2v" and (not 1 <= len(refs) <= 2 or set(kinds) != {"image"}):
        raise ValueError("TI2V uses one or two ordered image references")
    if case in WHITE:
        expected = ["image", "structure"] if case == "white-with-image" else ["structure"]
        if kinds != expected:
            raise ValueError(f"{case} expects --ref entries in this order: {', '.join(expected)}")
    elif "structure" in kinds:
        raise ValueError("Use aligned-video for frame controls outside the white render modes")
    if case == "mixed" and ("image" not in media or "video" not in media):
        raise ValueError("Mixed needs at least one image and one video")
    if case in {"ref-image", "image-edit"} and set(media) != {"image"}:
        raise ValueError(f"{case} requires image references")
    if case == "ref-video" and set(media) != {"video"}:
        raise ValueError("ref-video requires video references")
    if case == "audio-ref" and "audio" not in kinds:
        raise ValueError("audio-ref requires an explicit audio reference and an image or video")
    if case in UNIFORM_CONTROL and "aligned-video" not in kinds:
        raise ValueError(f"{case} needs --ref aligned-video:PATH")

    from PIL import Image

    records = []
    for ref in refs:
        if ref.media == "image":
            with Image.open(ref.path) as image:
                image.verify()
            streams = []
        else:
            result = subprocess.check_output([
                "ffprobe", "-v", "error", "-show_entries", "stream=codec_type",
                "-of", "json", str(ref.path),
            ])
            streams = [item["codec_type"] for item in json.loads(result)["streams"]]
            if ref.media not in streams:
                raise ValueError(f"{ref.path} has no {ref.media} stream")
        records.append(dict(kind=ref.kind, path=str(ref.path),
                            video_soundtrack=ref.kind == "video" and "audio" in streams))
    return records


def aligned_pixels(ref, frames, height, width, *, lead_frames=0, content_size=None):
    """Place a control on the target 24 fps clock before reference encoding."""
    import numpy as np
    import torch
    from diffusers.modular_pipelines.minimax_h3.packing_ref2va import (
        reference_media_to_uint8,
        resample_reference_frames,
    )

    source = resample_reference_frames(reference_media_to_uint8(ref.video), float(ref.fps))
    if not len(source):
        raise ValueError("The frame control has no readable video frames")
    indices = (np.arange(frames) + lead_frames).clip(0, len(source) - 1)
    pixels = source[indices]
    content_height, content_width = content_size or (height, width)
    if not (0 < content_height <= height and 0 < content_width <= width):
        raise ValueError("Aligned content must fit inside the target canvas")
    if pixels.shape[1:3] != (content_height, content_width):
        data = torch.from_numpy(pixels.copy()).permute(0, 3, 1, 2).float()
        data = torch.nn.functional.interpolate(data, (content_height, content_width), mode="bilinear",
                                               align_corners=False, antialias=True)
        pixels = data.round().clamp_(0, 255).byte().permute(0, 2, 3, 1).numpy()
    if (content_height, content_width) != (height, width):
        padding = ((0, 0), (0, height - content_height), (0, width - content_width), (0, 0))
        pixels = np.pad(pixels, padding, mode="edge")
    return np.ascontiguousarray(pixels)


def aligned_rope_offsets(layout, prepared, shape):
    """Mirror the trainer's positive relative-clock check for full-canvas controls."""
    import torch

    target = layout.position_ids[layout.video_indices[layout.num_condition_video_rows:]]
    cursor = 0
    offsets = []
    for ref in prepared:
        end = cursor + ref.num_video_rows
        if getattr(ref, "frame_aligned_to_target", False):
            control = layout.position_ids[layout.video_indices[cursor:end]]
            if (ref.num_latent_frames, ref.latent_height, ref.latent_width) != shape:
                raise ValueError("Frame control must cover the complete target latent canvas")
            if not torch.equal(control[:, 1:], target[:, 1:]):
                raise ValueError("Frame control and target have different spatial RoPE coordinates")
            delta = target[:, 0] - control[:, 0]
            if float(delta[0]) <= 0 or not torch.allclose(delta, delta[:1], atol=1e-9, rtol=0):
                raise ValueError("Frame control needs a constant positive offset to the target")
            offsets.append(float(delta[0]))
        cursor = end
    if cursor != layout.num_condition_video_rows:
        raise ValueError("Reference blocks do not account for all packed video conditioning rows")
    return offsets


def encode_text(prepared, prompt, tdm, device, *, keyframes=False, shared=None):
    import torch
    from diffusers import ComponentsManager
    from diffusers.modular_pipelines.minimax_h3.encoders import (
        MINIMAX_H3_TEXT_ENCODER_LAYER,
        MiniMaxH3Ref2VATextEncoderStep,
        MiniMaxH3TextEncoderStep,
    )

    state = shared.get("text_pipeline") if shared is not None else None
    if state is None:
        block = MiniMaxH3TextEncoderStep() if keyframes else MiniMaxH3Ref2VATextEncoderStep()
        pipe = block.init_pipeline(str(tdm.WEIGHTS), components_manager=ComponentsManager())
        pipe.load_components(dtype=torch.bfloat16, pretrained_model_name_or_path=str(tdm.WEIGHTS),
                             local_files_only=True)
        decoder = pipe.text_encoder.model.language_model
        decoder.layers = type(decoder.layers)(list(decoder.layers[:MINIMAX_H3_TEXT_ENCODER_LAYER]))
        if shared is not None:
            shared["text_pipeline"] = block, pipe
    else:
        block, pipe = state
        # TI2V passes PIL keyframes only in its first window. Later windows
        # reuse the same Qwen weights but supply prepared Ref2VA references.
        expected = MiniMaxH3TextEncoderStep if keyframes else MiniMaxH3Ref2VATextEncoderStep
        if not isinstance(block, expected):
            block = expected()
            shared["text_pipeline"] = block, pipe
    with tdm.conditioning_device(pipe), tdm.conditioning_layer(pipe.text_encoder.model):
        embeds, tags = block.encode_prompt(pipe, prompt, prepared, device=device, dtype=torch.bfloat16)
        return embeds.cpu(), tags.reshape(-1).cpu()


def white_conditions(codecs, media, prepared, embeds, tags, shape, num_audio, rows, target_size):
    from structure_layout import make_layout
    from appearance_layout import large_reference_picture
    from diffusers.modular_pipelines.minimax_h3.encoders import MiniMaxH3KeyframeVaeEncoderStep
    from diffusers.modular_pipelines.minimax_h3.packing import prepare_keyframe_image
    import torch

    with_image = media[0].kind == "image"
    video = prepared[-1]
    structure_shape = (video.num_latent_frames, video.latent_height, video.latent_width)
    layout = make_layout(tags, shape, num_audio, structure_shape, with_image)
    if not with_image:
        return layout, rows
    width, height = target_size
    anchor = prepare_keyframe_image(media[0].image, height, width, stretch=False)
    first = MiniMaxH3KeyframeVaeEncoderStep.encode_keyframes(codecs, [anchor], codecs.device)
    picture = prepared[0]
    picture_shape = (picture.num_latent_frames, picture.latent_height, picture.latent_width)
    structure = rows[picture.num_video_rows:]
    batch = dict(layout=layout, prompt=embeds,
                 render_first=first, clean_condition=torch.cat((first, structure, first)),
                 condition_shapes=((1, *shape[1:]), structure_shape, (1, *shape[1:])))
    batch = large_reference_picture(batch, dict(clean_condition=rows, condition_shapes=(picture_shape,)))
    return batch["layout"], batch["clean_condition"]


def prepare_entry(case, refs, prompt, record, checkpoint, tdm, device, *,
                  pose_lead_frames=0, shared=None, aligned_content_size=None):
    import torch
    from diffusers.modular_pipelines.minimax_h3.before_encoder import MiniMaxH3Ref2VASetupStep
    from diffusers.modular_pipelines.minimax_h3.encoders import (
        MiniMaxH3KeyframeVaeEncoderStep, MiniMaxH3Ref2VAReferenceEncoderStep,
    )
    from diffusers.modular_pipelines.minimax_h3.packing import (
        align_num_frames, audio_latent_num_frames, build_packed_sequence,
        prepare_keyframe_image, video_latent_num_frames,
    )
    from diffusers.modular_pipelines.minimax_h3.packing_ref2va import build_ref2va_packed_sequence

    for component in ("text_encoder", "tokenizer", "processor"):
        if (tdm.WEIGHTS / component).resolve() != (checkpoint / component).resolve():
            raise ValueError(f"Shared {component} does not match the export")
    width, height = record["resolution"]
    frames = align_num_frames(record["frames"])
    shape = (video_latent_num_frames(frames), height // 16, width // 16)
    num_audio = audio_latent_num_frames(frames)
    media = [tdm.MiniMaxH3Reference(**{ref.media: str(ref.path)}) for ref in refs]
    ti2v = case == "ti2v"
    patch_size = (1, 2, 2)
    if ti2v:
        keyframes = [prepare_keyframe_image(item.image, height, width, stretch=False) for item in media]
        text_refs = keyframes
    else:
        for ref, item in zip(refs, media, strict=True):
            if ref.kind in ALIGNED:
                item.audio = None
        prepared, _ = MiniMaxH3Ref2VASetupStep.prepare_references(
            SimpleNamespace(audio_sampling_rate=32000), media, frames
        )
        for ref, item, ready in zip(refs, media, prepared, strict=True):
            if ref.kind in ALIGNED:
                ready.frames = aligned_pixels(item, frames, height, width, lead_frames=pose_lead_frames,
                                              content_size=aligned_content_size)
                ready.frame_aligned_to_target = True
        # White render training conditions on structure via the VAE only.
        text_refs = [item for item in prepared if item.kind == "image"] if case in WHITE else prepared
    with torch.inference_mode():
        text_state = shared.get("white_text") if shared is not None and case in WHITE else None
        if text_state is None:
            text_state = encode_text(text_refs, prompt, tdm, device, keyframes=ti2v, shared=shared)
            if shared is not None and case in WHITE:
                shared["white_text"] = text_state
                shared.pop("text_pipeline", None)
        prompt_embeds, tags = text_state
        tdm.release_memory()
        codecs = shared.get("codecs") if shared is not None else None
        if codecs is None:
            original_weights = tdm.WEIGHTS
            try:
                tdm.WEIGHTS = checkpoint
                codecs = tdm.Decoders(device)
            finally:
                tdm.WEIGHTS = original_weights
            if shared is not None:
                shared["codecs"] = codecs
        codecs.patch_size = patch_size
        codecs.audio_latent_channels = 32
        if ti2v:
            anchors = ("first", "last")[:len(keyframes)]
            video = MiniMaxH3KeyframeVaeEncoderStep.encode_keyframes(codecs, keyframes, device=device)
            audio = None
            layout = build_packed_sequence(tags, *shape, num_audio, patch_size, anchors)
            record["keyframe_anchors"] = anchors
        else:
            video, audio = MiniMaxH3Ref2VAReferenceEncoderStep.encode_references(codecs, prepared, device=device)
            if case in WHITE:
                layout, video = white_conditions(codecs, media, prepared, prompt_embeds, tags, shape,
                                                 num_audio, video, (width, height))
            else:
                layout = build_ref2va_packed_sequence(tags, prepared, *shape, num_audio, patch_size)
                record["frame_reference_rope_offsets"] = aligned_rope_offsets(layout, prepared, shape)
    del codecs
    tdm.release_memory()
    for data, n, channels in ((video, layout.num_condition_video_rows, 96),
                              (audio, layout.num_condition_audio_rows, 32)):
        if (data is None and n) or (data is not None and data.shape != (n, channels)):
            raise ValueError("Packed conditioning does not match the encoder rows")
    record.update(condition_video_rows=layout.num_condition_video_rows,
                  condition_audio_rows=layout.num_condition_audio_rows,
                  aligned_references=sum(ref.kind in ALIGNED for ref in refs))
    if case in {"body-pose", "hand-pose"}:
        record["pose_reference_lead_frames"] = pose_lead_frames
    entry = dict(prompt=prompt_embeds, caption=prompt, layout=layout, clean_condition=video,
                 audio_condition=audio, latent_shape=shape, num_audio=num_audio,
                 has_audio=case not in WHITE, video_shape=(frames, height, width), output_frames=record["frames"],
                 prefix_output_frames=0, audio_prefix_output_frames=0, source=None,
                 sequence_length=int(layout.sequence_length))
    if ti2v:
        rows_per_frame = (shape[1] // 2) * (shape[2] // 2)
        entry.update(first_video_latent=video[:rows_per_frame], first_video_latent_policy="pinned_i2v")
    if record.get("appearance_policy") == "source_phase_ramp" and refs and refs[0].kind == "video":
        src = prepared[0]
        entry["source_video_shape"] = (src.num_latent_frames, src.latent_height, src.latent_width)
        if src.num_latent_frames < 5:
            from PIL import Image
            entry["source_still"] = Image.fromarray(src.frames[0])
    return entry, (0, 0, height, width)
