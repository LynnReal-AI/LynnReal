"""Project a timed hand or prop guide onto a small region of the native video."""

from pathlib import Path
from types import SimpleNamespace

from .set_anchor import encode_clip, shot_file


def request_files(folder, payload, frames):
    if not isinstance(payload, dict) or payload.keys() != {"windows", "strength"}:
        raise ValueError("Action guidance needs windows and strength")
    windows, strength = payload["windows"], payload["strength"]
    if (not isinstance(windows, list) or not 1 <= len(windows) <= 8
            or type(strength) not in (int, float) or not 0 < strength <= 1):
        raise ValueError("Use up to eight action windows and a strength in (0, 1]")
    starts, files = [], []
    for window in windows:
        if not isinstance(window, dict) or window.keys() != {"frame", "guide"}:
            raise ValueError("An action window needs a starting frame and guide")
        frame = window["frame"]
        if type(frame) is not int or not 0 <= frame < frames or (starts and frame <= starts[-1]):
            raise ValueError("Action windows must increase on the output timeline")
        path = shot_file(folder, window["guide"])
        if Path(path).suffix != ".npz":
            raise ValueError("Use an RGBA guide archive for each action window")
        starts.append(frame)
        files.append(path)
    return {"windows": list(zip(starts, files, strict=True)), "strength": float(strength)}


def action_rows(video, clean, masks, start, fixed, strength, torch):
    """Map moving support to the packed latent rows, excluding pinned keyframes."""
    if clean.shape[:2] != masks.shape or clean.shape[2] != video.shape[1]:
        raise ValueError("The motion guide differs from the packed video layout")
    times, space = (masks > .008).nonzero(as_tuple=True)
    visible = times + start >= fixed
    times, space = times[visible], space[visible]
    rows = (times + start) * masks.shape[1] + space
    return SimpleNamespace(rows=rows, clean=clean[times, space].to(video),
                           alpha=masks[times, space, None].to(video) * strength, noise=video.index_select(0, rows))


def prepare_projection(item, entry, video, fixed, device, tdm, torch):
    import numpy as np
    from diffusers.modular_pipelines.minimax_h3.packing import (
        MINIMAX_H3_FRAMES_PER_CHUNK as frames_per_chunk, MINIMAX_H3_LATENTS_PER_CHUNK as latents_per_chunk,
    )

    spec = item["action_anchor"]
    if entry.get("prefix_output_frames", 0):
        raise ValueError("Action guidance requires a self-contained take")
    width, height = item["native_resolution"]
    left, top, right, bottom = item["crop"]
    count, latent_height, latent_width = entry["latent_shape"]
    codec = tdm.Decoders(device, audio=False)
    parts, frames = [], []
    for start_frame, path in spec["windows"]:
        chunk, offset = divmod(start_frame, frames_per_chunk)
        if offset or start_frame + frames_per_chunk > item["frames"]:
            raise ValueError("Use complete native VAE chunks for action guidance")
        with np.load(path, allow_pickle=False) as archive:
            guide = archive["rgba"]
        if guide.dtype != np.uint8 or guide.shape != (frames_per_chunk, bottom - top, right - left, 4):
            raise ValueError("Provide one native clip with RGB and a per-frame support mask on the output canvas")
        rgb = np.pad(guide[..., :3], ((0, 0), (top, height - bottom), (left, width - right), (0, 0)), mode="edge")
        mask = np.pad(guide[..., 3], ((0, 0), (top, height - bottom), (left, width - right)))
        if (mask != 0).mean(axis=(1, 2)).max() > .22:
            raise ValueError("Restrict the guide to the visible hand or object")
        pixels = torch.from_numpy(rgb).to(device=device, dtype=torch.float32).permute(3, 0, 1, 2)[None]
        clean = encode_clip(codec.vae, pixels, device, torch)
        weights = torch.from_numpy(mask).to(device=device, dtype=torch.float32)[:, None].div_(255)
        weights = torch.nn.functional.adaptive_avg_pool2d(weights, (latent_height // 2, latent_width // 2)).flatten(1)
        stride = (frames_per_chunk - 1) // (latents_per_chunk - 1)
        common_support = weights[1:].reshape(latents_per_chunk - 1, stride, -1).amin(dim=1)
        weights = torch.cat((weights[:1], common_support)).square()
        start = chunk * latents_per_chunk
        if start + latents_per_chunk > count:
            raise ValueError("An action guide extends past the latent grid")
        part = action_rows(video, clean, weights, start, fixed, spec["strength"], torch)
        if part.rows.numel():
            parts.append(part)
            frames.append(start_frame)
    del codec
    tdm.release_memory()
    if not parts:
        raise ValueError("The moving guide has no supported latent patches")
    return SimpleNamespace(**{key: torch.cat([getattr(part, key) for part in parts])
                              for key in ("rows", "clean", "alpha", "noise")}, frames=frames)
