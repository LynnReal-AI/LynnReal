"""Shard attention projections together with their assigned attention heads."""
import torch
from torch import nn


def keep_projection_rows(linear, first, stop):
    linear.weight = nn.Parameter(linear.weight[first:stop], requires_grad=False)
    if linear.bias is not None:
        linear.bias = nn.Parameter(linear.bias[first:stop], requires_grad=False)
    linear.out_features = stop - first


def shard_qkv(core, rank, world, output_rows=None, *, preserve_output_geometry=False):
    import torch.distributed as dist

    heads = core.config.num_attention_heads
    channels = core.config.attention_head_dim
    if world < 2 or heads % world:
        raise ValueError("The QKV rank count must divide the attention heads")
    local_heads = heads // world
    width = local_heads * channels
    first = rank * width
    stop = first + width
    calls = [0]
    workspace = None
    if preserve_output_geometry and output_rows is None:
        raise ValueError("Preserving the output projection geometry requires sharded output rows")

    def gather(module, args):
        nonlocal workspace
        (value,) = args
        if value.ndim != 3 or value.shape[0] != 1 or value.shape[-1] != width:
            raise ValueError("Unexpected head-sharded attention output shape")
        tokens = value.shape[1]
        local = value.squeeze(0).contiguous()
        if output_rows is None:
            rows = tokens
            packed = local.new_empty((world * rows, width))
            dist.all_gather_into_tensor(packed, local)
        else:
            sizes = output_rows.sizes
            if tokens != sum(sizes):
                raise ValueError("Attention and feed-forward token counts differ")
            rows = sizes[rank]
            packed = local.new_empty((world * rows, width))
            dist.all_to_all_single(packed, local, output_split_sizes=[rows] * world, input_split_sizes=list(sizes))
        full = packed.view(world, rows, width).transpose(0, 1).reshape(1, rows, heads * channels)
        calls[0] += 1
        if preserve_output_geometry:
            if workspace is None:
                workspace = full.new_zeros((1, tokens, heads * channels))
            workspace[:, output_rows.rows].copy_(full)
            return (workspace,)
        return (full,)

    def select_output(module, args, output):
        return output[:, output_rows.rows]

    for block in core.transformer_blocks:
        attention = block.attn
        if attention.fused_projections or attention.heads != heads:
            raise ValueError("QKV sharding requires the separate H3 head projections")
        for layer in (attention.to_q, attention.to_k, attention.to_v):
            base = layer.get_base_layer()
            adapter = layer.lora_B["default"]
            if (not isinstance(base, nn.Linear) or not isinstance(adapter, nn.Linear)
                    or base.out_features != heads * channels or adapter.out_features != heads * channels):
                raise ValueError("Unexpected native and LoRA attention head geometry")
            keep_projection_rows(base, first, stop)
            keep_projection_rows(adapter, first, stop)
            layer.out_features = width
        attention.heads = local_heads
        projection = attention.to_out[0]
        projection.register_forward_pre_hook(gather)
        if preserve_output_geometry:
            projection.register_forward_hook(select_output)
    return calls
