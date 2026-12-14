"""Optional Base 8 and Flash enhancement on joint AV samples, before either VAE decode."""
import logging
from pathlib import Path
import time

import torch
import torch.nn.functional as F
import comfy.model_management as mm
import comfy.utils
import folder_paths
from comfy.nested_tensor import NestedTensor

from . import prefetch
from .lite import load_lite
from .whitebox import PackedNoise


def weight(filename):
    return Path(folder_paths.get_full_path_or_raise("diffusion_models", "omni2_1080p/" + filename))


def release(patcher):
    mm.unload_model_and_clones(patcher, unload_additional_models=False)
    mm.soft_empty_cache()


def encode(clip, text):
    try:
        tokens = clip.tokenize(text.strip(), minimax_ref_items=[])
        return clip.encode_from_tokens_scheduled(tokens)[0][0].cpu()
    finally:
        release(clip.patcher)


def run_dit(patcher, video, audio, context, sigmas=None, seed=0, step=None):
    """H3 returns the negative velocity. The repair head predicts the clean sample directly."""
    device = patcher.load_device
    try:
        workspace = max(3 * 2**30, video.shape[2] * video.shape[3] * video.shape[4] // 4 * 60000)
        started = time.monotonic()
        mm.load_models_gpu([patcher], memory_required=workspace)
        logging.info("Omni 2 %s load %.2fs", "second pass" if sigmas else "Refiner",
                     time.monotonic() - started)
        context = patcher.model.diffusion_model.preprocess_text_embeds(
            context.to(device, torch.bfloat16))
        audio = audio.to(device, torch.float32)
        video = video.to(device, torch.float32)
        bar = comfy.utils.ProgressBar(len(sigmas)-1 if sigmas else 1)

        def predict(x, sigma, index):
            mm.throw_exception_if_processing_interrupted()
            # Equal shifts collapse the unused audio clock into the video clock.
            # Masking pins every audio row to 1, matching the native [tv, 1] table.
            opts = dict(minimax_h3_sigma_shift_video=1., minimax_h3_sigma_shift_audio=1.)
            out = patcher.model.diffusion_model(
                [x, audio], x.new_tensor([1000 * sigma]), context, transformer_options=opts,
                audio_denoise_mask=audio.new_zeros((1, 1, 1)))
            bar.update(1)
            if step:
                step(index)
            return -out[0]

        if sigmas is None:
            video = predict(video, 1., 1)
        else:
            rebuilt = video
            # Text-only regeneration draws target rows first, with no reference prefix.
            noise = PackedNoise(seed).generate_noise({
                "samples": NestedTensor([video, audio]), "omni_condition_rows": 0
            }).unbind()[0].to(device)
            video = (1 - sigmas[0]) * rebuilt + sigmas[0] * noise
            for index, (sigma, nxt) in enumerate(zip(sigmas, sigmas[1:]), 1):
                velocity = predict(video, sigma, index)
                delta = rebuilt - (video + sigma * velocity)
                smooth = F.avg_pool3d(delta, (1, 5, 5), stride=1, padding=(0, 2, 2),
                                      count_include_pad=False)
                video = video + (sigma - nxt) * (velocity + (.35 / sigma) * smooth)
        if not torch.isfinite(video).all():
            raise FloatingPointError("Nonfinite 1080p result")
        return video.cpu()
    finally:
        # The two enhancement patchers are disposable. Comfy's normal CPU
        # offload would copy another 40 GB into RAM just before deletion.
        patcher.offload_device = torch.device("meta")
        release(patcher)


def result(samples, video):
    audio = samples["samples"].unbind()[1]
    return {"samples": NestedTensor([video, audio]), "omni_1080p": True}


@torch.inference_mode()
def reconstruct(samples, clip, prompt, model, step=None):
    from .upscale_core import lift_latent, repair_caption
    video, audio = samples["samples"].unbind()
    h, w = video.shape[-2:]
    if w * 9 == h * 16:
        target = (68, 120)
    elif w * 9 == h * 21:
        target = (68, 158)
    else:
        raise ValueError("Use a 16:9 or 21:9 draft for 1080p reconstruction")
    path = weight("omni2_refiner.safetensors")
    release(model)
    context = encode(clip, repair_caption(prompt.strip()))
    device = mm.get_torch_device()
    lifted = lift_latent(video.to(device, torch.float32), target, path.parent)
    mm.soft_empty_cache()
    prefetch.stop(path)
    rebuilt = run_dit(load_lite(path), lifted, torch.zeros_like(audio), context, step=step)
    return result(samples, rebuilt)


@torch.inference_mode()
def regenerate(samples, clip, prompt, seed, model, whitebox=True, step=None):
    from .upscale_core import schedule, white_regeneration_caption
    video, audio = samples["samples"].unbind()
    if not samples.get("omni_1080p") or video.shape[-2:] != (68, 120):
        raise ValueError("Enable the 1080p Refiner before the second pass")
    sidecar = weight("omni2_second.safetensors")
    text = white_regeneration_caption(prompt.strip()) if whitebox else prompt.strip()
    context = encode(clip, text)
    # Reopen the same mmap with independent tables and detail branches. Do not
    # mutate the cached 8-step patcher or carry the draft's reference patches.
    patcher = load_lite(model.omni_lite_path, second=sidecar, draft=model)
    output = run_dit(patcher, video, torch.zeros_like(audio) if whitebox else audio,
                     context, schedule(.8), seed, step)
    return result(samples, output)


class Toggle:
    CATEGORY = "LynnReal/Omni 2"
    FUNCTION = "select"
    RETURN_TYPES = ("BOOLEAN",)
    option = "enable_1080p"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {cls.option: ("BOOLEAN", {"default": False})}}

    @classmethod
    def VALIDATE_INPUTS(cls, enable_1080p=False):
        if enable_1080p:
            try:
                directory = weight("omni2_refiner.safetensors").parent
            except FileNotFoundError:
                return "Install diffusion_models/omni2_1080p/omni2_refiner.safetensors"
            for filename in ("provenance.json", "minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors"):
                if not (directory / filename).is_file():
                    return f"Missing 1080p file: {filename}"
        return True

    def select(self, **kwargs):
        return (kwargs[self.option],)


