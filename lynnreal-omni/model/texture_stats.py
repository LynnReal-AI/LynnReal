"""Bound multiscale drift of the estimated clean latent during continuation.

Pool over space, independently per H3 temporal phase. No retained image grid,
no pixel correspondences and no changes to the two clean context latents.
"""
import torch


def _bands(rows, cells):
    # Skip the two exceptional opening grids (or the two clean history grids).
    # Each row contains a 2x2 patch per channel. Split DC and patch detail.
    x = rows[2*cells:].float().view(-1, 5, cells, 24, 4)
    low = x.mean(-1, keepdim=True)
    return low, x - low


def _moments(band):
    x = band.permute(1, 0, 2, 4, 3).reshape(5, -1, 24)
    mean = x.mean(1, keepdim=True)
    x = x - mean
    cov = (x.transpose(1, 2) @ x) / x.shape[1]
    return mean, cov


def _contrast(detail):
    # Average rectified detail over spatial patches per codec phase and channel.
    # Less sensitive than covariance to a few large object boundaries.
    return detail.square().mean(-1).sqrt().mean((0,2), keepdim=True).unsqueeze(-1)

def statistics(opening, cells):
    low, high = _bands(opening, cells)
    return _moments(low), _moments(high), (_contrast(high),)


def _adjust(band, target, detail):
    mean, cov = _moments(band)
    mu, ref = target
    eye = torch.eye(24, device=cov.device)
    floor = (ref.diagonal(dim1=-2,dim2=-1).mean(-1) * .025).clamp_min(.0001)
    ridge = floor[:,None,None] * eye
    # Symmetric least-displacement transform between the regularized covariances.
    # Double precision for the five small eigensystems only.
    d, q = torch.linalg.eigh((cov+ridge).double())
    v = d.clamp_min(1.e-9).sqrt()[:,None,:]
    root = (q*v) @ q.mT
    inverse = (q/v) @ q.mT
    d, q = torch.linalg.eigh(root @ (ref+ridge).double() @ root)
    transport = inverse @ (q*d.clamp_min(1.e-16).sqrt()[:,None,:]) @ q.mT @ inverse
    d, q = torch.linalg.eigh(transport)
    # Never manufacture detail to compensate for a defocused or moving subject.
    gain = d.clamp(.78 if detail else .87, 1. if detail else 1.11) - 1.
    delta = ((q*gain[:,None,:]) @ q.mT).float()
    center = mean.view(1,5,1,24,1)
    change = torch.einsum('btgcp,tcd->btgdp', band-center, delta)
    if not detail:
        change = change + (mu-mean).clamp(-.25,.25).view(1,5,1,24,1)
    return change


def steer(x, v, time_left, cells, target, amount):
    """Return a new velocity. The clean prefix and audio receive no correction."""
    clean = x + v*time_left
    low, detail = _bands(clean, cells)
    delta = _adjust(low, target[0], False) + _adjust(detail, target[1], True)
    # Suppress persistent excess fine texture, never amplify a soft shot.
    # Ignore undersampled partial tails and allow a 3% deadband for motion.
    if len(detail) >= 3:
        gain = (1.03 * target[2][0] / _contrast(detail).clamp_min(1e-5)).clamp(.92, 1.)
        delta = delta + .55 * (gain - 1.) * detail
    # Ease into the correction across the first 17 new RGB frames.
    gate = (torch.arange(1, delta.shape[0]*5+1, device=x.device)/5).clamp(max=1)
    delta = delta*gate.view(-1,5,1,1,1)
    return torch.cat((v[:2*cells],v[2*cells:]+delta.reshape(-1,96)*(amount/time_left)))


