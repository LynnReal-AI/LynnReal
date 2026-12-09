"""Native-runtime nodes. No weights, credentials, or machine-specific paths are shipped."""
import json
import os
from pathlib import Path
import subprocess
import shutil
import signal
import sys
import time
import uuid

import folder_paths
import comfy.model_management as mm
from comfy.utils import ProgressBar

BASE = "LynnReal-Omni-2-base"
DISTILL = "Lynnreal-Omni-2-8-step-distil-lora"
MODELS = {"Base 30": BASE, "Base 8 (LoRA)": DISTILL,
          "Flash 30": "Lynnreal-Omni-2-flash", "Flash 3": "Lynnreal-Omni-2-flash-3-step-distil"}
TASKS = ["ref2v", "t2v", "ti2v", "ref-image", "ref-video", "audio-ref", "mixed",
         "body-pose", "hand-pose", "white-with-image", "white-without-image", "video-edit", "image-edit"]
KINDS = ["image", "video", "audio", "aligned-video", "structure"]


def media_path(value):
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = Path(folder_paths.get_input_directory()) / path
    if not path.is_file():
        raise ValueError(f"Media not found: {path}. Upload/copy it into ComfyUI/input first.")
    return path.resolve()


def new_output(prefix):
    root = Path(folder_paths.get_output_directory()) / "lynnreal_omni2"
    root.mkdir(parents=True, exist_ok=True)
    return root / f"{prefix}_{uuid.uuid4().hex[:12]}.mp4"


def execute(runtime, command, output):
    """Keep native imports isolated and cancel the child when ComfyUI is interrupted."""
    mm.unload_all_models()
    mm.soft_empty_cache()
    env = os.environ.copy()
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1",
               TOKENIZERS_PARALLELISM="false", OMP_NUM_THREADS="4", MALLOC_ARENA_MAX="2",
               CUDA_MODULE_LOADING="LAZY", PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True",
               CUBLAS_WORKSPACE_CONFIG=":4096:8", NCCL_CUMEM_ENABLE="1")
    env["CUDA_VISIBLE_DEVICES"] = runtime["device"]
    logfile = output.with_suffix(".log")
    progress = ProgressBar(1)
    with logfile.open("w") as log, logfile.open("r") as reader:
        child = subprocess.Popen([runtime["python"], "-u", *map(str, command)],
                                 cwd=runtime["root"], env=env, stdout=log, stderr=subprocess.STDOUT,
                                 start_new_session=True)
        try:
            pending = ""
            while child.poll() is None:
                mm.throw_exception_if_processing_interrupted()
                pending += reader.read()
                lines = pending.split("\n")
                pending = lines.pop()
                for line in lines:
                    if line.startswith('{"event": "denoise"'):
                        event = json.loads(line)
                        progress.update_absolute(event["completed_forwards"], event["total_forwards"])
                time.sleep(.2)
        except BaseException:
            os.killpg(child.pid, signal.SIGTERM)
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()
            raise
    if child.returncode:
        tail = logfile.read_text(errors="replace")[-5000:]
        raise RuntimeError(f"Omni 2 exited {child.returncode}; log: {logfile}\n{tail}")
    if not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError(f"Sampler produced no video; see {logfile}")
    receipt = output.with_suffix(".sampling.json")
    return {"ui": {"videos": [{"filename": output.name, "subfolder": "lynnreal_omni2", "type": "output"}]},
            "result": (str(output), str(receipt) if receipt.exists() else "")}


