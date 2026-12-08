# LynnReal Drama Platform

**English** · [简体中文](README_zh-CN.md)

Organize images, audio, and video on an infinite browser canvas and use a local LynnReal-Omni 2 model to generate video with sound. The platform supports text-to-video, first-frame and paired-keyframe conditioning, image, video, and audio references, untextured mesh rendering, video editing, and ComfyUI workflow import. Individual clips run 4–15 seconds at 540p, 720p, 768p, or 1080p, with selectable aspect ratios and seeds.

<a id="本机部署"></a>

## Local setup

The platform runs on Linux, including Ubuntu on WSL 2 for Windows. Video inference requires an NVIDIA CUDA GPU with BF16 support, sufficient system memory, and SSD space. Place `drama-platform/` and the [Omni 2 inference source](../lynnreal-omni/README.md) under the same parent directory. Model weights can be downloaded after setup.

**Linux**

```bash
cd drama-platform
bash deploy.sh --check
bash deploy.sh
```

**Windows**

1. Install an NVIDIA driver that supports CUDA on WSL 2.
2. Double-click `drama-platform/deploy.cmd`. On first use, follow the Windows prompts to install Ubuntu and complete its initial sign-in, then run the launcher again.
3. Store large models on an SSD in the WSL Linux filesystem. From Ubuntu, use `bash deploy.sh --data-dir ./local-data` to choose the data directory.

The installer prepares Python, Node.js, FFmpeg, and the canvas dependencies, then opens [http://127.0.0.1:8765/](http://127.0.0.1:8765/). Data is stored by default in `drama-studio/` under the current user's application data directory. To use another port, pass `--port 8766` and open the corresponding address. The service, models, media, and outputs stay on your computer. Closing the launch terminal stops the service.

<a id="下载或导入模型"></a>

### Download or import models

1. In the canvas, open **Models** → **Download Models** and choose a bundle. The default repositories are under [stdstu123](https://huggingface.co/stdstu123). You can download from Hugging Face or a mirror. For a restricted repository, supply a Hugging Face token with the download request.
2. Place existing weights in the project's `models/` directory or the sibling `lynnreal-omni/` directory, keeping each component bundle intact. Open **Local Models** and rescan. To include another location, copy `config.example.json` to `config.json`, add a relative directory under `models.roots.video`, and run `bash deploy.sh --config config.json`.
3. Model discovery checks the release configuration, component indexes, and shards before preparing the matching local CUDA runtime. You can keep using the canvas during setup. Once the video service is ready, select **Import and Use** in the model panel and try a 4-second 540p text-to-video clip.

| Bundle | Weights and sampling | Contents |
| --- | --- | --- |
| [LynnReal-Omni-2-base](https://huggingface.co/stdstu123/LynnReal-Omni-2-base) | BF16, 30 steps | Complete components |
| [Lynnreal-Omni-2-flash](https://huggingface.co/stdstu123/Lynnreal-Omni-2-flash) | W8A8, 30 steps | Complete components |
| [Lynnreal-Omni-2-8-step-distil-lora](https://huggingface.co/stdstu123/Lynnreal-Omni-2-8-step-distil-lora) | BF16, 8 steps | Base dependency, LoRA, and exact projection data |

Downloads are pinned to repository revisions and checked against SHA-256 when LFS provides a checksum. Presets become downloadable once their repositories are published and accessible. Keeping all three bundles requires more than 200 GiB of SSD space. Adjust the download limit with `models.download_limit_gib`.

The Omni 2 runtime loads text conditioning, the DiT, and decoders in stages and chooses resident DiT blocks based on available GPU memory. RAM, VRAM, and latency depend on clip length, frame dimensions, references, and weights. On a GPU with limited VRAM, start with a short, low-resolution clip. See the [Omni 2 runtime guide](../lynnreal-omni/docs/runtime.md) for the reference environment. The data directory contains `video-setup.log` for initial runtime setup, `gateway.log` for the web service, and `worker.log` for generation jobs.

<a id="创作与-3d-渲染"></a>

### Creation and 3D rendering

To enable the Director model on the Create page, place the complete `qwen3.8-27B-Director-W4A4-W8A8` bundle in `models/` or the sibling `lynnreal-omni/` directory and use a local vLLM build that supports ModelOpt mixed precision. Run the following example from `drama-platform/`.

```bash
vllm serve ./models/qwen3.8-27B-Director-W4A4-W8A8 \
  --served-model-name qwen3.8-27B-Director-W4A4-W8A8 \
  --quantization modelopt_mixed --dtype bfloat16 --max-model-len 4096 \
  --host 127.0.0.1 --port 8000
```

Start the platform once the local model is serving on port 8000. The short-film Agent also requires a local story harness. Point `harness.root` to the directory containing `story_render.py` and set the corresponding `harness.director` configuration. 3D rendering uses local Qwen, Blender 4.5, and Base with the eight-step LoRA. It supports 4–120 seconds, built-in and custom styles, and Blender project downloads. Install Blender and put it on `PATH`, or set the executable through `code_video.blender`. The Create page shows which features are ready.

<a id="上游框架与本项目设计"></a>

## Upstream frameworks and project design

- **Infinite Canvas** provides the canvas, nodes, and media interactions. The upstream MIT license is retained. [GitHub](https://github.com/basketikun/infinite-canvas) · [License](vendor/canvas/LICENSE)
- **LynnReal-Omni, Diffusers, and SolarWM** provide H3 components and inference interfaces. The platform connects them to local model discovery, download verification, media references, and the generation queue. [LynnReal-Omni](https://github.com/LynnReal-AI/LynnReal-Omni) · [Diffusers](https://github.com/huggingface/diffusers) · [SolarWM](https://github.com/Junchao-cs/SolarWM)
- **ComfyUI** provides the workflow exchange format. The importer converts recognized H3 nodes, connections, and media references into canvas nodes. [GitHub](https://github.com/Comfy-Org/ComfyUI)
- **FastAPI, PyTorch, Accelerate, Triton, and SGLang** support the local service, model execution, weight offloading, and optional kernels. The platform also unifies video and audio references, checks scene and prop continuity shot by shot, and combines Blender geometry guides with DiT rendering. [FastAPI](https://github.com/fastapi/fastapi) · [PyTorch](https://github.com/pytorch/pytorch) · [Accelerate](https://github.com/huggingface/accelerate) · [Triton](https://github.com/triton-lang/triton) · [SGLang](https://github.com/sgl-project/sglang) · [Blender](https://github.com/blender/blender)
