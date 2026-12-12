"""Run with the ComfyUI Python. Pass the path to the ComfyUI checkout."""
import sys
import importlib.util
from pathlib import Path
import torch

C = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(C))
sys.argv = [sys.argv[0], "--cpu"]
sys.modules["triton"] = None
import comfy.options
comfy.options.enable_args_parsing()
import comfy.model_management
import comfy.ops
import comfy.samplers
from comfy.ldm.minimax.model import DiTBlock, rope_rotation_table, time_shift_sigma
from comfy.model_sampling import ModelSamplingAV
p = C/'custom_nodes/ComfyUI-LynnReal-Omni2-Native/__init__.py'
spec = importlib.util.spec_from_file_location("omni_test", p)
pack = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = pack
spec.loader.exec_module(pack)
from omni_test.convert_lite import compact, schedule
from omni_test.lite import Clock, Modulation
from omni_test import streaming

with torch.inference_mode():
    torch.manual_seed(777)
    ms = ModelSamplingAV()
    ms.set_parameters(shift=12.,audio_shift=3.)
    for steps in (3,8,30):
        groups = schedule(steps,"cpu")
        clock = Clock(groups)
        for sigma in comfy.samplers.simple_scheduler(ms,steps)[:-1]:
            s = ms.timestep(sigma)/1000
            for refs in ([],[.999],[1.],[.999,1.]):
                times = torch.tensor(sorted(set([float(1-s),float(1-time_shift_sigma(s,12.,3.)),*refs])))
                sl = clock.locate(times[:,None])
                assert len(times)==sl.stop-sl.start
        print("All clocks resolved at",steps,"steps")
    layer = DiTBlock(128,1,128,192,16,1e-5,1e-5,operations=comfy.ops.manual_cast)
    layer.eval().requires_grad_(False)
    for name,param in layer.named_parameters():
        if param.ndim==1: param.fill_(1 if 'norm' in name else 0)
        else: param.normal_(std=.02)
    times = torch.tensor(groups[1])[:,None]
    orig = layer.adaln_proj
    rows = torch.randn(clock.length,orig.hidden*orig.expand*orig.modalities).mul_(.15)
    rows[-1].copy_(rows[0])
    table,ids = compact(rows)
    layer.adaln_proj = Modulation(table,clock,orig,ids)
    assert torch.equal(torch.cat(layer.adaln_proj(times),dim=1).view(len(times),-1),rows[clock.locate(times)])
    try:
        clock.locate(torch.tensor([[.723528]]))
    except ValueError:
        pass
    else:
        raise AssertionError("Out-of-schedule time accepted")
    streaming.ROWS = 32
    x = torch.randn(115,128)
    segs = [(0,7,0),(7,48,1),(48,115,torch.arange(67)%3)]
    rope = rope_rotation_table(torch.randn(115,96),torch.float32)
    ref = layer(x.clone(),times,segs,rope)
    out = streaming.streamed_block(layer,{})(x.clone(),times,segs,rope)
    print('Full vs tiled max abs error',float((ref-out).abs().max()))
    torch.testing.assert_close(out,ref,atol=1e-5,rtol=1e-5)
    # Compare independent Q/K/V updates and both projections of SwiGLU.
    branches = {}
    for name in ("attn.qkv_proj", "attn.out_proj", "mlp.fc1", "mlp.fc2"):
        module = layer.get_submodule(name)
        parts = (0, 1, 2) if name == "attn.qkv_proj" else (None,)
        branches[name] = [
            (idx, torch.randn(8, module.in_features) * .03,
             torch.randn(module.out_features // len(parts), 8) * .03)
            for idx in parts
        ]
    out = streaming.streamed_block(layer,branches)(x.clone(),times,segs,rope)
    for name, updates in branches.items():
        weight = layer.get_submodule(name).weight
        for part, left, right in updates:
            dst = weight if part is None else weight.chunk(3, dim=0)[part]
            dst.add_(right @ left)
    ref = layer(x.clone(),times,segs,rope)
    print('Low rank vs fused max abs error',float((ref-out).abs().max()))
    torch.testing.assert_close(out,ref,atol=1e-5,rtol=1e-5)
    print('PASS')