class Runtime:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "source_root": ("STRING", {"default": os.environ.get("LYNNREAL_OMNI_ROOT", "")}),
            "weights_root": ("STRING", {"default": os.environ.get("LYNNREAL_OMNI_WEIGHTS", "")}),
            "python": ("STRING", {"default": os.environ.get("LYNNREAL_PYTHON", sys.executable)}),
            "device": ("STRING", {"default": "0"}),
            "resident_blocks": ("INT", {"default": -1, "min": -1, "max": 50})}}
    RETURN_TYPES = ("LYNNREAL_RUNTIME",)
    FUNCTION = "configure"
    CATEGORY = "LynnReal/Omni 2"

    def configure(self, source_root, weights_root, python, device, resident_blocks):
        root = Path(source_root).expanduser().resolve() if source_root else Path(__file__).resolve().parents[3]
        if not (root / "script/sample/run.py").is_file():
            raise ValueError("source_root must point to the repository's lynnreal-omni directory")
        if not weights_root:
            raise ValueError("Set weights_root to the parent of the downloaded model bundles")
        weights = Path(weights_root).expanduser().resolve(strict=True)
        interpreter = Path(shutil.which(python) or python).expanduser().resolve(strict=True)
        if not os.access(interpreter, os.X_OK):
            raise ValueError("python must be an executable interpreter")
        if not device.strip() or "," in device:
            raise ValueError("Select exactly one CUDA device (index or GPU UUID)")
        return ({"root": root, "weights": weights, "python": str(interpreter),
                 "device": device, "resident_blocks": resident_blocks},)


class Reference:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"kind": (KINDS,), "file": ("STRING", {"default": "reference.png"})},
                "optional": {"previous": ("LYNNREAL_REFERENCES",)}}
    RETURN_TYPES = ("LYNNREAL_REFERENCES",)
    FUNCTION = "append"
    CATEGORY = "LynnReal/Omni 2"

    def append(self, kind, file, previous=None):
        return (list(previous or []) + [{"kind": kind, "path": str(media_path(file))}],)

    @classmethod
    def IS_CHANGED(cls, kind, file, previous=None):
        p = media_path(file)
        return (str(p), p.stat().st_mtime_ns, p.stat().st_size)


def generation_command(runtime, variant, task, prompt_file, frames, width, height, seed, rewrite, references, output):
    bundle = runtime["weights"] / MODELS[variant]
    config = json.loads((bundle / "omni2_config.json").read_text())
    expected = {"Base 30": ("standard", 30), "Base 8 (LoRA)": ("standard", 8),
                "Flash 30": ("flash", 30), "Flash 3": ("flash", 3)}[variant]
    if (config["backend"], config["steps"]) != expected:
        raise ValueError(f"Wrong model recipe for {variant}: {bundle}")
    command = [runtime["root"] / "script/sample/run.py", "--task", task,
               "--weights", bundle, "--prompt-file", prompt_file, "--frames", frames,
               "--width", width, "--height", height, "--seed", seed, "--output", output,
               "--prompt-rewrite" if rewrite else "--no-prompt-rewrite"]
    if variant == "Base 8 (LoRA)":
        command += ["--exact-projections"]
    if runtime["resident_blocks"] >= 0:
        command += ["--resident-blocks", runtime["resident_blocks"]]
    for ref in references or []:
        command += ["--ref", f"{ref['kind']}:{ref['path']}"]
    return command


class Generate:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"runtime": ("LYNNREAL_RUNTIME",), "variant": (list(MODELS),),
            "task": (TASKS,), "prompt": ("STRING", {"multiline": True, "default": ""}),
            "frames": ("INT", {"default": 120, "min": 1, "max": 100000}),
            "width": ("INT", {"default": 1344, "min": 32, "max": 4096, "step": 32}),
            "height": ("INT", {"default": 768, "min": 32, "max": 4096, "step": 32}),
            "seed": ("INT", {"default": 0, "min": 0, "max": 0x7fffffffffffffff}),
            "rewrite_prompt": ("BOOLEAN", {"default": True})},
            "optional": {"references": ("LYNNREAL_REFERENCES",)}}
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("video_path", "sampling_receipt")
    FUNCTION = "generate"
    CATEGORY = "LynnReal/Omni 2"
    OUTPUT_NODE = True

    def generate(self, runtime, variant, task, prompt, frames, width, height, seed, rewrite_prompt, references=None):
        if not prompt.strip():
            raise ValueError("Provide a prompt describing subjects, action order, camera and sound")
        if task not in TASKS:
            raise ValueError(f"Unknown task {task}")
        output = new_output("generate")
        prompt_file = output.with_suffix(".prompt.txt")
        prompt_file.write_text(prompt, encoding="utf-8")
        command = generation_command(runtime, variant, task, prompt_file, frames, width, height,
                                     seed, rewrite_prompt, references, output)
        return execute(runtime, command, output)


