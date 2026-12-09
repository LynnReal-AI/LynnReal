"""Native H3 inference operators."""

from __future__ import annotations

import torch


def make_layout(tags, shape, num_audio, structure_shape=None, image=False):
    """[Qwen | ref image | structure | audio | ONE keyframe | noisy video].

    An optional Ref2VA image occupies ONE rotary slot, not 5/3 video units.
    Structure at L+image_slot+p(i), target/keyframe/audio at L+Delta+p(i),
    Delta=image_slot+p(T_reference). Paired times correspond without collapsing
    the two modalities into identical temporal RoPE (native Ref2VA domain).
    Spatial axes use each canvas' native aspect-normalized coordinates.
    """
    from diffusers.modular_pipelines.minimax_h3.packing import (
        MiniMaxH3PackedSequence, build_packed_sequence, _temporal_position_span,
    )
    T, H, W = map(int, shape)
    if T < 1 or min(H, W) < 2 or H % 2 or W % 2:
        raise ValueError('positive native temporal/even spatial geometry required')
    tags = tags.reshape(-1).cpu()
    base = build_packed_sequence(tags, T, H, W, int(num_audio), (1, 2, 2),
                                 keyframe_anchors=('first',) if image else ())
    L = len(tags)
    k = H * W // 4 if image else 0
    picture_positions = base.position_ids[base.video_indices[:k]].clone()
    image_slot = float(image)
    r = 0
    if structure_shape is not None:
        st, sh, sw = map(int, structure_shape)
        if st != T or min(sh, sw) < 2 or sh % 2 or sw % 2:
            raise ValueError('structure must have the same physical frame clock and an even canvas')
        # Native Ref2VA builds each complete canvas in its own aspect-normalized
        # spatial coordinates. Different source DARs must not force a crop or
        # anisotropic resize. The physical temporal clock remains shared.
        reference = build_packed_sequence(torch.empty(0, dtype=torch.long), st, sh, sw, 0, (1, 2, 2))
        ref_positions = reference.position_ids + torch.tensor((float(L) + image_slot, 0., 0.))
        r = len(ref_positions)
        delta = image_slot + _temporal_position_span(st)
    else:
        ref_positions = torch.empty((0, 3), dtype=torch.float64)
        delta = image_slot
    # Reorder native packed rows only. Keep the modality-local video order
    # [ref image, structure, keyframe, target] is H3's modality-local order.
    key_ids = base.video_indices[:k]
    pred_ids = base.video_indices[k:]
    media_ids = torch.cat((base.audio_indices, key_ids, pred_ids))
    media_positions = base.position_ids[media_ids].clone()
    media_positions[:, 0] += delta
    positions = torch.cat((base.position_ids[:L], picture_positions, ref_positions, media_positions))
    a = base.audio_indices.numel()
    prefix = k + r
    cond_ids = torch.cat((torch.arange(L, L + prefix), torch.arange(L + prefix + a, L + prefix + a + k)))
    pred = torch.arange(L + prefix + a + k, len(positions))
    videos = torch.cat((cond_ids, pred))
    audios = torch.arange(L + prefix, L + prefix + a)
    token_tags = torch.empty(len(positions), dtype=torch.long)
    token_tags[:L] = tags
    token_tags[videos] = 0
    token_tags[audios] = 2
    return MiniMaxH3PackedSequence(len(positions), positions, token_tags, videos,
                                  audios, torch.arange(L), r + 2 * k, 0)

