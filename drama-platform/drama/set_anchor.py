"""Hold approved set surfaces in the native video denoising trajectory."""

from pathlib import Path
from types import SimpleNamespace


def shot_file(folder, filename):
    if not isinstance(filename, str) or Path(filename).name != filename or not filename:
        raise ValueError("Use a filename in the current shot folder")
    path = (folder / filename).resolve(strict=True)
    if path.parent != folder.resolve() or not path.is_file():
        raise ValueError("Anchor files must belong to the current shot")
    return str(path)


def plate_files(folder, payload):
    return {name: shot_file(folder, payload[name]) for name in ("plate", "mask")}


def request_files(folder, payload, frames=None):
    if not isinstance(payload, dict) or payload.keys() not in (
        {"plate", "mask", "strength"}, {"shots", "strength"}, {"shots", "strength", "edge_chunks"},
    ):
        raise ValueError("A set anchor requires a plate and mask or a schedule of camera plates")
    strength = payload["strength"]
    if type(strength) not in (int, float) or not 0 < strength <= 1:
        raise ValueError("Set anchor strength must be in (0, 1]")
    if "shots" not in payload:
        return {**plate_files(folder, payload), "strength": float(strength)}
    schedule = payload["shots"]
    if not isinstance(schedule, list) or not 2 <= len(schedule) <= 3:
        raise ValueError("A camera plate schedule needs two or three shots")
    shots = []
    last = -1
    for shot in schedule:
        if not isinstance(shot, dict) or shot.keys() not in ({"frame"}, {"frame", "plate", "mask"}):
            raise ValueError("Give each camera plate an opening frame, image and mask")
        frame = shot["frame"]
        if type(frame) is not int or frames is None or not last < frame < frames:
            raise ValueError("Camera plate frames must increase on the output timeline")
        shots.append({"frame": frame, **(plate_files(folder, shot) if "plate" in shot else {})})
        last = frame
    if shots[0]["frame"] != 0:
        raise ValueError("The first camera plate must begin at frame zero")
    if not any("plate" in shot for shot in shots):
        raise ValueError("The camera schedule needs at least one visible set plate")
    edge_chunks = payload.get("edge_chunks", 0)
    if type(edge_chunks) is not int or not 0 <= edge_chunks <= 2:
        raise ValueError("Leave zero to two native clips free on either side of a cut")
    return {"shots": shots, "strength": float(strength), **({"edge_chunks": edge_chunks} if edge_chunks else {})}


def encode_clip(vae, pixels, device, torch):
    from diffusers.models.autoencoders.vae import DiagonalGaussianDistribution
    from diffusers.modular_pipelines.minimax_h3.packing import (
        MINIMAX_H3_PIXEL_MEAN, MINIMAX_H3_PIXEL_STD, patchify_video_latents,
    )

    def channels(values):
        return torch.tensor(values, device=device).view(1, -1, 1, 1, 1)

    pixels = (pixels / 255 - channels(MINIMAX_H3_PIXEL_MEAN)) / channels(MINIMAX_H3_PIXEL_STD)
    with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
        moments = vae._encode_clip(pixels)
        latent = DiagonalGaussianDistribution(moments).mode().float()
        latent = (latent - channels(vae.config.latents_mean)) / channels(vae.config.latents_std)
        return patchify_video_latents(latent, (1, 2, 2)).reshape(latent.size(2), -1, latent.size(1) * 4)


