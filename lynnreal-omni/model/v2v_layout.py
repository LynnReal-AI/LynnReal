"""Packed reference rows for five-second V2V continuation."""
from dataclasses import replace

import torch
from diffusers.modular_pipelines.minimax_h3.packing import (
    MINIMAX_H3_VIDEO_TAG,
    _ROPE_FRAME_RESCALE,
    patchify_video_latents,
)


def prepend_video_conditions(layout, positions):
    """Insert fixed or denoised video history immediately after the text."""
    start = len(layout.text_indices)
    count = len(positions)
    return replace(
        layout, sequence_length=layout.sequence_length + count,
        position_ids=torch.cat((layout.position_ids[:start], positions, layout.position_ids[start:])),
        token_tags=torch.cat((layout.token_tags[:start],
                              layout.token_tags.new_full((count,), MINIMAX_H3_VIDEO_TAG),
                              layout.token_tags[start:])),
        video_indices=torch.cat((torch.arange(start, start + count), layout.video_indices + count)),
        audio_indices=layout.audio_indices + count,
        num_condition_video_rows=layout.num_condition_video_rows + count,
    )


def framepack(layout, history, patch_size):
    """Retain a dense sink, eight sparse middle frames, and two recent frames."""
    n_frames, height, width = history.shape[-3:]
    grid_h, grid_w = height // patch_size[1], width // patch_size[2]
    spatial = grid_h * grid_w
    if n_frames < 4:
        raise ValueError("FramePack requires at least four history latents")
    newest = n_frames - 1
    middle_end = newest - 3
    slots = min(8, middle_end)
    plan = [(0, 1)]
    plan += [(1 + round(i * (middle_end - 1) / max(slots - 1, 1)), 4) for i in range(slots)]
    plan += [(newest - 2, 2), (newest - 1, 2)]
    tokens = patchify_video_latents(history, patch_size).reshape(n_frames, spatial, -1)
    target_grid = layout.position_ids[layout.video_indices[:spatial], 1:]
    text_end = float(len(layout.text_indices))
    packed, positions = [], []
    for frame, stride in plan:
        yi = torch.arange(grid_h)[stride // 2::stride]
        xi = torch.arange(grid_w)[stride // 2::stride]
        indices = (yi[:, None] * grid_w + xi[None, :]).flatten()
        t = text_end + _ROPE_FRAME_RESCALE * frame / (newest - 1)
        positions.append(torch.cat((target_grid.new_full((len(indices), 1), t), target_grid[indices]), dim=1))
        packed.append(tokens[frame, indices])
    positions = torch.cat(positions)
    if len(positions) > 2 * spatial:
        raise ValueError("Packed history exceeded two dense latent frames")
    # Target slots 0 and 1 hold the known RGB tail and first novel video latent.
    shifted = layout.position_ids.clone()
    shifted[layout.video_indices, 0] += 4 * _ROPE_FRAME_RESCALE
    shifted[layout.audio_indices, 0] += 5 * _ROPE_FRAME_RESCALE
    return prepend_video_conditions(replace(layout, position_ids=shifted), positions), torch.cat(packed)


def add_pose_reference(entry, pose):
    """Preserve the native pose-reference offset and reserve the V2V history interval."""
    layout, ref = entry["layout"], pose["layout"]
    text_end = len(layout.text_indices)
    count = ref.num_condition_video_rows
    ref_rows = ref.video_indices[:count]
    history_count = layout.num_condition_video_rows
    if (not torch.equal(layout.token_tags[layout.text_indices], ref.token_tags[ref.text_indices])
            or entry["latent_shape"] != pose["latent_shape"] or ref.num_condition_audio_rows):
        raise ValueError("Pose and V2V target conditioning use incompatible geometry")
    target = layout.video_indices[history_count:]
    ref_target = ref.video_indices[count:]
    head_offset = layout.position_ids[target[0], 0] - text_end
    pose_span = ref.position_ids[ref_target[0], 0] - text_end
    updated = layout.position_ids.clone()
    updated[layout.audio_indices, 0] += pose_span
    updated[target, 0] += pose_span
    ref_positions = ref.position_ids[ref_rows].clone()
    ref_positions[:, 0] += head_offset
    expected = ref.position_ids[ref_target].clone()
    expected[:, 0] += head_offset
    if not torch.allclose(updated[target], expected, atol=1e-9, rtol=0):
        raise ValueError("Native pose reference moved off the target frame clock")
    layout = prepend_video_conditions(replace(layout, position_ids=updated), ref_positions)
    clean = pose["clean_condition"]
    if history_count:
        clean = torch.cat((clean, entry["clean_condition"].to(clean)))
    return dict(entry, layout=layout, clean_condition=clean, pose_condition_rows=count,
                joint_history_rows=history_count)


def consecutive_video_layout(layout):
    """Place the reference video, history, fixed head and target in one contiguous group."""
    order = torch.cat((layout.text_indices, layout.audio_indices, layout.video_indices))
    remap = torch.empty_like(order)
    remap[order] = torch.arange(order.numel(), device=order.device)
    return replace(layout, position_ids=layout.position_ids[order], token_tags=layout.token_tags[order],
                   text_indices=remap[layout.text_indices], audio_indices=remap[layout.audio_indices],
                   video_indices=remap[layout.video_indices])


def prepend_audio_overlap(layout, count):
    """Prepend per-channel states on the AV clock, keeping all media after text."""
    rows = layout.audio_indices.reshape(2, -1)
    start, stop = int(rows[0, 0]), int(rows[-1, -1]) + 1
    if layout.num_condition_audio_rows or stop - start != rows.numel():
        raise ValueError("Audio overlap needs contiguous generated stereo audio")
    positions = layout.position_ids.clone()
    shift = max(0.0, float(len(layout.text_indices)) - float(positions[start, 0]) + count)
    positions[layout.video_indices, 0] += shift
    positions[layout.audio_indices, 0] += shift
    audio = positions[rows]
    prefix = audio[:, :1].repeat(1, count, 1)
    prefix[:, :, 0] -= torch.arange(count, 0, -1, dtype=prefix.dtype)
    audio = torch.cat((prefix, audio), dim=1).flatten(0,1)
    tags = layout.token_tags[start].expand(2 * count)
    layout = replace(
        layout, sequence_length=layout.sequence_length + 2 * count,
        position_ids=torch.cat((positions[:start], audio, positions[stop:])),
        token_tags=torch.cat((layout.token_tags[:start], tags, layout.token_tags[start:])),
        audio_indices=torch.arange(start, stop + 2 * count),
        video_indices=layout.video_indices + 2 * count * (layout.video_indices >= stop),
    )
    return layout, shift
