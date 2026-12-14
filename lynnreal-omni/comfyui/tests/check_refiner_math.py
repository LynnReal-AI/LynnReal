"""CPU numerical check using the runtime's patchification. Pass a ComfyUI checkout."""
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

import torch
import torch.nn.functional as F

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
sys.argv = [sys.argv[0], "--cpu"]
import comfy.options
comfy.options.enable_args_parsing()
import comfy.ops
import comfy.model_management
import nodes
from comfy.ldm.minimax.model import unpatchify_video

p = root / "custom_nodes/ComfyUI-LynnReal-Omni2-Native/__init__.py"
spec = importlib.util.spec_from_file_location("omni_test", p)
pack = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = pack
spec.loader.exec_module(pack)
from omni_test import refiner as r
from omni_test.upscale_core import schedule


class Head:
    def __init__(self):
        self.sigmas = []

    def preprocess_text_embeds(self, context):
        return context

    def __call__(self, av, t, context, transformer_options, audio_denoise_mask):
        assert not audio_denoise_mask.any()
        self.sigmas.append(t.item() / 1000)
        return [-av[0] * .125, av[1]]


with torch.inference_mode(), patch.object(r.mm, "load_models_gpu"), patch.object(r, "release"):
    torch.manual_seed(8)
    v = torch.randn(1, 24, 3, 8, 10)
    audio = torch.randn(1, 32, 2, 10)
    context = torch.randn(1, 8, 16)
    samples = dict(samples=r.NestedTensor([v, audio]))
    assert r.Refiner().apply(samples, None, None, "", False)[0] is samples
    assert r.SecondPass().apply(samples, None, None, "", False, None)[0] is samples
    assert r.result(samples, v)["samples"].unbind()[1] is audio
    core = Head()
    model = SimpleNamespace(load_device="cpu", model=SimpleNamespace(diffusion_model=core))
    rebuilt = r.run_dit(model, v, audio, context)
    torch.testing.assert_close(rebuilt, .125 * v, atol=0, rtol=0)
    out = r.run_dit(model, rebuilt, audio, context, schedule(.8), seed=123)
    sigmas = (.8, 12 / 17, 12 / 23, 0.)
    torch.testing.assert_close(torch.tensor(core.sigmas), torch.tensor([1., *sigmas[:-1]]))
    noise = torch.randn(60, 96, generator=torch.Generator().manual_seed(123))
    x = .2 * rebuilt + .8 * unpatchify_video(noise, 3, 4, 5, c=24)
    for sigma, nxt in zip(sigmas, sigmas[1:]):
        velocity = x * .125
        clean = x + sigma * velocity
        smooth = F.avg_pool3d(rebuilt - clean, (1, 5, 5), 1, (0, 2, 2), count_include_pad=False)
        x = x + (sigma - nxt) * (velocity + (.35 / sigma) * smooth)
    torch.testing.assert_close(out, x, atol=0, rtol=0)
    print("PASS: disabled identity, original audio, one-step prediction and anchored Euler")
