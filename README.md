<h1 align="center">LynnReal</h1>

<p align="center"><strong>Controllable audiovisual generation, world interaction, and local video creation</strong></p>

LynnReal is an open-source project for multimodal video generation and interaction. It includes the [LynnReal-Omni 2](lynnreal-omni/README.md) and [LynnReal-Hand](lynnreal-hand/README.md) model families, plus [Drama Platform](drama-platform/README.md) for local filmmaking.

**LynnReal-Omni 2** generates up to 15 seconds of 1080p video and audio together. It supports multimodal references, [pose control](lynnreal-omni/README.md#tasks), whitebox rendering, [streaming generation](lynnreal-omni/README.md#streaming-generation), and video editing. Flash generates high-quality video with sound in just **3 inference steps**.

<p align="center">
  Run Omni locally with <a href="#get-started">MCP</a> or <a href="lynnreal-omni/comfyui/README.md">ComfyUI</a>. Ask your agent to follow <a href="AGENTS.md"><strong>AGENTS.md</strong></a> for installation.
</p>

<p align="center">
  <a href="README_zh-CN.md">简体中文</a> ·
  <a href="#demo">Demo</a> ·
  <a href="#models-and-weights">Models</a> ·
  <a href="#evaluation-and-reproduction">Results</a> ·
  <a href="#papers-and-citations">Papers</a>
</p>

<a id="demo"></a><a id="演示"></a><a id="lynnreal-omni-2"></a>

![LynnReal Omni 2 · Video and audio generation with Standard, Flash and 1080p workflows](lynnreal-omni/docs/assets/readme-banner.svg)

[![Tunnel chase with the 3D whitebox on the left and the Base 8 render on the right](lynnreal-omni/comfyui/examples/demo/race_base8.webp)](lynnreal-omni/comfyui/examples/demo/race_base8_15s.mp4?raw=true)

<p align="center">
  <strong>Whitebox (left) → Base 8 (right)</strong> · <a href="lynnreal-omni/comfyui/README.md#base-8--tunnel-chase">15 s workflow</a>
</p>

https://github.com/user-attachments/assets/c0742908-d1b8-4c47-9a5c-a5bfc47fdd4c

<p align="center"><a href="lynnreal-omni/lynnreal-omni-2-demo.mp4">Download full demo</a> &nbsp;·&nbsp; 1080p &nbsp;·&nbsp; 3 min 46 sec</p>

## Get started

> [!IMPORTANT]
> Send this to Codex. The [installation guide](AGENTS.md) asks you to pick a version first, with Base 8 recommended, then offers optional downloads such as the 1080p Refiner.
>
> ```text
> Install LynnReal Omni 2 for me.
> ```
>
> **[Base 8 Lite MCP](lynnreal-omni/agent_mcp_lite/README.md)** · Combine a first frame with a whitebox. [Download the starter](lynnreal-omni/agent_mcp_lite/release/LynnReal-Base8-Lite-MCP.zip?raw=true) · [Copy the install prompt](lynnreal-omni/agent_mcp_lite/README.md#copy-this-to-your-agent) · [Watch the 4-second race](lynnreal-omni/agent_mcp_lite/release/race_mcp_4s.mp4?raw=true)
>
> **[Flash Lite MCP](lynnreal-omni/agent_mcp_lite/FLASH.md) for stereo video generation from your agent**
>
> **[Download Flash 3 / 30](lynnreal-omni/agent_mcp_lite/release/LynnReal-Flash-Lite-MCP.zip?raw=true)** · [Copy the install prompt](lynnreal-omni/agent_mcp_lite/FLASH.md#copy-this-to-your-agent) · Start with 3 steps from text, a first frame or multiple images. [Deep-sea reference test](lynnreal-omni/agent_mcp_lite/FLASH.md#deep-sea-reference-test)
>
> For full model performance, use the [standard inference scripts](lynnreal-omni/README.md#quick-start) with the complete model bundles.

**[Native ComfyUI workflows](lynnreal-omni/comfyui/README.md)** · [Base 8 · High-fidelity whitebox rendering](lynnreal-omni/comfyui/examples/demo/race_base8_15s.mp4?raw=true) · [Flash 3 · Fast, detailed video with stereo sound](lynnreal-omni/comfyui/examples/demo/deepsea_flash3_15s.mp4?raw=true) · [Get the starters](lynnreal-omni/comfyui/release/README.md) · [One-step 1080p refinement and the Base 8 second pass](lynnreal-omni/comfyui/WEIGHTS.md#base-8-1080p) are available in ComfyUI and MCP.

[Copy the ComfyUI install prompt](lynnreal-omni/comfyui/README.md#copy-this-to-your-agent)

[Local deployment](#generate-video-in-your-browser) · [CLI commands](#quick-start) · [Hand interaction examples](#lynnreal-hand)

### Controllable audiovisual generation, hand–object interaction, and local video creation

LynnReal provides two video models and a local creation workspace. Omni 2 generates video with sound from text and reference media and supports pose control, mesh rendering, and video editing. Hand uses hand motion and camera trajectories to control interactions. Drama Platform brings Omni 2 into a browser canvas that keeps media, storyboards, and generated clips in one project.

**Omni 2 supports 1080p streaming clips up to 15 seconds** for text-to-video (T2V), single-image TI2V, mixed references, body and hand pose, and mesh rendering. [15-second 1080p sampling commands](lynnreal-omni/README.md#15-second-1080p-streaming)

| What you want to do | Project | Start here |
| --- | --- | --- |
| Generate video with sound, control a shot with an image, motion guide, or untextured mesh, or edit an existing clip | **LynnReal-Omni 2** | [Model guide](lynnreal-omni/README.md) · [Inference options](lynnreal-omni/docs/inference.md) |
| Direct how hands grasp, place, or manipulate objects and control the camera | **LynnReal-Hand** | [Model guide](lynnreal-hand/README.md) · [Seven input and output examples](lynnreal-hand/examples/README.md) |
| Import media and generate shots on a local canvas, or make a short film with the Agent and Blender | **Drama Platform** | [Local setup](drama-platform/README.md#local-setup) · [Creation and 3D rendering](drama-platform/README.md#creation-and-3d-rendering) |

## LynnReal-Hand

![Hand–object interaction examples from LynnReal-Hand](lynnreal-hand/assets/teaser-v2.jpg)

https://github.com/user-attachments/assets/3df7244c-e001-490f-8743-9b556942767b

Each example includes the first frame, prompt, hand-motion video, camera poses, and results from both model variants. The same inputs can be used to reproduce the results.

| Example | Input record | Base | Fast |
| --- | --- | --- | --- |
| Grasping and placing a bottle | [Inputs](lynnreal-hand/examples/01/example.json) | [Video](lynnreal-hand/examples/01/base.mp4) | [Video](lynnreal-hand/examples/01/fast.mp4) |
| Pet interaction | [Inputs](lynnreal-hand/examples/05/example.json) | [Video](lynnreal-hand/examples/05/base.mp4) | [Video](lynnreal-hand/examples/05/fast.mp4) |
| Clay modeling | [Inputs](lynnreal-hand/examples/06/example.json) | [Video](lynnreal-hand/examples/06/base.mp4) | [Video](lynnreal-hand/examples/06/fast.mp4) |

[Model guide](lynnreal-hand/README.md) · [Full demo](lynnreal-hand/assets/demo.mp4) · [All seven examples](lynnreal-hand/examples/README.md)

<a id="模型与权重"></a>

## Models and weights

### Omni 2

Omni 2 generates video and a stereo soundtrack in the same sampling run. Depending on the task, inputs can include the first and last frames, a character appearance, reference audio, motion, or scene geometry. Streaming reuses overlapping states between adjacent windows. The 1080p workflow reconstructs and regenerates an existing draft. [Reference inputs and prompting](lynnreal-omni/docs/inference.md)

| Model | Sampling | Use | Weights |
| --- | --- | --- | --- |
| **Standard Base** | BF16 · 30 steps | Standard DiT and base model for the eight-step LoRA and 1080p regeneration | [Hugging Face](https://huggingface.co/stdstu123/LynnReal-Omni-2-base) |
| **Standard Eight-Step LoRA** | BF16 · 8 steps | Runs with the sibling Base bundle and includes projection data for reproduction | [Hugging Face](https://huggingface.co/stdstu123/Lynnreal-Omni-2-8-step-distil-lora) |
| **Flash** | W8A8 · 30 steps | Low-precision inference with dedicated Flash weights | [Hugging Face](https://huggingface.co/stdstu123/Lynnreal-Omni-2-flash) |
| **Flash Three-Step Distilled** | W8A8 · 3 steps | Fewer denoising steps for faster iteration | [Hugging Face](https://huggingface.co/stdstu123/Lynnreal-Omni-2-flash-3-step-distil) |
| **1080p Regenerate** | 1 reconstruction step + 3 regeneration steps by default | Regenerates a standard-model draft at 1080p and carries over its audio | [Hugging Face](https://huggingface.co/stdstu123/Lynnreal-Omni-2-upscale-Regenerate) |
| **Director** | Mixed NVFP4 and FP8 | Shot planning, visual review, and generation prompts | [Hugging Face](https://huggingface.co/stdstu123/qwen3.8-27B-Director-W4A4-W8A8) |

Drama Platform lists the Base, eight-step LoRA, and Flash repositories in its download panel and can also discover complete local model bundles. [Download or import models](drama-platform/README.md#download-or-import-models)

### Hand

Hand uses an initial image and text to set the scene and takes hand motion and camera trajectories to guide grasping, releasing, and two-handed interaction. Base uses bidirectional sampling. Fast samples each chunk in three causal steps and reuses prior context. [Weight layout](lynnreal-hand/docs/weights.md) · [Hand and camera data preparation](lynnreal-hand/docs/data.md)

| Model | Sampling or role | Default output | Download |
| --- | --- | --- | --- |
| **LynnReal-Hand-Base** | 33B bidirectional generation, 30 steps by default | 1344 × 768 | [Hugging Face](https://huggingface.co/shaohao011/LynnReal-Hand-Base-1.0) |
| **LynnReal-Hand-Fast** | 33B causal generation, three steps, with a first-frame anchor | 960 × 540 | [Hugging Face](https://huggingface.co/shaohao011/LynnReal-Hand-Fast-preview) |
| **Ultra-Fast-VAE** | Video decoder for Fast | Configured by the Fast workflow | [Hugging Face](https://huggingface.co/shaohao011/LynnReal-ultra-fast-vae-1.0) |

HandiVid v1 provides H3-pre-encoded training data for hand–object interaction. Its shards include aligned video, hand conditioning, first frames, and camera data, with examples for loading them. [Download the dataset](https://huggingface.co/datasets/shaohao011/handivid) · [H3 data format](https://huggingface.co/datasets/shaohao011/handivid/blob/main/v1/h3/README.md)

<a id="快速开始"></a><a id="quick-start"></a>

## Local setup and CLI

### Generate video in your browser

From the repository root, enter `drama-platform`. On Linux, run the commands below. On Windows, double-click `drama-platform/deploy.cmd` to launch through Ubuntu on WSL 2.

```bash
cd drama-platform
bash deploy.sh --check
bash deploy.sh
```

1. Open the local canvas in your browser.
2. Download the Omni 2 weights from the **Models** panel, or rescan **Local Models** to import a complete model already on disk.
3. Once the video service is ready, try a **4-second 540p** text-to-video clip. You can then upload image, audio, and video references or import a ComfyUI workflow.

The **Create** page provides Agent and **3D Rendering** modes. Agent uses a local Qwen model and a story harness for shot planning, review, and reshoots. In 3D Rendering, Blender produces scene and camera guides and Base with the eight-step LoRA renders the final clip. It supports 4–120 seconds, custom styles, and Blender project downloads. [Open the local canvas](http://127.0.0.1:8765/) · [Dependencies and configuration](drama-platform/README.md#creation-and-3d-rendering)

### Run Omni 2 from the command line

Follow the runtime guide to install dependencies and set up the Base weights. From the repository root, run the commands below to generate 96 frames at 24 fps with sound.

```bash
cd lynnreal-omni
mkdir -p output
printf '%s\n' 'On a train platform after the rain, a passenger folds an umbrella as a train approaches in the distance.' > output/prompt.txt
bash script/sample/run.sh --task t2v --weights LynnReal-Omni-2-base \
  --prompt-file output/prompt.txt --frames 96 --seed 0 --output output/first.mp4
```

The inference guide covers reference media, video editing, streaming, and 1080p regeneration. [Runtime setup](lynnreal-omni/docs/runtime.md) · [Tasks and commands](lynnreal-omni/docs/inference.md)

### Run Hand from the command line

Follow the installation guide to install the CLI and inference dependencies. The commands below prepare the pet-interaction example and generate the clip with Fast.

```bash
cd lynnreal-hand
python scripts/download_weights.py --component fast
lynnreal-hand prepare --config configs/fast.json --weights-root checkpoints \
  --example examples/05/example.json --output outputs/cache/fast/example_05
lynnreal-hand infer --config configs/fast.json --weights-root checkpoints \
  --cache outputs/cache/fast/example_05 --output outputs/fast/example_05.mp4 --seed 42
```

[Install dependencies](lynnreal-hand/docs/installation.md) · [Base, Fast, and streaming inference](lynnreal-hand/docs/inference.md)

<a id="评测与复现"></a>

## Evaluation and reproduction

The GPU model below is the reference hardware for reproducing the benchmark. For local browser deployment, see the [Drama Platform setup guide](drama-platform/README.md#local-setup).

| Project | Recorded result | Reproduction details |
| --- | --- | --- |
| **Hand-Fast** | **18.03 FPS** at 540p in accelerated mode on one H200, with a mean warmed response of **741 ms** per 17 frames | [Timing method and commands](lynnreal-hand/docs/benchmark.md) |
| **HandWorldBench** | **67.20** for Hand-Base and **61.87** for Hand-Fast on the 500 hand-control cases | [Leaderboard](https://embodiedcity.github.io/HandWorldBench/leaderboard.html#hand-conditioned) · [Hand benchmark guide](lynnreal-hand/docs/benchmark.md) |

To reproduce an Omni 2 result, keep the bundle, seed, prompt, input media, frame count, and runtime fixed. Sampling receipts record video and audio latent digests, along with chunks and overlap state for streaming tasks. [Omni 2 reproduction notes](lynnreal-omni/README.md#runtime-notes)

<a id="论文与引用"></a>

## Papers and citations

| Project | Paper | BibTeX |
| --- | --- | --- |
| **LynnReal-Omni 2.0** | [Scaling Agentic Multimodal Video Models with a Director LLM for 1080p Film Production and World Interaction](https://arxiv.org/abs/2612.11071) | [Citation](lynnreal-omni/README.md#lynnreal-omni-20) |
| **LynnReal-Omni 1.0** | [Native multi-modal Video Generation for Agentic Visual Workflows](https://arxiv.org/abs/2609.15863) | [Citation](lynnreal-omni/README.md#lynnreal-omni-10) |
| **LynnReal-Hand** | [Unlocking World Interaction with Hand Control](https://arxiv.org/abs/2611.21479) | [Citation](lynnreal-hand/README.md#lynnreal-hand-model-and-ultra-fast-vae) |
| **HandiVid** | [A High-Quality Dataset for Hand-Driven Interactive Video Generation](https://arxiv.org/abs/2611.29693) | [Citation](lynnreal-hand/README.md#handivid-dataset) |

<a id="许可与致谢"></a>

## Licenses and acknowledgments

The H3 components in Omni 2 and Hand are subject to the MiniMax H3 Community License Agreement. Third-party components and data retain their respective terms. [Omni license](lynnreal-omni/LICENSE) · [Hand license](lynnreal-hand/LICENSE) · [HandiVid license](https://huggingface.co/datasets/shaohao011/handivid/blob/main/LICENSE.md)

The Omni 2 and Hand notices list upstream components. Drama Platform retains the MIT license for Infinite Canvas. [Omni notice](lynnreal-omni/NOTICE) · [Hand notice](lynnreal-hand/NOTICE) · [Canvas license](drama-platform/vendor/canvas/LICENSE) · [Platform frameworks and design](drama-platform/README.md#upstream-frameworks-and-project-design)