class SecondToggle(Toggle):
    option = "enable_second_pass"

    @classmethod
    def VALIDATE_INPUTS(cls, enable_second_pass=False):
        if enable_second_pass:
            try:
                weight("omni2_second.safetensors")
            except FileNotFoundError:
                return "Install diffusion_models/omni2_1080p/omni2_second.safetensors"
        return True


class Refiner:
    CATEGORY = Toggle.CATEGORY
    FUNCTION = "apply"
    RETURN_TYPES = ("LATENT",)

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"samples": ("LATENT",), "model": ("MODEL",), "clip": ("CLIP",),
                             "prompt": ("STRING", {"forceInput": True}),
                             "enabled": ("BOOLEAN", {"forceInput": True})}}

    def apply(self, samples, model, clip, prompt, enabled):
        return (reconstruct(samples, clip, prompt, model) if enabled else samples,)


class SecondPass(Refiner):
    @classmethod
    def INPUT_TYPES(cls):
        inputs = super().INPUT_TYPES()
        inputs["required"]["noise"] = ("NOISE",)
        return inputs

    def apply(self, samples, model, clip, prompt, enabled, noise):
        return (regenerate(samples, clip, prompt, noise.seed, model) if enabled else samples,)


class Crop1080:
    CATEGORY = Toggle.CATEGORY
    FUNCTION = "crop"
    RETURN_TYPES = ("IMAGE",)

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"images": ("IMAGE",), "enabled": ("BOOLEAN", {"forceInput": True})}}

    def crop(self, images, enabled):
        if not enabled:
            return (images,)
        width = {(1088, 1920): 1920, (1088, 2528): 2520}.get(tuple(images.shape[1:3]))
        if width is None:
            raise ValueError("Expected a 16:9 or 21:9 Refiner canvas")
        return (images[:, :1080, :width],)
