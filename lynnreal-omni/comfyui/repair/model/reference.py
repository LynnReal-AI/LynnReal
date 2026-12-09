"""Archived H3 fixtures, Euler inference and verified MP4 output."""
from fractions import Fraction
import json
import os
from pathlib import Path
import subprocess
import tempfile
import wave

ARCHIVED_TASKS = ("t2v", "mixed", "white-with-image", "white-without-image")


def read_json(path):
    return json.loads(path.read_bytes())


def text_entry(record, caption, cache_dir, checkpoint, tdm, torch):
    from diffusers.modular_pipelines.minimax_h3.packing import (
        align_num_frames, audio_latent_num_frames, build_packed_sequence, video_latent_num_frames,
    )

    prompt = (caption.read_text() if isinstance(caption, Path) else caption).strip()
    if not prompt:
        raise ValueError("Empty T2V prompt")
    frames = record["frames"]
    width, height = record["resolution"]
    aligned = align_num_frames(frames)
    shape = (video_latent_num_frames(aligned), height // 16, width // 16)
    audio_frames = audio_latent_num_frames(aligned)
    for component in ("text_encoder", "processor"):
        if (tdm.WEIGHTS / component).resolve() != (checkpoint / component).resolve():
            raise ValueError(f"Shared {component} does not match the export")
    cache_dir.mkdir(parents=True, exist_ok=True)
    with torch.inference_mode():
        tensors, info = tdm.encode_conditioning(
            tdm.WEIGHTS, prompt, (), height, width, aligned, cache_dir,
            text_only=True, native_keyframes=False,
        )
    cache = cache_dir / f"{info['key']}.pt"
    tags = tensors["text_token_tags"]
    if not tags.numel() or not bool((tags == tdm.MINIMAX_H3_TEXT_TAG).all()):
        raise ValueError("Pure T2V requires text-only conditioning tokens")
    layout = build_packed_sequence(tags, *shape, audio_frames, (1, 2, 2), ())
    return dict(prompt=tensors["prompt_embeds"], caption=prompt, layout=layout,
                clean_condition=None, audio_condition=None, latent_shape=shape, num_audio=audio_frames,
                has_audio=True, video_shape=(aligned, height, width), output_frames=frames,
                prefix_output_frames=0, audio_prefix_output_frames=0, source=str(cache),
                sequence_length=int(layout.sequence_length), lane="t2v"), (0, 0, height, width)


def load_adapter(role, path, torch):
    from safetensors import safe_open

    with safe_open(str(path), framework="pt", device="cpu") as weights, torch.no_grad():
        if set(weights.keys()) != set(role["params"]):
            raise ValueError("Inference adapter targets differ from the loaded DiT")
        for name, parameter in role["params"].items():
            value = weights.get_tensor(name)
            if value.dtype != parameter.dtype or value.shape != parameter.shape:
                raise ValueError(f"Invalid Inference adapter tensor {name}")
            parameter.copy_(value)


def first_latent_schedule(trajectory, first_latent, video, clocks, torch):
    """Keep the first generated frame on the clean keyframe clock."""
    from diffusers.modular_pipelines.minimax_h3.packing import MINIMAX_H3_KEYFRAME_NOISE_AUG

    layout = trajectory.layout
    frames, height, width = trajectory.entry["latent_shape"]
    rows_per_frame = (height // 2) * (width // 2)
    anchors = layout.num_condition_video_rows
    if (anchors not in (rows_per_frame, 2 * rows_per_frame)
            or first_latent.shape != (rows_per_frame, video.shape[1])
            or video.shape[0] != frames * rows_per_frame):
        raise ValueError("The first image must match the first generated latent")
    condition_rows = layout.video_indices[:rows_per_frame]
    first_rows = layout.video_indices[anchors:anchors + rows_per_frame]
    if not torch.equal(layout.position_ids[condition_rows], layout.position_ids[first_rows]):
        raise ValueError("The first image and first generated latent have different positions")

    first_rows = first_rows.to(video.device)
    forward = []
    for tv, ta in clocks:
        kwargs = trajectory.forward_kwargs(tv, ta)
        row_times = kwargs["timestep"][kwargs["timestep_indices"]]
        row_times[first_rows] = MINIMAX_H3_KEYFRAME_NOISE_AUG
        kwargs["timestep"], kwargs["timestep_indices"] = torch.unique(
            row_times, sorted=True, return_inverse=True
        )
        forward.append(kwargs)
    return first_latent.to(video), forward, MINIMAX_H3_KEYFRAME_NOISE_AUG


def run_euler(task, model, entry, record, device, tdm, torch):
    steps = record["forwards"]
    tdm.set_padless(model, entry["layout"].token_tags)
    request = tdm.NativeRequest(entry, device, record["seed"])
    video, audio = request.noise
    _, video_time, audio_time = tdm.tdm_schedule(device, steps)
    clocks = tuple(zip(video_time[:-1].tolist(), audio_time[:-1].tolist()))
    trajectory = request.trajectory
    first_latent = entry.get("first_video_latent")
    pose_prefix = entry.get("pose_prefix")
    pose_prefix_states = entry.get("pose_prefix_states")
    pose_history = entry.get("pose_history")
    audio_noise = entry.get("stream_audio_noise")
    audio_prefix = entry.get("stream_audio_prefix")
    audio_states = entry.get("stream_audio_states")
    audio_history = entry.get("stream_audio_history")
    if audio_noise is not None:
        audio = audio_noise.reshape_as(audio).to(audio)
    if audio_prefix is not None:
        audio_prefix = audio_prefix.to(audio)
        if audio_states is None or len(audio_states) != steps or any(
            state.shape != audio_prefix.shape for state in audio_states
        ):
            raise ValueError("Expected one stereo audio prefix for each denoising step")
    background_anchor = entry.get("pose_background_anchor")
    background_mask = entry.get("pose_background_mask") if background_anchor is not None else None
    background_start = 0 if entry.get("pose_background_early") else steps//2
    if pose_prefix is not None:
        pose_prefix = pose_prefix.to(video)
        if first_latent is not None or not 0 < len(pose_prefix) < len(video) or pose_prefix.shape[1:] != video.shape[1:]:
            raise ValueError("A continuing pose window needs a separate, compatible latent prefix")
        if (pose_prefix_states is None or len(pose_prefix_states) != steps
                or any(state.shape != pose_prefix.shape for state in pose_prefix_states)):
            raise ValueError("Expected one previous pose prefix for each denoising step")
    if background_anchor is not None:
        strength = entry["pose_background_strength"]
        first_free = len(pose_prefix)
        if background_mask is None:
            control = entry["clean_condition"][-len(video):].to(video)
        else:
            spatial = background_anchor.height * background_anchor.width
            if first_free % (spatial * background_anchor.period):
                raise ValueError("Static background guidance needs an aligned codec block")
            background_mask = background_mask[first_free//spatial:].to(video)
            background_noise = video[first_free:].clone()
    if first_latent is not None:
        first_latent, forward, clean_clock = first_latent_schedule(trajectory, first_latent, video, clocks, torch)
        video[:len(first_latent)].copy_(first_latent)
        predicted_rows = trajectory.indices["video_indices"][trajectory.num_condition_video_rows + len(first_latent):]
    else:
        for tv, ta in clocks:
            trajectory.forward_kwargs(tv, ta)
    with torch.no_grad():
        for i, (tv, ta) in enumerate(clocks):
            if pose_prefix is not None:
                video[:len(pose_prefix)].copy_(pose_prefix_states[i])
            if pose_history is not None:
                pose_history.append(video[entry["pose_history_slice"]].to(device="cpu", copy=True))
            if audio_prefix is not None:
                audio.view_as(audio_noise)[:, :audio_prefix.shape[1]].copy_(audio_states[i])
            if audio_history is not None:
                audio_history.append(audio.view_as(audio_noise)[:, entry["stream_audio_slice"]]
                                     .to(device="cpu", copy=True))
            if first_latent is None:
                dv, da = request.predict(model, video, audio, tv, ta)
            else:
                packed_video, packed_audio = trajectory.with_generated(video, audio)
                v, a = tdm.predict_curriculum(
                    model, packed_video[None], packed_audio[None], forward[i], predicted_rows
                )
                dv, da = trajectory.generated(v[0].float(), a[0].float())
            if background_anchor is not None and background_mask is None and i >= steps//2:
                dv[first_free:].add_(background_anchor.guide(video,dv,control,first_free,tv,strength))
            video = request.clamp(video + (video_time[i+1] - video_time[i]) * dv)
            if background_mask is not None and i >= background_start:
                next_time = clocks[i+1][0] if i+1 < steps else float(video_time[-1])
                background_anchor.lock(video[first_free:],background_noise,background_mask,next_time,strength)
            if first_latent is not None:
                video[:len(first_latent)].copy_(first_latent)
            audio = audio + (audio_time[i+1] - audio_time[i]) * da
            tdm.emit("denoise", case=task, completed_forwards=i+1, total_forwards=steps)
        if not bool(video.isfinite().all() and audio.isfinite().all()):
            raise FloatingPointError("Nonfinite video/audio latents")
        if first_latent is not None:
            if not torch.equal(video[:len(first_latent)], first_latent):
                raise RuntimeError("I2V first generated latent changed before decoding")
            policy = entry.get("first_video_latent_policy", "pinned_i2v")
            record["first_video_latent"] = dict(policy=policy, rows=len(first_latent), clock=clean_clock)
        if pose_prefix is not None:
            video[:len(pose_prefix)].copy_(pose_prefix)
        if audio_prefix is not None:
            audio.view_as(audio_noise)[:, :audio_prefix.shape[1]].copy_(audio_prefix)
    return video, audio


def encode_video(path, frames, audio, record):
    import numpy as np

    width, height = record["resolution"]
    if frames.dtype != np.uint8 or frames.shape != (record["frames"], height, width, 3):
        raise ValueError("Decoded frame geometry differs from the sampling receipt")
    if audio is not None and (audio.ndim != 2 or audio.shape[0] != 2 or not np.isfinite(audio).all()):
        raise ValueError("Decoded audio must be finite two-channel audio")
    with tempfile.TemporaryDirectory(dir=path.parent, prefix=".encode-") as name:
        folder = Path(name)
        pending = folder / "video.mp4"
        command = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-f", "rawvideo",
                   "-pixel_format", "rgb24", "-video_size", f"{width}x{height}", "-framerate",
                   record["fps"], "-i", "pipe:0"]
        if audio is not None:
            wav = folder / "audio.wav"
            with wave.open(str(wav), "wb") as stream:
                stream.setparams((2, 2, 32000, 0, "NONE", "not compressed"))
                stream.writeframes((np.clip(audio.T, -1, 1) * 32767).astype("<i2").tobytes())
            command += ["-i", str(wav), "-c:a", "aac"]
        if record.get("lossless_rgb"):
            command += ["-c:v", "libx264rgb", "-pix_fmt", "rgb24", "-crf", "0"]
        else:
            command += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18"]
        command += ["-preset", "fast", "-threads", "4", "-movflags", "+faststart", str(pending)]
        with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
            with encoder.stdin as stream:
                for frame in frames:
                    stream.write(memoryview(frame).cast("B"))
            if encoder.wait() != 0:
                raise RuntimeError("FFmpeg encoding failed")
        streams = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_streams", "-of", "json", pending
        ]))["streams"]
        picture = streams[0]
        if (picture["width"], picture["height"], int(picture["nb_frames"]), Fraction(picture["avg_frame_rate"])) != (
            width, height, record["frames"], Fraction(record["fps"])
        ):
            raise ValueError("Encoded output geometry differs from the sampling receipt")
        audio_streams = streams[1:]
        if len(audio_streams) != int(audio is not None) or (audio_streams and (
            audio_streams[0]["channels"], audio_streams[0]["sample_rate"]
        ) != (2, "32000")):
            raise ValueError("Encoded audio stream differs from the sampling receipt")
        pending.replace(path)


def relative_record(record, directory):
    relative = dict(record)
    for key in ("package", "base", "adapter", "input_cache"):
        if relative.get(key):
            relative[key] = os.path.relpath(relative[key], directory)
    for key in ("references", "draft_references"):
        if key in relative:
            relative[key] = [
                dict(reference, path=os.path.relpath(reference["path"], directory))
                for reference in relative[key]
            ]
    relative["path_base"] = "receipt"
    return relative


def write_sampling_receipt(output, record):
    receipt = output.with_suffix(".sampling.json")
    relative = relative_record(record, receipt.parent)
    relative.update(output=output.name, bytes=output.stat().st_size)
    with tempfile.NamedTemporaryFile(mode="w", dir=receipt.parent, delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(relative, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    temporary.replace(receipt)
