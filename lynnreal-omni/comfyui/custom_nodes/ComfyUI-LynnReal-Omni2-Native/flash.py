"""Omni 2 grid selection and 1.0-style ComfyUI block replacements."""
import bisect
import torch
import comfy.model_prefetch

def condition_safe_compression_layout(position_ids, video_indices, stride=2):
    """Select true latent-video rows per rotary frame, never Qwen image rows.

    Modality tags are NOT sequence ownership: Qwen image embeddings inside
    text_indices also have tag 0. Preserve every non-video row exactly. This
    helper does not alter positions, tags, weights or the running model.
    """
    import torch
    if stride < 2 or position_ids.ndim != 2 or video_indices.ndim != 1:
        raise ValueError("invalid compression layout/stride")
    count = len(position_ids)
    keep = torch.ones(count, dtype=torch.bool, device=position_ids.device)
    keep[video_indices] = False
    mapped = torch.arange(count, device=position_ids.device)
    times = position_ids.index_select(0, video_indices)[:, 0]
    for time in torch.unique(times):
        rows = video_indices[times == time]
        coords = position_ids.index_select(0, rows)
        h, hi = torch.unique(coords[:, 1], sorted=True, return_inverse=True)
        w, wi = torch.unique(coords[:, 2], sorted=True, return_inverse=True)
        cells = hi * len(w) + wi
        if len(rows) != len(h) * len(w) or torch.unique(cells).numel() != len(rows):
            # A time slice that is not a full spatial grid (for example the single
            # native-keyframe frame of a ti2v request) has no well-defined stride
            # selection, so keep every row of that slice untouched instead of
            # failing the request.
            keep[rows] = True
            continue
        hk = torch.unique(torch.cat((torch.arange(0, len(h), stride, device=h.device),
                                    torch.tensor([len(h)-1], device=h.device))))
        wk = torch.unique(torch.cat((torch.arange(0, len(w), stride, device=w.device),
                                    torch.tensor([len(w)-1], device=w.device))))
        selected = torch.isin(hi, hk) & torch.isin(wi, wk)
        keep[rows[selected]] = True
        grid = torch.empty(len(rows), dtype=torch.long, device=rows.device)
        grid[cells] = rows
        nearest_h = hk[(h[:, None] - h[hk][None, :]).abs().argmin(dim=1)]
        nearest_w = wk[(w[:, None] - w[wk][None, :]).abs().argmin(dim=1)]
        mapped[rows] = grid[nearest_h[hi] * len(w) + nearest_w[wi]]
    indices = keep.nonzero(as_tuple=False).flatten()
    offsets = torch.full((count,), -1, dtype=torch.long, device=position_ids.device)
    offsets[indices] = torch.arange(len(indices), device=position_ids.device)
    inverse = offsets[mapped]
    if bool((inverse < 0).any()):
        raise ValueError("compressed mapping refers to a dropped anchor")
    return indices, inverse, None, None

def repack_segments(segments, keep):
    """Rewrite `(start, stop, mod_row)` spans onto the compressed row numbering.

    A span's compressed start and stop are the ranks of its own bounds, so the spans stay
    contiguous and ordered. A per-row modulation table is selected the same way the rows were:
    the kept rows inside a span are exactly `keep[first:last]`.
    """
    kept = keep.tolist()
    packed = []
    for start, stop, row in segments:
        first = bisect.bisect_left(kept, start)
        last = bisect.bisect_left(kept, stop)
        if last <= first:
            continue
        if isinstance(row, torch.Tensor):
            row = row[keep[first:last] - start]
        packed.append((first, last, row))
    return packed



class Block:
    def __init__(self, shared, index, start, end, stride):
        self.shared, self.index = shared, index
        self.start, self.end, self.stride = start, end, stride

    def __call__(self, args, extra_args):
        state = self.shared
        run = extra_args["original_block"]
        x = args["img"]
        if self.index == self.start:
            state.clear()
            with comfy.model_prefetch.pause_malloc_graph():
                layout = args["layout"]
                rows = torch.cat([torch.arange(a, b, device=x.device)
                                  for a, b, k in layout.segments if k in {"video", "ref_img", "cond"}])
                keep, inv, _, _ = condition_safe_compression_layout(
                    layout.position_ids.to(x.device), rows, self.stride)
                small = x.index_select(0, keep)
                state.update(full=x, inverse=inv, original=small.clone(),
                             rope=args["rope_freqs"].index_select(1, keep).contiguous(),
                             mod=repack_segments(args["mod_segments"], keep))
                x = small
        if self.index == self.end:
            with comfy.model_prefetch.pause_malloc_graph():
                full = state["full"]
                delta = x - state["original"]
                for target, indices in zip(full.split(16384), state["inverse"].split(16384)):
                    target.add_(delta.index_select(0, indices))
                state.clear()
            return run(dict(args, img=full))
        return run(dict(args, img=x, rope_freqs=state["rope"], mod_segments=state["mod"]))

    def cleanup(self):
        self.shared.clear()

    def models(self):
        return []

    def to(self, device_or_dtype):
        return self


class FlashCompression:
    CATEGORY = "LynnReal/Omni 2"
    RETURN_TYPES = ("MODEL",)
    FUNCTION = "apply"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"model": ("MODEL",),
                             "start_block": ("INT", {"default": 2, "min": 1, "max": 40}),
                             "end_block": ("INT", {"default": 28, "min": 2, "max": 41}),
                             "spatial_stride": ("INT", {"default": 2, "min": 2, "max": 8})}}

    def apply(self, model, start_block, end_block, spatial_stride):
        if len(model.model.diffusion_model.blocks) != 42 or start_block >= end_block:
            raise ValueError("Expected Omni 2 Flash with 42 blocks and start < end")
        result, shared = model.clone(), {}
        for i in range(start_block, end_block + 1):
            result.set_model_patch_replace(Block(shared, i, start_block, end_block, spatial_stride),
                                           "dit", "double_block", i)
        return (result,)
