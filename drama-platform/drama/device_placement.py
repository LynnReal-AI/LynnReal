"""Keep sequential DiT block groups resident on two identical GPUs."""
import torch

from .placement import module_bytes, residence
from .temporal import StepProjection


def install_resident_split(blocks, devices, tokens, width):
    primary, secondary = devices
    sizes = [module_bytes(block) for block in blocks]
    split = residence(torch.cuda.mem_get_info(primary)[0], sizes, 0, tokens, width,
                      transfer_overlap=False, conservative=False)
    if not 0 < split < len(blocks):
        return None
    rest = sizes[split:]
    capacity = residence(torch.cuda.mem_get_info(secondary)[0], rest, 0, tokens, width,
                         transfer_overlap=False, conservative=False)
    if capacity != len(rest):
        return None
    if any(not isinstance(block.adaln_proj, StepProjection) for block in blocks[split:]):
        raise ValueError("Two-device placement needs precomputed AdaLN tables")

    shared = None

    def place_block(block, first, last):
        original = block.forward

        def forward(hidden, temb, indices, rotary, attention=None, adaln_table=None):
            nonlocal shared
            if attention is not None or adaln_table is not None:
                raise ValueError("Two-device placement expects the native unmasked H3 schedule")
            with torch.cuda.device(secondary):
                if first:
                    shared = (
                        temb.to(secondary, non_blocking=True),
                        indices.to(secondary, non_blocking=True),
                        tuple(value.to(secondary, non_blocking=True) for value in rotary),
                    )
                    hidden = hidden.to(secondary, non_blocking=True)
                out = original(hidden, *shared)
                if last:
                    shared = None
                    return out.to(primary, non_blocking=True)
                return out

        block.forward = forward

    for index, block in enumerate(blocks):
        target = primary if index < split else secondary
        with torch.cuda.device(target):
            block.to(target)
            if index >= split:
                table = block.adaln_proj
                table.tables = [
                    tuple(value.to(target, non_blocking=True) for value in row)
                    for row in table.tables
                ]
                place_block(block, index == split, index == len(blocks) - 1)
    return split, len(blocks) - split