def phase_moments(video, grid):
    """Spatially unordered channel moments. H3 packs 17 pixels in time into 5 latent slices."""
    frames = video.view(-1, grid, 24, 4)
    # Use complete temporal blocks only. Leave the pinned row and the partial tail out.
    blocks = frames[:len(frames) // 5 * 5].view(-1, 5, grid, 24, 4)
    if len(blocks) < 2:
        raise ValueError("Need at least two complete H3 temporal blocks")
    std, mean = torch.std_mean(blocks[1:], dim=(0, 2, 4), correction=0)
    return mean, std.clamp_min(1e-4)


def source_moments(entry, refs, decoder, width, height):
    """Freeze a temporal color reference before the first denoising step."""
    import numpy as np
    from diffusers.modular_pipelines.minimax_h3.packing import (
        MINIMAX_H3_PIXEL_MEAN, MINIMAX_H3_PIXEL_STD, prepare_keyframe_image,
    )
    if refs[0].kind == "video":
        # Each ordinary reference is packed in order, before the target sequence.
        count, h, w = entry.pop("source_video_shape")
        grid = (h // 2) * (w // 2)
        rows = entry["clean_condition"][:count * grid].float()
        if count >= 5:
            blocks = rows.reshape(count, grid, 24, 4)[:count // 5 * 5].reshape(-1, 5, grid, 24, 4)
            sd, mean = torch.std_mean(blocks, dim=(0, 2, 4), correction=0)
            return torch.stack((mean, sd.clamp_min(1e-4))).cpu()
        # For very short clips reuse the decoded RGB input retained by preparation.
        img = entry.pop("source_still")
    else:
        from PIL import Image, ImageOps
        with Image.open(refs[0].path) as opened:
            img = ImageOps.exif_transpose(opened).convert("RGB")
    img = prepare_keyframe_image(img, height, width, stretch=False)
    vae = decoder.vae
    device = decoder.device
    def channels(values):
        return torch.as_tensor(values, device=device, dtype=torch.float32).view(1, -1, 1, 1, 1)
    pix = torch.from_numpy(np.array(img)).permute(2, 0, 1)[None, :, None].to(device).float() / 255
    pix = (pix - channels(MINIMAX_H3_PIXEL_MEAN)) / channels(MINIMAX_H3_PIXEL_STD)
    # A keyframe latent cannot be compared directly with all five video phases.
    # Encode one constant clip. Take the posterior mean without consuming RNG.
    raw = vae._encode_clip(pix.repeat(1, 1, vae.config.clip_length, 1, 1))
    z = (raw.chunk(2, dim=1)[0].float() - channels(vae.config.latents_mean)) / channels(vae.config.latents_std)
    if z.shape[1:3] != (24, 5):
        raise ValueError(f"Unexpected temporal H3 source shape {z.shape}")
    sd, mean = torch.std_mean(z[0].transpose(0, 1), dim=(2, 3), correction=0)
    return torch.stack((mean, sd.clamp_min(1e-4))).cpu()


def guide_velocity(video, velocity, grid, remaining, target, strength, pinned=True):
    """Pull the estimated clean endpoint toward first-window statistics during Euler sampling."""
    clean = video + remaining * velocity
    mean, std = phase_moments(clean, grid)
    target_mean, target_std = target
    # Limit changes in moving scenes, and use the same transform at every spatial location.
    shift = (target_mean - mean).clamp(-0.45, 0.45)
    scale = (target_std / std - 1).clamp(-0.18, 0.18)
    frames = clean.view(-1, grid, 24, 4)
    index = torch.arange(len(frames), device=clean.device)
    phase = index % 5
    delta = shift[phase, None, :, None] + (
        frames - mean[phase, None, :, None]
    ) * scale[phase, None, :, None]
    # Correct the first moving slice too. Leave only the shared source row intact.
    if pinned:
        # The shared keyframe already carries the original color. Ease in
        # over one native clip to avoid double correction near that frame.
        delta *= (index.float() / 4).clamp(max=1).pow(1.6).view(-1, 1, 1, 1)
    return velocity + delta.view_as(velocity) * (strength / remaining)