class Restore:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"runtime": ("LYNNREAL_RUNTIME",),
            "video_path": ("STRING", {"default": "first_pass.mp4"}),
            "detail_lora_dir": ("STRING", {"default": ""}),
            "scene": ("STRING", {"multiline": True, "default": ""}),
            "deblur": ("BOOLEAN", {"default": True}), "deartifact": ("BOOLEAN", {"default": True}),
            "denoise": ("BOOLEAN", {"default": False}), "super_resolution": ("BOOLEAN", {"default": True}),
            "cuts": ("STRING", {"default": ""}),
            "seed": ("INT", {"default": 9182, "min": 0, "max": 0x7fffffffffffffff}),
            "reference_steps": ([8, 4],),
            "detail_scale": ("FLOAT", {"default": 1., "min": 0., "max": 2., "step": .05})}}
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("video_path", "sampling_receipt")
    FUNCTION = "restore"
    CATEGORY = "LynnReal/Omni 2"
    OUTPUT_NODE = True

    def restore(self, runtime, video_path, detail_lora_dir, scene, deblur, deartifact, denoise,
                super_resolution, cuts, seed, reference_steps, detail_scale):
        if runtime["resident_blocks"] == 0:
            raise ValueError("The native repair entry requires resident_blocks=-1 (automatic) or at least 1")
        tasks = [name for name, enabled in [("deblur", deblur), ("deartifact", deartifact),
                 ("denoise", denoise), ("super-resolution", super_resolution)] if enabled]
        if not tasks:
            raise ValueError("Enable at least one restoration operation")
        output = new_output("restore1080p")
        command = [runtime["root"] / "comfyui/repair/restore_1080p.py", "--input", media_path(video_path),
                   "--output", output, "--release", runtime["weights"], "--seed", seed,
                   "--reference-steps", reference_steps, "--detail-scale", detail_scale, "--cuts", cuts]
        if detail_scale:
            if not detail_lora_dir.strip():
                raise ValueError("Set detail_lora_dir to the published 1080p detail LoRA directory")
            command += ["--detail-dir", Path(detail_lora_dir).expanduser().resolve(strict=True)]
        for task in tasks:
            command += ["--task", task]
        if scene.strip():
            path = output.with_suffix(".prompt.txt")
            path.write_text(scene, encoding="utf-8")
            command += ["--scene-file", path]
        if runtime["resident_blocks"] >= 1:
            command += ["--resident-blocks", runtime["resident_blocks"]]
        return execute(runtime, command, output)

    @classmethod
    def IS_CHANGED(cls, video_path, **kwargs):
        path = media_path(video_path)
        return (str(path), path.stat().st_mtime_ns, path.stat().st_size)


NODE_CLASS_MAPPINGS = {"LynnRealOmni2Runtime": Runtime, "LynnRealOmni2Reference": Reference,
                       "LynnRealOmni2Generate": Generate, "LynnRealOmni2Restore1080p": Restore}
NODE_DISPLAY_NAME_MAPPINGS = {"LynnRealOmni2Runtime": "Omni 2 · Native runtime",
                            "LynnRealOmni2Reference": "Omni 2 · Add reference",
                            "LynnRealOmni2Generate": "Omni 2 · Generate video + audio",
                            "LynnRealOmni2Restore1080p": "Omni 2 · 1080p second pass"}
