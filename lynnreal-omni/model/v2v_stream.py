"""Causal five-second continuation with FramePack, fixed tail and audio replay."""

from contextlib import nullcontext
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image
import torch
from diffusers.models.autoencoders.vae import DiagonalGaussianDistribution
from diffusers.modular_pipelines.minimax_h3.encoders import MiniMaxH3KeyframeVaeEncoderStep
from diffusers.modular_pipelines.minimax_h3.packing import (
    MINIMAX_H3_KEYFRAME_ENCODE_SEED,
    MINIMAX_H3_KEYFRAME_NOISE_AUG,
    MINIMAX_H3_PIXEL_MEAN,
    MINIMAX_H3_PIXEL_STD,
    MINIMAX_H3_TEXT_TAG,
    align_num_frames,
    audio_latent_num_frames,
    build_packed_sequence,
    video_latent_num_frames,
)

import runtime
from conditioning import ALIGNED, Reference, encode_text, prepare_entry, request_references, validate_media
from continuous_pose import AlignedControl, Window
from reference import encode_video, relative_record, text_entry, write_sampling_receipt
from v2v_layout import add_pose_reference, consecutive_video_layout, framepack, prepend_audio_overlap


V2V_TASKS = ("t2v", "body-pose", "hand-pose")
CHUNK_FRAMES = 120
AUDIO_LATENTS = audio_latent_num_frames(CHUNK_FRAMES)
PATCH = (1, 2, 2)


@dataclass
class AudioOverlap:
    """Previous tail at each denoising step, with the committed stereo tail last."""
    latents: int
    states: list = field(default_factory=list)


