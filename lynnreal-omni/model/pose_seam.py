"""Check a candidate latent handoff before committing the window."""

import numpy as np
import torch
import torch.nn.functional as F

from pose_grid import BOTTOM_BAR_LIMIT, TABLETOP_GRID_LIMIT, bottom_bar_coverage, persistent_scores, tabletop_grid_score


PREVIEW_HEIGHT, PREVIEW_WIDTH = 128, 224


def scene_drift(before, after):
    # Moving subjects usually uncover and cover similar amounts of scenery.
    # A new light or surface produces a persistent change in one direction.
    red, green, blue = (after.mean(0) - before.mean(0)).unbind(0)
    drift = torch.stack((.299 * red + .587 * green + .114 * blue,
                         red - blue, green - (red + blue) / 2))
    threshold = drift.new_tensor([28, 24, 24])[:, None, None] / 255
    rising = (drift > threshold).float().mean((1, 2))
    falling = (drift < -threshold).float().mean((1, 2))
    return (rising - falling).abs().amax() / .08


def changed_area(pixels):
    delta = (pixels[1:] - pixels[:-1]).abs().mean(dim=1)
    changed = delta > (25 / 255)
    return torch.stack((changed.float().mean((1, 2)), changed[:, -26:].float().mean((1, 2))), dim=1)


def jump_score(pixels):
    """Score a broad change at the handoff relative to the preceding motion."""
    area = changed_area(pixels)
    normal = area[12:16].median(dim=0).values
    limit = torch.maximum(area.new_tensor([.15, .28]), normal * 3)
    adjacent = (area[16:20] / limit).amax()
    later = (pixels[24] - pixels[16]).abs().mean(dim=0) > (25 / 255)
    persistent = torch.stack((later.float().mean(), later[-26:].float().mean()))

    exposure = scene_drift(pixels[8:16], pixels[24:34])
    return float(torch.stack((adjacent, (persistent / (limit * 1.5)).amax(), exposure)).amax())


def interior_jump_score(pixels):
    # Compare each frame to its immediate motion history. A sleeve moving
    # across the table over several seconds is expected foreground motion.
    history = changed_area(pixels).unfold(0, 5, 1)
    normal = history[:, :, :4].median(dim=-1).values
    limit = torch.maximum(normal.new_tensor([.15, .28]), normal * 3)
    return float((history[:, :, -1] / limit).amax())


def pale_hand_score(pixels, surfaces):
    extent = surfaces.float().mean((1, 2))
    valid = (extent > .002) & (extent < .35)
    mask = surfaces[:, None].float()
    inside = F.max_pool2d(mask, 5, stride=1, padding=2)[:, 0].bool()
    around = F.max_pool2d(mask, 11, stride=1, padding=5)[:, 0].bool() & ~inside
    value = pixels.amax(dim=1)
    saturation = (value - pixels.amin(dim=1)) / value.clamp_min(.001)
    pale = (value > 145 / 255) & (saturation < 55 / 255)
    coverage = (pale & inside).sum((1, 2)) / inside.sum((1, 2)).clamp_min(1)
    surrounding = (pale & around).sum((1, 2)) / around.sum((1, 2)).clamp_min(1)
    score = torch.minimum(coverage / .18, (coverage - surrounding) / .15)
    return float((score.clamp_min(0) * valid).amax())


def skeleton_score(pixels, guides):
    extent = guides.float().mean((1, 2))
    valid = (extent > .001) & (extent < .025)
    red, green, blue = pixels.unbind(1)
    luma = .299 * red + .587 * green + .114 * blue
    blurred = F.avg_pool2d(luma[:, None], 5, stride=1, padding=2, count_include_pad=False)[:, 0]
    ridge = ((luma - blurred > 27 / 255) & (luma > 115 / 255))[:, None].float()
    near = F.max_pool2d(ridge, 3, stride=1, padding=1)[:, 0].bool()
    wide = F.max_pool2d(ridge, 5, stride=1, padding=2)[:, 0].bool()
    count = guides.sum((1, 2)).clamp_min(1)
    close = (near & guides).sum((1, 2)) / count
    dark = ((blurred < 80 / 255) & guides).sum((1, 2)) / count
    shifted = (wide & guides).sum((1, 2)) / count
    score = torch.maximum(close, shifted * (dark > .40)) / .52
    return float((score * valid).amax())


class SeamCheck:
    def __init__(self, runtime, device, width, height):
        self.runtime, self.device = runtime, device
        self.width, self.height = width, height
        self.decoder = None

    @torch.no_grad()
    def preview(self, video):
        if self.decoder is None:
            self.decoder = self.runtime.Decoders(self.device, audio=False)
        entry = dict(latent_shape=(12, self.height // 16, self.width // 16),
                     prefix_output_frames=0, output_frames=34)
        raw = self.decoder.raw_video(video, entry)
        frames = self.decoder.video_pixels(raw)[0].permute(1, 0, 2, 3)
        if len(frames) != 34:
            raise RuntimeError("The pose seam decoder returned an incomplete preview")
        if not bool(frames.isfinite().all()):
            raise FloatingPointError("Nonfinite pose seam preview")
        return F.adaptive_avg_pool2d(frames, (PREVIEW_HEIGHT, PREVIEW_WIDTH))

    def score(self, video, first_free, guides=None, *, hand=True):
        from continuous_pose import FRAME_BLOCK, LATENT_BLOCK

        spatial = (self.height // 32) * (self.width // 32)
        start = first_free // spatial - LATENT_BLOCK
        if start < 0 or (start + 12) * spatial > len(video):
            return 0.
        # Overlap the previews so interior events have adjacent context.
        span = 2 * LATENT_BLOCK
        tail_start = max(start, (len(video) // spatial - 2) // LATENT_BLOCK * LATENT_BLOCK - span)
        starts = [*range(start, tail_start, LATENT_BLOCK), tail_start]
        score_structure = pale_hand_score if hand else skeleton_score
        score = 0.
        for begin in starts:
            frames = self.preview(video[begin * spatial:(begin + 12) * spatial])
            scene_score = jump_score(frames) if begin == start else interior_jump_score(frames)
            score = max(score, scene_score)
            past = FRAME_BLOCK if begin == start else 0
            if hand and guides is not None:
                rgb = frames.permute(0, 2, 3, 1).cpu().numpy()
                red, green, blue = np.moveaxis(rgb, -1, 0)
                luma = .299 * red + .587 * green + .114 * blue
                grid = tabletop_grid_score(luma)
                bars = bottom_bar_coverage(rgb)
                if begin == start:
                    baseline_grid = float(np.median(grid[:past]))
                    baseline_bar = float(np.median(bars[:past]))
                stable_grid = float(persistent_scores(grid[past:]).max(initial=0.))
                stable_bar = float(persistent_scores(bars[past:]).max(initial=0.))
                score = max(score, stable_grid / max(TABLETOP_GRID_LIMIT, baseline_grid * 1.25),
                            stable_bar / max(BOTTOM_BAR_LIMIT, baseline_bar * 1.25))
            if guides is not None:
                first = begin // LATENT_BLOCK * FRAME_BLOCK + past
                masks = guides[first:first + len(frames) - past].to(frames.device)
                if len(masks):
                    score = max(score, score_structure(frames[past:past + len(masks)], masks))
        return score
