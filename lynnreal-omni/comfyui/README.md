# Omni 2 · Native ComfyUI workflows

**English** · [简体中文](README_zh-CN.md)　|　[Weights and paths](WEIGHTS.md) · [All downloads](release/README.md) · [15-second racing film](examples/demo/race_base8_15s.mp4?raw=true)

**Generate from your agent**　Use [Flash Lite MCP](../agent_mcp_lite/FLASH.md) for 3- or 30-step image references and [Base 8 Lite MCP](../agent_mcp_lite/README.md) for first-frame and whitebox rendering.

For full model performance, use the [standard inference scripts](../README.md#quick-start) with the complete model bundles.

| Choose a version | Best for | Nodes, inputs and graphs | Graph only |
|---|---|---|---|
| **Base · 8 steps** | **Precise whitebox control and high fidelity** · First frame + whitebox, 4-second race with stereo sound | [Base 8 starter](release/Omni2_Base8_ComfyUI.zip?raw=true) | [Race JSON](release/Omni2_base8_race_workflow.zip?raw=true) |
| **Flash · 3 steps** | **Fast generation and fine detail** · Two images and synchronized stereo sound | [Flash starter](release/Omni2_Flash_ComfyUI.zip?raw=true) | [Creature JSON](release/Omni2_flash3_lite_workflow.zip?raw=true) |

## Copy this to your agent

```text
Follow https://github.com/LynnReal-AI/LynnReal/blob/main/lynnreal-omni/comfyui/AGENTS.md to install the ComfyUI workflows. Ask me to choose Base 8 or Flash 3, quote the extra download for optional enhancements and ask which to include. Check my GPU, install and run a short test.
```

## Base 8 · Tunnel chase

**Left · 3D whitebox**　|　**Right · Base 8 render**　·　15 seconds in sync

[![A tunnel chase shown side by side, with the whitebox on the left and Base 8 on the right](examples/demo/race_base8.webp)](examples/demo/race_base8_15s.mp4?raw=true)

**[Original 15-second MP4](examples/demo/race_base8_15s.mp4?raw=true)** · 1024 × 576 · 24 fps · 360 frames · Original footage without audio · [Showcase prompt](prompts/race_15s.txt)

**New renders include stereo sound by default.** [Listen to the 4-second MCP result](../agent_mcp_lite/release/race_mcp_4s.mp4?raw=true). To export a silent video, disconnect the audio input on **Create Video**.

The gunmetal paint, fixed wing and red light bar come from the [first frame](examples/input/race_first.png). The [whitebox video](examples/input/race_whitebox.mp4?raw=true) guides the road layout, framing and movement as the car leaves the tunnel. Only the video VAE encodes the whitebox. Qwen sees the still image and text. The VAE also encodes the still for appearance and first-frame placement.

- **4-second starter**　Open the [race graph](workflows/omni2_base8_race_4s.json) with the first frame, whitebox and [prompt](prompts/race_4s.txt) already connected. Keep 8 steps, Euler, simple, shifts 12/3 and seed 20261209. Click **Run** for 96 frames.
- **Full 15 seconds**　Keep the same first frame, save [`race_whitebox_15s.mp4`](https://huggingface.co/stdstu123/LynnReal-Omni-2-Base-8-ComfyUI/resolve/main/examples/input/race_whitebox_15s.mp4)（HF ❤0、下载 0，最近更新 7 分钟前） in `ComfyUI/input/` and open the [15-second graph](workflows/omni2_base8_race_15s.json). The film uses a separately timed 15-second guide.

### Optional 1080p reconstruction and second pass

Use **Output quality** in the upper left of the racing graph. Gold marks the one-step Refiner and purple marks the three-step second pass. Turning on the second pass enables reconstruction. Turning off reconstruction disables both.

| Refiner | Second pass | Steps | Racing output |
|---|---|---|---|
| Off | Off | 8 | 1024 × 576, default |
| On | Off | 8 + 1 | 1920 × 1080 reconstruction |
| On | On | 8 + 1 + 3 | 1920 × 1080 with added detail |

Both stages operate directly on the 16:9 draft latent and keep the first pass audio. Both switches default to off. [Prepare the optional weights](WEIGHTS.md#base-8-1080p) before enabling them.

[Compare the draft, Refiner and second pass on the same 4-second shot](https://huggingface.co/stdstu123/LynnReal-Omni-2-1080p-Refiner/resolve/main/examples/race_compare.mp4)（当时 HF ❤0、下载 0，最近更新 0 分钟前，2026-12-14 15:18 UTC+8 快照）

### Base 8 · Single RTX 4090

These measurements predate audio decoding. With the same 4-second graph the 48 GB run finished **1m 24s sooner**. All 96 decoded frames matched exactly. The longer runs cover the 15-second showcase and an earlier 12-second test.

| Memory profile | Clip | Submit to save | 8-step sampling | Peak process VRAM |
|---|---:|---:|---:|---:|
| **24 GiB¹** | 4 s | 9m 22s | 6m 10s | 21.15 GiB |
| **48 GB** | 4 s | 7m 58s | 6m 06s | 42.71 GiB |
| **24 GiB¹** | **15 s** | **33m 59s** | 30m 24s | **19.34 GiB** |
| **48 GB** | 12 s | 24m 51s | 22m 20s | 43.57 GiB |

[Download timings, VRAM peaks and frame hashes · CSV](release/base8_race_4090.csv)

¹ All runs used a 48 GB RTX 4090. The simulated 24 GiB profile reported 24 GiB to ComfyUI and capped PyTorch allocations at 22 GiB. The 48 GB profile used the physical capacity. NVML sampled the process every 0.1 s. The 12-second test used an earlier prompt.

**No additional accelerator plugins or inference engines were used.** The nodes use fixed-step AdaLN tables, Light VAE, adaptive tiling and full PyTorch attention. We welcome community work on [Tela](https://github.com/sfumato-ai/tela)（★1920，最近更新 34 分钟前） and other engines. Please share timings, peak VRAM and frame comparisons on the same 4-second graph.

## Flash 3 · Ultra-high-quality video with stereo sound in just 3 steps

Use two images to establish the creature, damaged platform and helicopter. Describe the camera in text and generate the picture and soundtrack together in three H3-based denoising steps.

[![Deep-sea creature · Watch with sound](examples/demo/flash3.gif)](examples/demo/deepsea_flash3_15s.mp4?raw=true)

[Deep-sea creature · 15-second original](examples/demo/deepsea_flash3_15s.mp4?raw=true) · 1792 × 768 · 24 fps · Stereo · [Prompt](prompts/deepsea.txt)

The Flash starter also includes the [Flash 30 graph](release/Omni2_flash30_lite_workflow.zip?raw=true). Switch the diffusion checkpoint with the graph and reuse the other files.

### Flash 3 / 30 · Optional one-step 1080p Refiner

Turn on **1080p Refiner** above the reference images. The gold group lights up. Flash 3 takes 4 steps in total and Flash 30 takes 31. The Refiner consumes the draft latent directly and keeps the original stereo audio. The default is off.

| Draft aspect ratio | Example draft | Refined output |
|---|---|---|
| 21:9 | 1792 × 768 | 2520 × 1080 |
| 16:9 | 1024 × 576 | 1920 × 1080 |

Use the [one-step Refiner and latent upsampler](WEIGHTS.md#base-8-1080p). Flash skips the Base 8 Lite checkpoint and second-pass files. Base 8 and Flash automatically prefetch Refiner weights when there is enough host RAM. Set `LYNNREAL_PREFETCH=0` before launch to disable read-ahead on busy shared storage.

## Installation

1. Extract the chosen starter into ComfyUI. Merge `custom_nodes`, `input` and `user`, preserving your existing workflows.
2. Install the matching [diffusion file, Qwen, Light VAE and audio VAE](WEIGHTS.md). Base 8 includes its distilled adapter.
3. Restart ComfyUI. Open `omni2_base8_race_4s` or `omni2_flash3_lite_reference` in the workflow panel. Click **Run** and look in `output/video/Omni2`.

**Check your GPU at install time.** Use the ComfyUI Python interpreter in its root directory. The check reports total and free VRAM for each visible GPU.

```bash
python custom_nodes/ComfyUI-LynnReal-Omni2-Native/check_gpu.py
```

Start with normal memory management. Above 24 GiB the node adapts projection sizes and runs attention in a single pass when space permits. At 24 GiB and below it uses up to 8,192 queries per tile. Both paths attend to every key. The agent reads the same report with `--json`.

### Flash · Make your own shot

| Picture 1 · Creature and platform | Picture 2 · Helicopter |
|---|---|
| ![Creature and damaged platform](examples/input/deepsea_Picture1_platform_destroyed.png) | ![Helicopter](examples/input/deepsea_Picture2_aircraft.png) |

Replace the two images and refer to them by number in the prompt. Describe camera motion in text. Set **Duration · seconds** to 5 for a shorter test. The example uses seed 777. Keep the matching step count, Euler, simple, denoise 1.0, video shift 12 and audio shift 3.

### Flash · RTX 4090 test

Single 48 GB RTX 4090, 1792 × 768, two reference images. Total time covers submission through saving. NVML sampled process memory about every 0.1 seconds.

| Model | Clip | Total | Sampling | Peak process VRAM |
|---|---:|---:|---:|---:|
| **Flash 3** | 5 s | 3m 15s | 1m 26s | 19.06 GiB |
| **Flash 3** | 15 s | **8m 42s** | 5m 57s | **17.94 GiB** |
| Flash 30 | 5 s | 16m 00s | 14m 58s | 15.75 GiB |
| Flash 30 | 15 s | 1h 03m 06s | 1h 00m 44s | 20.18 GiB |

All runs capped PyTorch allocations at 22 GiB. Both Flash 3 clips and the 5-second Flash 30 clip reported 24 GiB to the host. The 15-second Flash 30 run reserved 26 GiB and used the tables before deduplication. The released tables replay the same vectors exactly. Model caching and offloading affect time and memory.

Tested with Linux, Python 3.12, PyTorch 2.7.1 + CUDA 12.6 and host version 0.35.0 (`29dcf48d`). If you run out of memory on a 24 GiB card, retry with `--disable-dynamic-vram --disable-cuda-malloc --reserve-vram 2` with `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`. Allow system RAM for model offloading.

[API graphs](workflows/api) · [All downloads](release/README.md)

## TODO

- [x] Base 8 · First frame and whitebox rendering
- [ ] Base 30 · Native thirty-step workflow

If the workflows help you make a shot, consider giving the [project](../../) a **Star**.

*GitHub / HF · 2026-12-13 14:56 UTC+8 快照 · snapshot*
