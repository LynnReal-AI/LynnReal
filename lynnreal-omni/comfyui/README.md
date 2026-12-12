# Omni 2 Flash 3 · Ultra-high-quality video and stereo sound in 3 steps

**English** · [简体中文](README_zh-CN.md)　|　[Download nodes and workflows](release/Omni2_Flash_ComfyUI.zip?raw=true) · [Download weights](WEIGHTS.md) · [Watch the 15-second video](examples/demo/deepsea_flash3_15s.mp4?raw=true)

**Start with Flash 3.** Run H3-based video and audio generation in just three denoising steps inside ComfyUI. Two still images establish the creature, the damaged platform and the helicopter. The prompt directs the camera as the creature surfaces and helicopters sweep through the smoke.

## Copy this to your agent

```text
Follow https://github.com/LynnReal-AI/LynnReal/blob/main/lynnreal-omni/comfyui/AGENTS.md to install Flash 3, download the weights and run the 5-second example.
```

[![Deep-sea creature · Watch the full clip with sound](examples/demo/flash3.gif)](examples/demo/deepsea_flash3_15s.mp4?raw=true)

**Deep-sea creature** · Excerpts from the Flash 3 output · [Full MP4 with audio](examples/demo/deepsea_flash3_15s.mp4?raw=true) · 1792 × 768 · 24 fps · 15 s · stereo · [Original prompt](prompts/deepsea.txt)

> [!IMPORTANT]
> **Coming soon · One-step 1080p Refiner.** Refine the first pass to 1080p in a single step.

## Choose a workflow

| Recommendation | Workflow JSON | Steps | Single diffusion file |
|---|---|---:|---:|
| 1 · **Flash 3** | [Two-image reference](release/Omni2_flash3_lite_workflow.zip?raw=true) | 3 | 20.00 GiB |
| 2 · **Flash 30** | [Two-image reference](release/Omni2_flash30_lite_workflow.zip?raw=true) | 30 | 23.78 GiB |

Both workflows use the same references, prompt, Qwen encoder and VAEs. Flash combines W8A8 projections with BF16 low-rank updates and fixed-step AdaLN tables. The Lite diffusion file includes all companion projections. Switch the workflow and diffusion checkpoint together.

If this helps you make a shot, please consider giving the [project](../../) a **Star**.

## Install

1. Extract the [starter ZIP](release/Omni2_Flash_ComfyUI.zip?raw=true) into your ComfyUI directory, merging `custom_nodes`, `input` and `user`. It includes both reference images and both workflows.
2. Follow the [weight guide](WEIGHTS.md) for Flash 3 and the three shared files. Reuse the identically named text encoder, Light VAE and audio VAE from 1.0 if available.
3. Restart ComfyUI. Open `omni2_flash3_lite_reference` in the workflow panel and click **Run**, or drag in the [workflow JSON](workflows/omni2_flash3_lite_reference.json). Look for the MP4 in `output/video/Omni2`.

### Make your own shot

| Picture 1 · Creature and platform | Picture 2 · Helicopter |
|---|---|
| ![Creature and damaged platform](examples/input/deepsea_Picture1_platform_destroyed.png) | ![Helicopter](examples/input/deepsea_Picture2_aircraft.png) |

Replace the two images and refer to them by number in the prompt. Describe camera motion in text. Set **Duration · seconds** to 5 for a shorter test. The example uses seed 777. Keep the matching step count, Euler, simple, denoise 1.0, video shift 12 and audio shift 3.

### RTX 4090 test

Single 48 GB RTX 4090, 1792 × 768, two reference images. Total time covers submission through saving. NVML sampled process memory about every 0.1 seconds.

| Model | Clip | Total | Sampling | Peak process VRAM |
|---|---:|---:|---:|---:|
| **Flash 3** | 5 s | 3m 15s | 1m 26s | 19.06 GiB |
| **Flash 3** | 15 s | **8m 42s** | 5m 57s | **17.94 GiB** |
| Flash 30 | 5 s | 16m 00s | 14m 58s | 15.75 GiB |
| Flash 30 | 15 s | 1h 03m 06s | 1h 00m 44s | 20.18 GiB |

All runs capped PyTorch allocations at 22 GiB. Both Flash 3 clips and the 5-second Flash 30 clip reported 24 GiB to the host. The 15-second Flash 30 run reserved 26 GiB and used the tables before deduplication. The released tables replay the same vectors exactly. Model caching and offloading affect time and memory.

Tested with Linux, Python 3.12, PyTorch 2.7.1 + CUDA 12.6 and host version 0.35.0 (`29dcf48d`). For a 24 GiB memory budget, try `--disable-dynamic-vram --disable-cuda-malloc --reserve-vram 2` with `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`. Allow system RAM for model offloading.

[API graphs](workflows/api) · [Whitebox, native script bridge and 1080p second pass](BRIDGE.md) · [All downloads](release/README.md)

## TODO

- [ ] Base 8 · Native eight-step distilled workflow
- [ ] Base 30 · Native thirty-step workflow
