"""Omni 2 whitebox with optional first frame. Only the VAE receives the structure video."""
import logging
import math

import torch
import torch.nn.functional as F
import node_helpers
from comfy.ldm.minimax.model import unpatchify_video, unpack_audio
from comfy.nested_tensor import NestedTensor
from comfy_extras.nodes_minimax_h3 import _empty_av_latent, temporal_shape


def source_indices(count, fps, frames):
    # Same nearest-slot hold/drop rule as resample_reference_frames.
    if not count or not math.isfinite(fps) or fps <= 0:
        raise ValueError("A valid structure video with a positive frame rate is required")
    slots = torch.floor(torch.arange(count + 1, dtype=torch.float64) * (24 / fps) + .5).long()
    if not int(slots[-1]):
        raise ValueError("No frames after conversion to 24 fps")
    grid = torch.arange(frames).clamp_max(int(slots[-1]) - 1)
    return torch.searchsorted(slots, grid, right=True) - 1


def aligned_frames(images, fps, width, height, frames):
    indexes = source_indices(len(images), fps, frames)
    pixels = torch.empty((frames, height, width, 3), dtype=torch.float32, device="cpu")
    for out, idx in zip(pixels.split(8), indexes.split(8)):
        x = images.index_select(0, idx.to(images.device))[..., :3].float().cpu()
        x = x.mul(255).round_().clamp_(0, 255)
        if x.shape[1:3] != (height, width):
            x = F.interpolate(x.movedim(-1, 1), size=(height, width), mode="bilinear",
                              align_corners=False, antialias=True).movedim(1,-1)
            x.round_().clamp_(0,255)
        out.copy_(x.div_(255))
    return pixels


class StructureFrames:
    CATEGORY = "LynnReal/Omni 2"
    RETURN_TYPES = ("IMAGE", "INT")
    RETURN_NAMES = ("pixels", "output_frames")
    FUNCTION = "prepare"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "video": ("VIDEO",),
            "width": ("INT", {"default":1024, "min":32, "max":4096, "step":32}),
            "height": ("INT", {"default":576, "min":32, "max":4096, "step":32}),
            "seconds": ("FLOAT", {"default":6., "min":.21, "max":15., "step":.25}),
        }}

    def prepare(self, video, width, height, seconds):
        parts = video.get_components()
        output = round(seconds * 24)
        aligned, _, _ = temporal_shape(output)
        fps = float(parts.frame_rate)
        # Stop at the chosen edit point before padding the latent grid.
        images = aligned_frames(parts.images, fps, width, height, output)
        if aligned > output:
            images = torch.cat([images, images[-1:].expand(aligned-output,-1,-1,-1)])
        logging.info("Omni 2 whitebox: %d frames at %.4g fps -> %d @24, padded to %d, %dx%d",
                     len(parts.images), fps, output, aligned, width, height)
        return images, output


class StructureCondition:
    CATEGORY = "LynnReal/Omni 2"
    RETURN_TYPES = ("CONDITIONING", "LATENT")
    RETURN_NAMES = ("positive", "empty_av")
    FUNCTION = "apply"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "structure": ("LATENT",), "clip": ("CLIP",),
            "prompt": ("STRING", {"forceInput":True}),
            "output_frames": ("INT", {"forceInput":True}),
        }}

    def apply(self, structure, clip, prompt, output_frames):
        z = structure["samples"]
        if z.ndim != 5 or z.shape[:2] != (1,24):
            raise ValueError("Use the H3 video VAE to encode one aligned structure clip")
        t, h, w = z.shape[2:]
        if t != temporal_shape(output_frames)[1] or h % 2 or w % 2:
            raise ValueError("Structure and target must share the complete 24 fps latent grid")
        latent, _ = _empty_av_latent(w*16, h*16, output_frames)
        # Corresponds to conditioning.prepare_entry(case='white-without-image').
        # Preserve the complete source text in the node. The CLI strips file whitespace.
        tokens = clip.tokenize(prompt.strip(), minimax_ref_items=[])
        cond = clip.encode_from_tokens_scheduled(tokens)
        ref = dict(kind="video", latent_t=t, latent_h=h, latent_w=w, ref_audio_t=0, latent=z)
        # H3 packs [text | structure | audio | video]. No reference soundtrack.
        cond = node_helpers.conditioning_set_values(cond, {"minimax_refs":[ref]})
        logging.info("Omni 2 white-without-image: text only (%d), VAE structure %d rows, "
                     "target audio %d rows, target video %d rows", cond[0][0].shape[1],
                     t*h*w//4, 2*latent["samples"].unbind()[1].shape[-1], t*h*w//4)
        return cond, latent


class PackedNoise:
    def __init__(self, seed):
        self.seed = seed

    def generate_noise(self, input_latent):
        video, audio = input_latent["samples"].unbind()
        _, c, t, h, w = video.shape
        generator = torch.Generator("cpu").manual_seed(self.seed)
        shape = (t*h*w//4,c*4)
        def draw(rows):
            return torch.randn(rows, generator=generator, device="cpu", dtype=torch.float32)
        # NativeTrajectory.reset draws the condition noise first. H3 regenerates
        # that same prefix from self.seed during the 0.999 structure augmentation.
        draw((input_latent.get("omni_condition_rows",shape[0]),shape[1]))
        v = unpatchify_video(draw(shape), t, h//2, w//2, c=c)
        a = unpack_audio(draw((audio.shape[-2]*audio.shape[-1],audio.shape[1])))
        return NestedTensor([v.contiguous(),a.contiguous()])


class StructureNoise:
    CATEGORY = "LynnReal/Omni 2"
    RETURN_TYPES = ("NOISE",)
    FUNCTION = "make"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required":{"noise_seed":("INT",{"default":20261209,"min":0,
                       "max":0xffffffffffffffff,"control_after_generate":True})}}

    def make(self, noise_seed):
        return (PackedNoise(noise_seed),)


