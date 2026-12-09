"""Native H3 inference operators."""

from __future__ import annotations

import torch


def large_reference_picture(q,original):
    """Native Ref image keeps its own canvas; FL2VA stays ONE target frame."""
    from diffusers.modular_pipelines.minimax_h3.packing import MiniMaxH3PackedSequence,build_packed_sequence
    b=dict(q);l=q['layout'];L=q['prompt'].shape[1]
    small=len(q['render_first']);shape=tuple(original['condition_shapes'][0]);n=shape[0]*shape[1]*shape[2]//4
    if shape[0]!=1:raise ValueError('native picture must have one temporal slot')
    ref=original['clean_condition'][:n]
    p=build_packed_sequence(torch.empty(0,dtype=torch.long),*shape,0,(1,2,2)).position_ids
    p=p+torch.tensor((float(L),0.,0.))
    shift=n-small
    positions=torch.cat((l.position_ids[:L],p,l.position_ids[L+small:]))
    tags=torch.cat((l.token_tags[:L],torch.zeros(n,dtype=l.token_tags.dtype),l.token_tags[L+small:]))
    vi=torch.cat((torch.arange(L,L+n),l.video_indices[small:]+shift))
    b['layout']=MiniMaxH3PackedSequence(l.sequence_length+shift,positions,tags,vi,l.audio_indices+shift,l.text_indices,
        l.num_condition_video_rows+shift,l.num_condition_audio_rows)
    b['clean_condition']=torch.cat((ref,q['clean_condition'][small:]))
    b['condition_shapes']=(shape,*q['condition_shapes'][1:]);b['packed_sequence_tokens']=b['layout'].sequence_length
    b['native_Ref_image_shape']=shape
    return b