def sample_block(model, entry, head, device, steps, seed, offset, history_noise=0.0,
                 audio_context=None):
    layout = entry["layout"]
    condition_count = layout.num_condition_video_rows
    history_count = entry.get("joint_history_rows",condition_count) if history_noise else 0
    history_rows = slice(condition_count-history_count,condition_count)
    if history_count:
        layout = consecutive_video_layout(layout)
        entry = dict(entry, layout=layout)
    runtime.set_padless(model, layout.token_tags)
    request = runtime.NativeRequest(entry, device, seed)
    video, audio = request.noise
    trajectory = request.trajectory
    # Draw the original new audio noise before enlarging its layout. This keeps
    # both channels' future noise identical to the no-overlap experiment.
    previous_audio = audio_context.states if audio_context is not None else []
    next_audio = []
    overlap = audio_context.latents if previous_audio else 0
    stereo = audio.view(2,entry["num_audio"],-1)
    if overlap:
        if len(previous_audio)!=steps+1:
            raise RuntimeError("Missing denoising states for the audio overlap")
        layout, shift = prepend_audio_overlap(layout,overlap)
        runtime.emit("audio_overlap", start=offset, latents_per_channel=overlap, rotary_shift=shift)
        trajectory.layout = layout
        trajectory.indices.update(
            (name,getattr(layout,name).to(device)) for name in
            ("token_tags","position_ids","video_indices","audio_indices")
        )
        stereo = torch.cat((previous_audio[0].to(stereo),stereo),dim=1)
        audio = stereo.flatten(0,1)
    historical = trajectory.indices["video_indices"][history_rows]
    target = trajectory.indices["video_indices"][condition_count:]
    size = 0 if head is None else len(head)
    predicted = torch.cat((historical, target[size:]))
    fixed = None if head is None else (
        MINIMAX_H3_KEYFRAME_NOISE_AUG * head + (1-MINIMAX_H3_KEYFRAME_NOISE_AUG) * video[:size]
    )
    if history_count:
        history = trajectory.video[history_rows]
        clean = entry["clean_condition"][history_rows].to(history)
        # Replay only the original first draw. NativeRequest already initialized
        # future and audio with their previous RNG positions.
        noise = torch.randn(entry["clean_condition"].shape,generator=torch.Generator().manual_seed(seed),
                            device="cpu",dtype=torch.float32)[history_rows].to(history)
        history.copy_(clean.lerp(noise, history_noise))
        initial_history = history.clone()
    _, video_time, audio_time = runtime.tdm_schedule(device, steps)
    for i,(tv,ta) in enumerate(zip(video_time[:-1].tolist(),audio_time[:-1].tolist(),strict=True)):
        if overlap:
            stereo[:,:overlap].copy_(previous_audio[i])
        if audio_context is not None:
            next_audio.append(stereo[:,-audio_context.latents:].to(device="cpu",copy=True))
        kwargs = trajectory.forward_kwargs(tv,ta)
        if fixed is not None:
            video[:size].copy_(fixed)
        if fixed is not None or history_count:
            times = kwargs["timestep"][kwargs["timestep_indices"]]
            if fixed is not None:
                times[target[:size]] = max(tv, MINIMAX_H3_KEYFRAME_NOISE_AUG)
            if history_count:
                times[historical] = 1.0 - history_noise * (1.0-tv)
            kwargs["timestep"], kwargs["timestep_indices"] = torch.unique(
                times, sorted=True, return_inverse=True,
            )
        pv, pa = trajectory.with_generated(video, audio)
        v,a = runtime.predict_curriculum(model,pv[None],pa[None],kwargs,predicted)
        dv,da = trajectory.generated(v[0].float(),a[0].float())
        delta = video_time[i+1] - video_time[i]
        if history_count:
            history.add_(v[0,history_rows].float() * (history_noise * delta))
        video[size:].add_(dv[size:] * delta)
        stereo[:,overlap:].add_(da.view_as(stereo)[:,overlap:] * (audio_time[i+1]-audio_time[i]))
        runtime.emit("denoise", start=offset, completed_forwards=i+1, total_forwards=steps)
    if head is not None:
        video[:size].copy_(head)
        assert torch.equal(video[:size],head)
    if overlap:
        stereo[:,:overlap].copy_(previous_audio[-1])
        audio = stereo[:,overlap:].flatten(0,1)
    if audio_context is not None:
        next_audio.append(stereo[:,-audio_context.latents:].to(device="cpu",copy=True))
        audio_context.states = next_audio
    if not (video.isfinite().all() and audio.isfinite().all()):
        raise FloatingPointError("Non-finite denoising result")
    if history_count:
        if not history.isfinite().all():
            raise FloatingPointError("Non-finite historical denoising result")
        runtime.emit("joint_history_denoised", start=offset, rows=history_count,
                     update_rms=float((history-initial_history).square().mean().sqrt()))
    return video, audio


class HistoryEncoder:
    """Cache native encoder moments for completed temporal clips."""

    def __init__(self, decoder, device):
        self.vae, self.device = decoder.vae, device
        self.clip_length = self.vae.config.clip_length
        self.completed = []
        self.pixel_mean = torch.tensor(MINIMAX_H3_PIXEL_MEAN, device=device).view(1, 3, 1, 1, 1)
        self.pixel_std = torch.tensor(MINIMAX_H3_PIXEL_STD, device=device).view(1, 3, 1, 1, 1)
        self.latent_mean = torch.tensor(self.vae.config.latents_mean).view(1, 24, 1, 1, 1)
        self.latent_std = torch.tensor(self.vae.config.latents_std).view(1, 24, 1, 1, 1)

    def encode_clip(self, frames):
        pixels = frames.permute(3, 0, 1, 2)[None].to(self.device, dtype=torch.float32).div_(255)
        padding = self.clip_length - len(frames)
        if padding:
            pixels = torch.cat((pixels, pixels[:, :, -1:].expand(-1, -1, padding, -1, -1)), dim=2)
        with torch.autocast("cuda", dtype=torch.float16):
            return self.vae._encode_clip((pixels - self.pixel_mean) / self.pixel_std).cpu()

    def encode(self, frames):
        complete, tail = divmod(len(frames), self.clip_length)
        for i in range(len(self.completed), complete):
            start = i * self.clip_length
            self.completed.append(self.encode_clip(frames[start:start + self.clip_length]))
        clips = self.completed
        if tail:
            clips = [*clips, self.encode_clip(frames[-tail:])]
        moments = torch.cat(clips, dim=2)
        drop = self.vae.config.token_drop
        if drop:
            moments = moments[:, :, :-drop]
        posterior = DiagonalGaussianDistribution(moments.to(self.device))
        latent = posterior.sample(generator=torch.Generator().manual_seed(MINIMAX_H3_KEYFRAME_ENCODE_SEED))
        return (latent.half().float().cpu() - self.latent_mean) / self.latent_std