def encode_plate(item, entry, device, vae, torch, spec):
    import numpy as np
    from PIL import Image, ImageOps

    width, height = item["native_resolution"]
    left, top, right, bottom = item["crop"]
    with Image.open(spec["plate"]) as image, Image.open(spec["mask"]) as matte:
        plate = np.array(ImageOps.exif_transpose(image).convert("RGB"))
        mask = np.array(ImageOps.exif_transpose(matte).convert("L"))
    if mask.shape != plate.shape[:2]:
        raise ValueError("The set plate and mask must register on the same canvas")
    if mask.shape == (bottom - top, right - left):
        borders = ((top, height - bottom), (left, width - right))
        plate = np.pad(plate, (*borders, (0, 0)), mode="edge")
        mask = np.pad(mask, borders)
    if mask.shape != (height, width):
        raise ValueError("The set plate must match the shot canvas")
    if entry.get("prefix_output_frames", 0):
        raise ValueError("A set anchor needs a self-contained take")
    _, latent_height, latent_width = entry["latent_shape"]
    weights = torch.from_numpy(mask.copy()).to(device=device, dtype=torch.float32)[None, None].div_(255)
    weights = torch.nn.functional.adaptive_avg_pool2d(weights, (latent_height // 2, latent_width // 2))
    weights = weights.flatten().square()
    if not weights.any() or (weights >= .95).all():
        raise ValueError("Mark static surfaces and leave room for the performance")
    pixels = torch.from_numpy(plate.copy()).to(device=device, dtype=torch.float32).permute(2, 0, 1)[None, :, None]
    # Native 17-frame clips are encoded independently. A static plate repeats its encoded clip.
    cycle = encode_clip(vae, pixels.expand(-1, -1, vae.config.clip_length, -1, -1), device, torch)
    return cycle, weights


def prepare_projection(video, encoded, weights, latent_frames, fixed_frames, strength, torch, *, start=0, stop=None):
    rows_per_frame = weights.numel()
    if (encoded.ndim != 3 or encoded.shape[1:] != (rows_per_frame, video.shape[1])
            or video.shape[0] != latent_frames * rows_per_frame):
        raise ValueError("The set plate does not match the video patch layout")
    space = (weights > 0).nonzero(as_tuple=True)[0]
    times = torch.arange(max(start, fixed_frames), latent_frames if stop is None else stop, device=video.device)
    rows = (times[:, None] * rows_per_frame + space).flatten()
    clean = encoded[times % encoded.shape[0]][:, space].reshape(-1, video.shape[1])
    alpha = weights[space].repeat(len(times))[:, None] * strength
    return SimpleNamespace(rows=rows, clean=clean.to(video), alpha=alpha.to(video),
                           noise=video.index_select(0, rows), fraction=float(weights.mean()))


def camera_boundaries(shots, output_frames, latent_frames, frames_per_chunk, latents_per_chunk):
    # End each plate at a VAE chunk boundary so adjacent cameras do not share reconstruction context.
    cuts = [(shot["frame"] + frames_per_chunk // 2) // frames_per_chunk for shot in shots]
    if len(set(cuts)) != len(cuts) or cuts[-1] * frames_per_chunk >= output_frames:
        raise ValueError("Camera plate boundaries must occupy distinct visible VAE chunks")
    starts = [index * latents_per_chunk for index in cuts]
    if starts[-1] >= latent_frames:
        raise ValueError("A camera plate is outside the generated latent timeline")
    return starts + [latent_frames], [index * frames_per_chunk for index in cuts[1:]]


def prepare_set_projection(item, entry, video, fixed_frames, device, tdm, torch):
    from diffusers.modular_pipelines.minimax_h3.packing import (
        MINIMAX_H3_FRAMES_PER_CHUNK, MINIMAX_H3_LATENTS_PER_CHUNK,
    )

    spec = item["set_anchor"]
    count = entry["latent_shape"][0]
    shots = spec.get("shots")
    if shots:
        limits, cuts = camera_boundaries(shots, item["frames"], count, MINIMAX_H3_FRAMES_PER_CHUNK,
                                         MINIMAX_H3_LATENTS_PER_CHUNK)
    else:
        shots, limits, cuts = [spec], [0, count], []
    codec = tdm.Decoders(device, audio=False)
    parts, encoded, weighted_fraction = [], {}, 0.
    for shot, start, stop in zip(shots, limits[:-1], limits[1:], strict=True):
        if "plate" not in shot:
            continue
        margin = spec.get("edge_chunks", 0) * MINIMAX_H3_LATENTS_PER_CHUNK
        if start > 0:
            start += margin
        if stop < count:
            stop -= margin
        if stop <= max(start, fixed_frames):
            continue
        key = shot["plate"], shot["mask"]
        if key not in encoded:
            encoded[key] = encode_plate(item, entry, device, codec.vae, torch, shot)
        plate, weights = encoded[key]
        projection = prepare_projection(video, plate, weights, count, fixed_frames, spec["strength"], torch,
                                        start=start, stop=stop)
        parts.append(projection)
        weighted_fraction += projection.fraction * (stop - start)
    del codec
    tdm.release_memory()
    if not parts:
        raise ValueError("The camera plates do not cover generated latent frames")
    if not cuts:
        return parts[0]
    if any(part.rows.numel() == 0 for part in parts):
        raise ValueError("Each camera plate must constrain at least one generated frame")
    return SimpleNamespace(**{key: torch.cat([getattr(part, key) for part in parts])
                              for key in ("rows", "clean", "alpha", "noise")},
                           fraction=weighted_fraction / count, cut_frames=cuts)


def project(video, anchor, time):
    """Restore protected rows along the same rectified-flow path and noise draw."""
    target = anchor.noise.lerp(anchor.clean, time)
    restored = video.index_select(0, anchor.rows).lerp(target, anchor.alpha)
    video.index_copy_(0, anchor.rows, restored)
