"""In-process H3 inference. No HTTP listener, UI, workflow parser or extension discovery."""

import importlib.util
import subprocess
import sys
import time
import wave
from pathlib import Path

from variants import STEPS, variant

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "comfyui/custom_nodes/ComfyUI-LynnReal-Omni2-Native"
QWEN = "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors"
VAE = "lynnreal_omni_light_vae_fp16.safetensors"
AUDIO = "minimax_h3_audio_vae_fp32.safetensors"


def initialize(cfg):
    sys.path.insert(0, cfg["engine"])
    sys.argv = [
        variant(cfg) + "-lite",
        "--base-directory",
        cfg["home"],
        "--disable-auto-launch",
        "--disable-api-nodes",
        "--disable-dynamic-vram",
        "--disable-cuda-malloc",
        "--reserve-vram",
        str(cfg.get("reserve_gib", 2)),
    ]
    import comfy.options

    comfy.options.enable_args_parsing()
    import comfy.model_management
    import comfy.ops
    import folder_paths
    import nodes  # noqa: F401 - initialize the built-in node module

    for group in ("diffusion_models", "text_encoders", "vae"):
        folder_paths.add_model_folder_path(
            group, str(Path(cfg["weights"]) / group), is_default=True
        )
    folder_paths.set_input_directory(cfg["input"])
    spec = importlib.util.spec_from_file_location("lynn_lite_nodes", PACK / "__init__.py")
    package = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = package
    spec.loader.exec_module(package)
    return package


def mux(folder, images, audio):
    import numpy as np

    height, width = images.shape[1:3]
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{width}x{height}",
        "-r",
        "24",
        "-i",
        "-",
    ]
    wav = folder / "audio.wav"
    if audio is not None:
        samples = audio["waveform"][0].detach().cpu().float().numpy()
        with wave.open(str(wav), "wb") as f:
            f.setparams((samples.shape[0], 2, int(audio["sample_rate"]), 0, "NONE", ""))
            f.writeframes((np.clip(samples.T, -1, 1) * 32767).astype("<i2").tobytes())
        cmd += ["-i", str(wav), "-c:a", "aac", "-b:a", "192k"]
    temp = folder / "pending.mp4"
    cmd += [
        "-c:v",
        "libx264",
        "-threads",
        "4",
        "-pix_fmt",
        "yuv420p",
        "-crf",
        "18",
        "-movflags",
        "+faststart",
        str(temp),
    ]
    try:
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
            with encoder.stdin as stream:
                for frame in images:
                    pixels = frame.detach().float().cpu().numpy().clip(0, 1)
                    stream.write((pixels * 255).round().astype("uint8").tobytes())
            if encoder.wait():
                raise RuntimeError("FFmpeg encoding failed")
        temp.replace(folder / "video.mp4")
    finally:
        wav.unlink(missing_ok=True)


