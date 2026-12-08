"""Guide fixed-camera background appearance during pose denoising."""

import torch
import torch.nn.functional as F


class BackgroundAnchor:
    def __init__(self, video, control, height, width, period, *,
                 per_phase=False, preserve_detail=False, protect_moving_features=False, mask=None):
        self.height, self.width, self.period = height, width, period
        self.per_phase = per_phase
        self.preserve_detail = preserve_detail
        grid = self.grid(video)
        background = mask if mask is not None else self.background_weights(self.grid(control))
        self.reference, self.confidence = self.by_phase(grid, background)
        self.detail_confidence = self.confidence
        if preserve_detail and protect_moving_features:
            stability = []
            for phase in range(period):
                difference = (grid[phase::period] - self.reference[phase]).abs().mean(-1, keepdim=True)
                weight = background[phase::period]
                deviation = (difference * weight).mean(0) / self.confidence[phase].clamp_min(.05)
                # Moving sleeves and props can sit outside the hand geometry.
                nearby_motion = F.max_pool2d(deviation.permute(2, 0, 1)[None], 3, 1, 1)[0]
                stability.append((1 - nearby_motion / .35).clamp_(0, 1).permute(1, 2, 0))
            self.detail_confidence = self.confidence * torch.stack(stability)
        if mask is not None:
            weights = self.detail_confidence.permute(0,3,1,2)
            reference = self.reference.permute(0,3,1,2)
            density = F.avg_pool2d(weights,7,1,3,count_include_pad=False)
            nearby = F.avg_pool2d(reference*weights,7,1,3,count_include_pad=False)
            nearby /= density.clamp_min(.04)
            trust = (weights/.45).clamp_(0,1)
            self.lock_reference = torch.lerp(nearby,reference,trust).permute(0,2,3,1)
            self.lock_confidence = ((weights+density*.75)/.45).clamp_(0,1).permute(0,2,3,1)
            if protect_moving_features:
                self.lock_confidence = self.lock_confidence.mean(dim=0,keepdim=True).expand_as(
                    self.lock_confidence)
            else:
                self.fill_subject_region(grid,mask)

    def fill_subject_region(self, grid, mask):
        # Measure each static region only at times when it is clear of the
        # figure. Fill areas hidden throughout the opening from nearby scenery.
        occupied = 1 - mask
        exclusion = F.max_pool2d(occupied.permute(0,3,1,2),3,1,1).permute(0,2,3,1)
        clean, confidence = self.by_phase(grid,1-exclusion)
        seen = confidence[...,0] >= .32
        cols = torch.arange(self.width, device=mask.device).expand_as(seen)
        missing = torch.full_like(cols,self.width)
        left = torch.where(seen,cols,-1).cummax(dim=2).values
        right = torch.where(seen,cols,missing).flip((2,)).cummin(dim=2).values.flip((2,))
        available = seen.any(dim=2,keepdim=True)[...,None]
        lo = torch.where(left>=0,left,right).clamp(0,self.width-1)
        hi = torch.where(right<self.width,right,left).clamp(0,self.width-1)
        a = clean.gather(2,lo[...,None].expand_as(clean))
        b = clean.gather(2,hi[...,None].expand_as(clean))
        fraction = ((cols-lo)/(hi-lo).clamp_min(1))[...,None]
        self.lock_reference = torch.where(available,torch.lerp(a,b,fraction),self.lock_reference)
        self.lock_confidence = available.to(mask).expand_as(self.lock_confidence)

    def grid(self, rows):
        return rows.reshape(-1, self.height, self.width, rows.shape[-1])

    @staticmethod
    def background_weights(shape):
        """Exclude the driven subject and its immediate neighborhood."""
        edge = torch.cat((shape[:, 0, 0], shape[:, 0, -1], shape[:, -1, 0], shape[:, -1, -1]))
        neutral = edge.median(dim=0).values
        occupancy = (shape - neutral).abs().mean(-1)
        threshold = (occupancy.flatten(1).quantile(.90, dim=1) * .60).view(-1, 1, 1).clamp_min_(.06)
        moving = (occupancy / threshold).clamp_(0, 1)
        moving = F.max_pool2d(moving[:, None], 5, stride=1, padding=2)
        blurred = F.avg_pool2d(moving, 3, stride=1, padding=1, count_include_pad=False)
        return 1 - blurred.permute(0, 2, 3, 1)

    def by_phase(self, grid, background):
        images, confidence = [], []
        for phase in range(self.period):
            alpha = background[phase::self.period]
            coverage = alpha.mean(dim=0)
            image = (grid[phase::self.period] * alpha).mean(dim=0) / coverage.clamp_min(.05)
            images.append(image)
            confidence.append(coverage)
        return torch.stack(images), torch.stack(confidence)

    def guide(self, video, velocity, control, first_free, time, strength):
        spatial = self.height*self.width
        noisy = self.grid(video[first_free:])
        flow = self.grid(velocity[first_free:])
        if (first_free // spatial) % self.period or len(noisy) < self.period:
            raise ValueError("Background guidance needs a full, aligned latent codec block")
        background = self.background_weights(self.grid(control[first_free:]))
        sigma = 1 - time
        clean = noisy + sigma * flow
        predicted, confidence = self.by_phase(clean, background)
        coverage = (confidence * self.confidence.to(video)).permute(0, 3, 1, 2)
        delta = (self.reference.to(video) - predicted).permute(0, 3, 1, 2)
        # Use slow spatial changes from the visible background on both sides.
        # An exposure offset is shared across codec phases so the decoder
        # does not see a different color correction every 17 frames.
        weighted = delta * coverage
        if not self.per_phase:
            weighted = weighted.mean(dim=0, keepdim=True)
            coverage = coverage.mean(dim=0, keepdim=True)
        summed = F.avg_pool2d(weighted, 7, stride=1, padding=3, count_include_pad=False)
        support = F.avg_pool2d(coverage, 7, stride=1, padding=3, count_include_pad=False)
        correction = (summed / support.clamp_min(.12)).clamp_(-.65, .65).permute(0, 2, 3, 1)
        if self.per_phase or self.preserve_detail:
            phase = torch.arange(len(noisy), device=video.device) % self.period
        if self.per_phase:
            correction = correction[phase]
        if self.preserve_detail:
            # A fixed-camera body guide may pull in a new floor or walls. Keep
            # the first window's static scene detail where it was visible.
            local = (self.reference.to(video)[phase] - clean).clamp_(-1.5, 1.5)
            trust = self.detail_confidence.to(video)[phase]
            correction = torch.lerp(correction, local, trust)
        return (strength / sigma * correction * background).reshape_as(velocity[first_free:])

    def lock(self, video, noise, mask, time, strength):
        frames = self.grid(video)
        phases = torch.arange(len(frames), device=frames.device) % self.period
        background = self.lock_reference.to(frames)[phases]
        confidence = self.lock_confidence.to(frames)[phases]
        aligned = self.grid(noise).lerp(background,time)
        frames.lerp_(aligned,strength * mask.to(frames) * confidence)