def prepare_pose(args, refs, reader, folder, start, caption, record, base, device, shared):
    # The continuation's first target slot represents frame start-1. Its pose
    # control must cover that frame and the native decoder's lookahead.
    first = start - int(start > 0)
    aligned_frames = align_num_frames(CHUNK_FRAMES + int(start > 0))
    drive = folder / "pose.mp4"
    job = Window(first, first + aligned_frames, 0, 0)
    reader.write(drive, job, lambda frame: max(0, frame + args.pose_lead_frames))
    local = dict(record, frames=CHUNK_FRAMES)
    local_refs = [Reference(ref.kind, drive) if ref.kind in ALIGNED else ref for ref in refs]
    pose, _ = prepare_entry(args.case, local_refs, caption, local, base, runtime, device, shared=shared)
    return pose


def condition_text(pose, first, last, caption, device, shared):
    if pose is not None:
        layout = pose["layout"]
        return pose["prompt"], layout.token_tags[layout.text_indices]
    embeds, tags = encode_text([first, last], caption, runtime, device, keyframes=True, shared=shared)
    keep = tags == MINIMAX_H3_TEXT_TAG
    return embeds[:, keep], tags[keep]


@torch.no_grad()
def sample_v2v(args, base, device, record, load_model):
    frames = args.frames
    width, height = args.width or 1344, args.height or 768
    if width < 32 or height < 32 or width % 32 or height % 32:
        raise ValueError("Use a canvas in multiples of 32 pixels")
    refs = request_references(args)
    sources = validate_media(args.case, refs)
    controls = [ref for ref in refs if ref.kind in ALIGNED]
    if args.case != "t2v" and (len(controls) != 1 or any(ref.kind not in {"image", "aligned-video"} for ref in refs)):
        raise ValueError("V2V Pose needs one aligned pose video and optional appearance images")
    caption = args.prompt_text
    sections = [
        dict(start=start, stop=start + CHUNK_FRAMES, seed=(record["seed"] + i) % (2**63),
             audio_overlap_replayed=args.stream_audio_overlap if start else 0,
             new_audio_latents_per_channel=AUDIO_LATENTS)
        for i, start in enumerate(range(0, frames, CHUNK_FRAMES))
    ]
    record.update(stream_mode="v2v", frames=frames, resolution=[width, height], fps="24",
                  window_frames=CHUNK_FRAMES, with_audio=True, references=sources, windows=sections,
                  joint_history_noise=args.stream_history_noise,
                  audio_overlap_latents_per_channel=args.stream_audio_overlap,
                  prompt_sha256=hashlib.sha256(caption.encode()).hexdigest())
    print(json.dumps(relative_record(record, args.output.parent), ensure_ascii=False), flush=True)
    if args.dry_run:
        return

    args.output.parent.mkdir(parents=True, exist_ok=True)
    decoder = runtime.Decoders(device, audio=True)
    decoder.patch_size, decoder.audio_latent_channels = PATCH, runtime.AUDIO_CHANNELS
    history = HistoryEncoder(decoder, device)
    pixels = torch.empty(frames, height, width, 3, dtype=torch.uint8)
    audio_context = AudioOverlap(args.stream_audio_overlap) if args.stream_audio_overlap else None
    soundtrack = []
    shared = {"codecs": decoder}
    runtime.emit("v2v_loading", frames=frames)
    with torch.enable_grad():
        model = load_model().eval()
    reader = AlignedControl(controls[0].path, width, height) if controls else nullcontext()
    with (reader as control, TemporaryDirectory(dir=args.output.parent, prefix=".v2v-control-") as folder):
        for section in sections:
            start, stop = section["start"], section["stop"]
            runtime.emit("v2v_conditioning", start=start)
            pose = None
            if control is not None:
                pose = prepare_pose(args, refs, control, Path(folder), start, caption, record, base, device, shared)
            head = None
            if start:
                first_image, last_image = (Image.fromarray(pixels[i].numpy()) for i in (0, start - 1))
                text, tags = condition_text(pose, first_image, last_image, caption, device, shared)
                head = MiniMaxH3KeyframeVaeEncoderStep.encode_keyframes(decoder, [last_image], device)
            elif pose is not None:
                text, tags = condition_text(pose, None, None, caption, device, shared)
            else:
                base_entry, _ = text_entry(dict(record, frames=CHUNK_FRAMES), caption,
                                           args.output.parent / "text_cache", base, runtime, torch)
                text, layout = base_entry["prompt"], base_entry["layout"]
                tags = layout.token_tags[layout.text_indices]
            if "text_pipeline" in shared:
                shared["text_pipeline"][1].to("cpu")
                torch.cuda.empty_cache()
            latent_frames = video_latent_num_frames(align_num_frames(CHUNK_FRAMES + int(start > 0)))
            shape = (latent_frames, height // 16, width // 16)
            layout = build_packed_sequence(tags, *shape, AUDIO_LATENTS, PATCH, ())
            conditioning = None
            if start:
                layout, conditioning = framepack(layout, history.encode(pixels[:start]), PATCH)
            entry = dict(layout=layout, clean_condition=conditioning, audio_condition=None, prompt=text,
                         latent_shape=shape, has_audio=True, output_frames=CHUNK_FRAMES, num_audio=AUDIO_LATENTS)
            history_rows = layout.num_condition_video_rows
            if pose is not None:
                entry = add_pose_reference(entry, pose)
            runtime.emit("v2v_window", start=start, history_rows=history_rows,
                         pose_rows=entry.get("pose_condition_rows", 0))
            video, audio = sample_block(model, entry, None if head is None else head.to(device), device,
                                        record["forwards"], section["seed"], start,
                                        history_noise=args.stream_history_noise, audio_context=audio_context)
            raw = decoder.video(video, dict(entry, prefix_output_frames=int(head is not None)))
            rgb = (raw.mul(255).round().to(torch.uint8))[0].permute(1, 2, 3, 0)
            if rgb.shape != pixels[start:stop].shape:
                raise RuntimeError("V2V produced the wrong number of decoded frames")
            pixels[start:stop].copy_(rgb.cpu())
            soundtrack.append(audio.reshape(2, AUDIO_LATENTS, runtime.AUDIO_CHANNELS).cpu())
            section.update(history_rows=history_rows, pose_condition_rows=entry.get("pose_condition_rows", 0),
                           pinned_video_latents=int(head is not None), target_video_latents=latent_frames,
                           sampling_passes=1)
            runtime.emit("v2v_window_done", start=start, stop=stop)
            del video, audio, raw, rgb
    del model
    shared.clear()
    runtime.release_memory()
    n_audio = AUDIO_LATENTS * len(sections)
    audio = torch.cat(soundtrack, dim=1).flatten(0, 1).to(device)
    sound = decoder.audio(audio, dict(num_audio=n_audio, audio_prefix_output_frames=0,
                                      output_frames=frames)).cpu().numpy()
    if sound.shape != (2, frames * 32000 // 24):
        raise RuntimeError("Decoded audio did not match the output video clock")
    encode_video(args.output, pixels.numpy(), sound, record)
    write_sampling_receipt(args.output, record)
    print(args.output, flush=True)