def render_payload(payload):
    """Pack appearance, structure, target audio, first frame, target video in training order."""
    from copy import copy
    from comfy.ldm.minimax.model import patchify_video
    layout = copy(payload["layout"])
    spans = layout.segments
    if [s[2] for s in spans] != ["text","cond","ref_img","ref_img","audio","video"]:
        raise ValueError("Expected one first frame, one appearance image and one whitebox")
    layout.segments = []
    positions, images = [], []
    offset = 0
    for i in (0,2,3,4,1,5):
        start,stop,kind = spans[i]
        end = offset + stop-start
        positions.append(layout.position_ids[start:stop])
        layout.segments.append((offset,end,kind))
        if kind == "audio":
            layout.audio_pos = torch.arange(offset,end)
        elif kind != "text":
            images.append(torch.arange(offset,end))
        offset = end
    layout.img_pos = torch.cat(images)
    layout.position_ids = torch.cat(positions)
    # The project samples one uninterrupted Gaussian stream for all condition rows.
    # Give H3 a single patch buffer to avoid reseeding per reference.
    anchor, picture, white = payload["cond_video_latents"]
    rows = torch.cat([patchify_video(z) for z in (picture,white,anchor)])
    merged = unpatchify_video(rows,len(rows),1,1)
    return dict(payload,layout=layout,cond_video_latents=[merged])


def render_forward(executor,*args,minimax_payload=None,**kwargs):
    return executor(*args,minimax_payload=render_payload(minimax_payload),**kwargs)


def picture_canvases(image, width, height):
    from PIL import Image
    import numpy as np
    rgb = Image.fromarray(image[0,:,:,:3].mul(255).round().clamp(0,255).byte().cpu().numpy())
    w,h = rgb.size
    scale = 2048 / min(w,h)
    picture = rgb.resize((round(w*scale/32)*32,round(h*scale/32)*32),Image.Resampling.LANCZOS)
    scale = max(width/w,height/h)
    tw,th = max(width,round(w*scale)),max(height,round(h*scale))
    l,t = (tw-width)//2,(th-height)//2
    anchor = rgb.resize((tw,th),Image.Resampling.LANCZOS).crop((l,t,l+width,t+height))
    return tuple(torch.from_numpy(np.array(im))[None].float()/255 for im in (picture,anchor))


class FirstFrameStructure(StructureCondition):
    RETURN_TYPES = ("CONDITIONING","LATENT","MODEL")
    RETURN_NAMES = ("positive","empty_av","render_model")

    @classmethod
    def INPUT_TYPES(cls):
        inputs = super().INPUT_TYPES()
        inputs["required"].update(first_frame=("IMAGE",),vae=("VAE",),model=("MODEL",))
        return inputs

    def apply(self, structure, clip, prompt, output_frames, first_frame, vae, model):
        from comfy.patcher_extension import WrappersMP
        white = structure["samples"]
        _,c,t,h,w = white.shape
        if c!=24 or t!=temporal_shape(output_frames)[1] or h%2 or w%2:
            raise ValueError("Structure and target must use the same H3 latent grid")
        picture,anchor = picture_canvases(first_frame,w*16,h*16)
        z = vae.encode(picture)
        key = vae.encode(anchor)
        items = [{"type":"image","data":picture}]
        cond = clip.encode_from_tokens_scheduled(clip.tokenize(prompt.strip(), minimax_ref_items=items))
        refs = [dict(kind="image",latent_h=z.shape[3],latent_w=z.shape[4],latent=z),
                dict(kind="video",latent_t=t,latent_h=h,latent_w=w,ref_audio_t=0,latent=white)]
        cond = node_helpers.conditioning_set_values(cond,dict(minimax_refs=refs,
                    minimax_keyframes=[dict(resolved_frame_index=0,latent=key)]))
        latent, _ = _empty_av_latent(w*16,h*16,output_frames)
        count = sum(math.prod(x.shape[2:])//4 for x in (z,white,key))
        latent["omni_condition_rows"] = count
        target = model.clone()
        target.add_wrapper(WrappersMP.DIFFUSION_MODEL, render_forward)
        logging.info("Omni 2 white-with-image: Qwen text + 1 image (%d), VAE picture %s, "
                     "structure %s, first frame %s, condition rows %d",
                     cond[0][0].shape[1],tuple(z.shape),tuple(white.shape),tuple(key.shape),count)
        return cond,latent,target
