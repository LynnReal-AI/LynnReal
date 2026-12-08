"""Replay a fully resident DiT forward with its original per-step AdaLN values."""
from contextlib import ExitStack
from time import monotonic

import torch

from .temporal import StepProjection


def same_inputs(reference, candidate):
    if reference.keys() != candidate.keys():
        return False
    for key, value in reference.items():
        other = candidate[key]
        if value is other:
            continue
        if isinstance(value, torch.Tensor) and isinstance(other, torch.Tensor):
            if value.shape != other.shape or value.dtype != other.dtype or value.device != other.device:
                return False
            if key != "timestep" and not torch.equal(value, other):
                return False
        elif not isinstance(value, (bool, int, float, str, type(None))) or value != other:
            return False
    return True


class DenoiseGraph:
    def __init__(self, model, core, tdm, plan, cursor, protected_steps):
        self.model = model
        self.core = core
        self.tdm = tdm
        self.plan = plan
        self.cursor = cursor
        self.protected_steps = protected_steps
        self.projections = [*(block.adaln_proj for block in core.transformer_blocks), core.norm_out.linear]
        if not all(isinstance(projection, StepProjection) for projection in self.projections):
            raise ValueError("CUDA Graph denoising requires precomputed AdaLN projections")
        self.graph = None
        self.capture_seconds = 0.
        self.replays = 0
        self.steps = set()

    @staticmethod
    def joined(table):
        return torch.cat(table, dim=-1) if isinstance(table, tuple) else table

    def eager(self, video, audio, index):
        return self.tdm.predict_curriculum(self.model, video, audio, self.plan.forwards[index], self.plan.indices)

    def capture(self, video, audio, index):
        from solarwm.backends.minimax_h3.model import get_parameter_dtype

        started = monotonic()
        reference = self.plan.forwards[index]
        self.steps = {step for step, values in enumerate(self.plan.forwards) if step >= index
                      and (step in self.protected_steps) == (index in self.protected_steps)
                      and same_inputs(reference, values)}
        if len(self.steps) < 2:
            raise ValueError("CUDA Graph denoising needs two or more compatible schedule steps")
        samples = [self.joined(projection.tables[index]) for projection in self.projections]
        sizes = [sample.numel() for sample in samples]
        self.tables = {step: torch.cat([self.joined(projection.tables[step]).reshape(-1)
                                       for projection in self.projections]) for step in self.steps}
        clock = self.core._time_condition
        with ExitStack() as restore:
            restore.callback(setattr, self.cursor, "step", index)
            self.embeddings = {}
            for step in self.steps:
                self.cursor.step = step
                timestep = self.plan.forwards[step]["timestep"]
                self.embeddings[step] = clock(timestep, timestep, parameter_dtype=get_parameter_dtype)
        static_embedding = self.embeddings[index].clone()
        self.embedding = static_embedding
        self.table = self.tables[index].clone()
        self.video, self.audio = video.clone(), audio.clone()
        self.graph = torch.cuda.CUDAGraph()

        def time_condition(*args, **kwargs):
            return static_embedding

        with ExitStack() as restore:
            restore.callback(setattr, self.core, "_time_condition", clock)
            self.core._time_condition = time_condition
            for projection, packed, sample in zip(self.projections, self.table.split(sizes), samples, strict=True):
                original = projection.tables[index]
                restore.callback(projection.tables.__setitem__, index, original)
                value = packed.view(sample.shape)
                projection.tables[index] = value.split([part.shape[-1] for part in original], dim=-1) \
                    if isinstance(original, tuple) else value
            with torch.cuda.graph(self.graph):
                self.output = self.eager(self.video, self.audio, index)
        self.capture_seconds = monotonic() - started

    def __call__(self, video, audio, index):
        if not index:
            return self.eager(video, audio, index)
        if self.graph is None:
            self.capture(video, audio, index)
        if index not in self.steps:
            return self.eager(video, audio, index)
        self.video.copy_(video)
        self.audio.copy_(audio)
        self.table.copy_(self.tables[index])
        self.embedding.copy_(self.embeddings[index])
        self.graph.replay()
        self.replays += 1
        return self.output