class LiteEngine:
    def __init__(self, cfg):
        self.variant = variant(cfg)
        self.pack = initialize(cfg)
        import torch

        self.torch = torch
        self.cached = {}

    def get(self, key, load):
        if key not in self.cached:
            self.cached[key] = load()[0]
        return self.cached[key]

    def render(self, folder, r, update):
        import comfy.model_management as mm
        import comfy.utils
        import nodes
        from comfy_extras import nodes_custom_sampler as sampler
        from comfy_extras import nodes_minimax_h3 as h3
        from comfy_extras.nodes_audio import VAEDecodeAudio
        from comfy_extras.nodes_video import InputImpl
        from lynn_lite_nodes.lite import LightVAELoader, LiteLoader
        from lynn_lite_nodes.whitebox import (
            FirstFrameStructure,
            PackedNoise,
            StructureCondition,
            StructureFrames,
        )

        torch = self.torch
        mm.interrupt_current_processing(False)
        torch.cuda.reset_peak_memory_stats()
        before = set(self.cached)
        started = time.monotonic()
        frames, w, h = r["frames"], r["width"], r["height"]
        prompt = (folder / "effective.txt").read_text(encoding="utf8").strip()

        def checkpoint(**changes):
            if (folder / "cancel").exists():
                raise mm.InterruptProcessingException()
            update(**changes)

        def image(name):
            return nodes.LoadImage().load_image(name)[0]

        count_steps = STEPS[self.variant]
        steps = []

        def progress(value, total, *args, **kwargs):
            if total == count_steps:
                steps.append(value)
                checkpoint(stage="sampling", completed_steps=value)

        with torch.inference_mode():
            checkpoint(stage="loading")
            model = self.get(
                "diffusion", lambda: LiteLoader().load(f"omni2_{self.variant}_lite.safetensors")
            )
            draft_model = model
            if r.get("enable_1080p"):
                from lynn_lite_nodes import prefetch
                from lynn_lite_nodes.refiner import weight
                prefetch.start(weight("omni2_refiner.safetensors"), (folder / "cancel").exists)
            if self.variant.startswith("flash"):
                model = self.pack.FlashCompression().apply(model, 2, 28, 2)[0]
            clip = self.get(
                "text", lambda: nodes.CLIPLoader().load_clip(QWEN, "minimax", "default")
            )
            vae = self.get("vae", lambda: LightVAELoader().load(VAE))
            checkpoint(stage="encoding")
            first = image(r["first_frame"]) if r["first_frame"] else None
            if r["whitebox"]:
                video = InputImpl.VideoFromFile(r["whitebox"])
                pixels, count = StructureFrames().prepare(video, w, h, frames / 24)
                structure = nodes.VAEEncode().encode(vae, pixels)[0]
                del pixels, video
                if first is None:
                    positive, latent = StructureCondition().apply(structure, clip, prompt, count)
                else:
                    positive, latent, model = FirstFrameStructure().apply(
                        structure, clip, prompt, count, first, vae, model
                    )
                noise = PackedNoise(r["seed"])
            else:
                length = frames + (5 - frames) % 17
                if r["image_refs"]:
                    refs = {f"ref_image_{i}": image(name) for i, name in enumerate(r["image_refs"])}
                    positive, latent = h3.MiniMaxH3ReferenceToVideo.execute(
                        clip, prompt, w, h, length, ref_image_size="max", vae=vae, ref_images=refs
                    ).result
                else:
                    positive, latent = h3.MiniMaxH3ImageToVideo.execute(
                        clip, vae, prompt, w, h, length, first_frame=first
                    ).result
                noise = sampler.RandomNoise.execute(r["seed"])[0]
            shifted = h3.MiniMaxH3SigmaShift.execute(model, 12.0, 3.0)[0]
            guider = sampler.BasicGuider.execute(shifted, positive)[0]
            euler = sampler.KSamplerSelect.execute("euler")[0]
            sigmas = sampler.BasicScheduler.execute(shifted, "simple", count_steps, 1.0)[0]
            checkpoint(stage="sampling", completed_steps=0)
            begin = time.monotonic()
            comfy.utils.set_progress_bar_global_hook(progress)
            try:
                samples = sampler.SamplerCustomAdvanced.execute(
                    noise, guider, euler, sigmas, latent
                )[0]
                torch.cuda.synchronize()
            finally:
                comfy.utils.set_progress_bar_global_hook(None)
            end = time.monotonic()
            if steps != list(range(1, count_steps + 1)):
                raise RuntimeError(f"Unexpected sampler steps: {steps}")
            enhanced = r.get("enable_1080p", False)
            total_steps = len(steps)
            timings = {}
            if enhanced:
                from lynn_lite_nodes.refiner import Crop1080, reconstruct, regenerate

                checkpoint(stage="refiner")
                samples = reconstruct(
                    samples, clip, prompt, draft_model,
                    step=lambda i: checkpoint(completed_steps=count_steps + i),
                )
                total_steps += 1
                timings["refiner_s"] = round(time.monotonic() - end, 2)
                if r["enable_second_pass"]:
                    checkpoint(stage="second_pass")
                    second_start = time.monotonic()
                    samples = regenerate(
                        samples, clip, prompt, r["seed"], draft_model, whitebox=bool(r["whitebox"]),
                        step=lambda i: checkpoint(completed_steps=count_steps + 1 + i),
                    )
                    total_steps += 3
                    timings["second_pass_s"] = round(time.monotonic() - second_start, 2)
            decode_start = time.monotonic()
            checkpoint(stage="decoding")
            images = nodes.VAEDecode().decode(vae, samples)[0]
            if enhanced:
                images = Crop1080().crop(images, True)[0]
            audio = None
            if r.get("generate_audio", True):
                decoder = self.get("audio", lambda: nodes.VAELoader().load_vae(AUDIO))
                audio = VAEDecodeAudio.execute(decoder, samples)[0]
                images, audio = self.pack.TrimAV().trim(images, audio, frames / 24)
            checkpoint(stage="saving")
            mux(folder, images[:frames], audio)
            return {
                "steps": total_steps,
                **timings,
                "shifts": [12, 3],
                "sampler": "euler",
                "scheduler": "simple",
                "reused": sorted(before),
                "loaded": sorted(set(self.cached) - before),
                "prep_s": round(begin - started, 2),
                "sampling_s": round(end - begin, 2),
                "decode_save_s": round(time.monotonic() - decode_start, 2),
                "peak_torch_gib": round(torch.cuda.max_memory_allocated() / 2**30, 2),
            }
