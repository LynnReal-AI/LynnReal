<p align="center">
  <img src="docs/assets/readme-banner.svg" alt="LynnReal Omni 2. Standard 30 and 8 steps. Flash 30 and 3 steps. Native 1080p regeneration." width="100%">
</p>

<p align="center">
  <strong>Audiovisual generation, multimodal control, and video editing.</strong>
</p>

<p align="center">
  <a href="https://arxiv.org/abs/2609.15863">Paper</a> &nbsp;·&nbsp;
  <a href="#introduction">Introduction</a> &nbsp;·&nbsp;
  <a href="#overview">Overview</a> &nbsp;·&nbsp;
  <a href="#models">Models</a> &nbsp;·&nbsp;
  <a href="#quick-start">Quick start</a> &nbsp;·&nbsp;
  <a href="#tasks">Tasks</a> &nbsp;·&nbsp;
  <a href="#usage-guides">Usage guides</a> &nbsp;·&nbsp;
  <a href="#roadmap">Roadmap</a> &nbsp;·&nbsp;
  <a href="CHANGELOG.md">Changelog</a> &nbsp;·&nbsp;
  <a href="#organization">Organization</a> &nbsp;·&nbsp;
  <a href="#acknowledgments">Acknowledgments</a> &nbsp;·&nbsp;
  <a href="#citation">Citation</a>
</p>

> [!IMPORTANT]
> **Omni 2 runs through the native single-GPU launchers.** Keep all components of a
> bundle together. The 8-step adapter and 1080p regeneration bundle use the sibling
> Base directory. See [Models](#models) and [Runtime notes](#runtime-notes).

## Choosing a sampling configuration

- **Flash 3-step** is the W8A8 option with the fewest denoiser forwards, useful for quick iterations.
- **Standard 8-step** uses the BF16 Base with the distilled adapter when the standard architecture is needed.
- **1080p regeneration** uses the standard stack. Validate the framing and motion in a short draft first.

VRAM depends on the canvas, clip length, and number of references. Check the
native sampler's hardware requirements before choosing a bundle. [Runtime notes](#runtime-notes)

## Paper

> [LynnReal-Omni: Native multi-modal Video Generation for Agentic Visual Workflows](https://arxiv.org/abs/2609.15863)  
> LynnReal-Omni technical report, 2026.

## Demo

[**Play the two-person T2V comparison**](verification/b101_v2_compare.mp4)

| Text to video | Body pose | Mixed references |
| :---: | :---: | :---: |
| [Watch ↗](verification/b101_v2_compare.mp4) | [Watch ↗](verification/body_pose_v2_compare.mp4) | [Watch ↗](verification/mixed_v2_compare.mp4) |

The [GPU validation report](verification/recheck_20261206.json) records the settings and
matching latent digests for the release replays.

## Introduction

**Generate video and sound together.** Omni 2 uses the MiniMax H3 architecture for
text-to-video, first- and last-frame conditioning, image, video and audio references,
pose control, mesh rendering, and video editing. An appearance image can be used
together with a time-aligned motion guide.

**Choose a standard or Flash model.** Standard Base uses BF16, with an 8-step
distillation adapter available. The Flash family uses W8A8 and includes a 3-step
distilled model. Each launcher's default selects a specific bundle and schedule.

**Continue a clip or regenerate a draft.** Continuous generation carries overlapping
latents forward through a single denoising pass per chunk. A separate 1080p workflow
reconstructs and regenerates a standard-model draft while carrying through its audio.

## Overview

| Generate | Control | Edit & repair |
| :--- | :--- | :--- |
| Text-to-video, first-frame and paired-keyframe conditioning | Subject and audio references | Instruction-guided image and video editing |
| Stereo audiovisual generation | Body and hand pose, with or without appearance images | Denoising, deblurring, and super-resolution |
| Continuous audiovisual generation | Mesh rendering and mixed references | Draft reconstruction and 1080p regeneration |

**Standard · 30 or 8 steps** &nbsp; / &nbsp; **Flash · 30 or 3 steps** &nbsp; / &nbsp; **1080p · 1 reconstruction + 3 regeneration steps**

The step count is the number of DiT forwards in a sampling schedule. Continuous
generation applies the selected schedule once per chunk.

## Models

The bundles use local, Hugging Face-style component directories.

| Model | Sampling | Weights | Status |
| :--- | :--- | :--- | :--- |
| **Standard Base** · BF16 DiT | 30 steps | [LynnReal-Omni-2-base](LynnReal-Omni-2-base/) | Verified |
| **Standard Distilled** · BF16 adapter | 8 steps | [Lynnreal-Omni-2-8-step-distil-lora](Lynnreal-Omni-2-8-step-distil-lora/) | Verified with Base |
| **Flash** · W8A8 DiT | 30 steps | [Lynnreal-Omni-2-flash](Lynnreal-Omni-2-flash/) | Verified |
| **Flash Distilled** · W8A8 DiT | 3 steps | [Lynnreal-Omni-2-flash-3-step-distil](Lynnreal-Omni-2-flash-3-step-distil/) | Verified |
| **Upscale Regenerate** · native 1080p | 1 + 3 steps by default | [Lynnreal-Omni-2-upscale-Regenerate](Lynnreal-Omni-2-upscale-Regenerate/) | Verified with the standard stack |

Keep these directories next to `model/` and `script/`. Pass the bundle name or
directory to `--weights`. Each full model has its own `transformer/`. The 8-step
adapter loads the sibling Base and defaults to the packaged BF16 projection state
for trajectory reproduction. Use `--no-exact-projections` to use the standalone adapter.

The Agent uses [qwen3.8-27B-Director-W4A4-W8A8](qwen3.8-27B-Director-W4A4-W8A8/) for shot planning, visual review and H3 captions. The complete checkpoint packs the v609 SFT model in NVFP4 and FP8.

## Quick start

Run the commands from the Omni 2 repository root. The prompt, first frame and
five-second motion guide are bundled in [examples/quickstart](examples/quickstart/README.md).

### 1. Install

Set up Python 3.12, the pinned PyTorch build, and the Hopper FA3 runtime. Place the
complete Base and Flash 3-step bundles alongside `model/` and `script/` to run
both examples. Use `CUDA_VISIBLE_DEVICES` to select one compatible GPU and
`LYNNREAL_PYTHON` to select the interpreter if needed. [Runtime setup](docs/runtime.md) · [Model bundles](#models)

### 2. Generate a video

```bash
mkdir -p output

bash script/sample/standard/bf16/t2v.sh \
  --prompt-file examples/quickstart/prompt.txt --frames 120 --seed 0 --output output/standard.mp4

bash script/sample/flash/int8/t2v.sh \
  --prompt-file examples/quickstart/prompt.txt --frames 120 --seed 0 --output output/flash3.mp4
```

The native default canvas is 1344×768 at 24 fps. Use `--weights` to override a
launcher's default model bundle.

### 3. Try visual inputs

```bash
bash script/sample/standard/bf16/ti2v.sh \
  --first-image examples/quickstart/first.jpg --prompt-file examples/quickstart/prompt.txt \
  --frames 120 --seed 0 --output output/shot.mp4

bash script/sample/standard/bf16/mixed.sh \
  --ref image:examples/quickstart/first.jpg --ref aligned-video:examples/quickstart/motion.mp4 \
  --prompt-file examples/quickstart/prompt.txt --frames 120 --seed 0 --output output/mixed.mp4
```

The sampler writes the MP4 and its `.sampling.json` beside it. Natural-language
prompts are structured locally by default, preserving the original wording, dialogue,
and timing. Structured H3 prompts are used as supplied. If a rewrite is applied,
the actual prompt is saved as `*.prompt.txt`. Use `--no-prompt-rewrite` for
same-input comparisons. Append `--dry-run` to check the model manifest and
example inputs before sampling. Prepared inputs carry their own encoded conditions.

## Tasks

| Task | Mode | Inputs |
| :--- | :--- | :--- |
| Text to video and sound | `t2v` | Text prompt |
| First or first and last frames | `ti2v` | `--first-image` and optional `--last-image` |
| Single or multiple visual references | `ref-image`, `ref-video`, `ref2v` | Repeated `--ref image:…` or `--ref video:…` |
| Reference sound or voice | `audio-ref` | Visual references and `--ref audio:…` |
| Body or hand motion | `body-pose`, `hand-pose` | `--ref aligned-video:…` and optional appearance image |
| Mesh or white-model rendering | `white-without-image`, `white-with-image` | `--ref structure:…`, with the appearance image first when supplied |
| Mixed reference generation | `mixed` | Image and video references, or a frame-aligned motion guide |
| Image or video editing | `image-edit`, `video-edit` | Edit instruction and source media |

Reference indices start at one for each modality. The [Omni 2 Skill](skills/lynnreal-omni-2/SKILL.md)
covers prompt fields, reference numbering, and task selection.

### Video repair

The low-level launchers handle denoising, deblurring, and super-resolution.
The commands below add noise and blur to the bundled clip, then use each
degraded clip as input to its matching repair task.

```bash
mkdir -p output
ffmpeg -v error -y -i examples/quickstart/motion.mp4 \
  -vf noise=alls=20:allf=t+u -an output/noisy.mp4
ffmpeg -v error -y -i examples/quickstart/motion.mp4 \
  -vf gblur=sigma=3 -an output/blurred.mp4

bash script/sample/lowlevel/run.sh \
  --input output/noisy.mp4 --output output/restored.mp4 --task denoise --frames 48

bash script/sample/lowlevel/reference.sh \
  --input output/blurred.mp4 --output output/reference_restored.mp4 --task deblur --frames 48
```

Repair uses a 24 fps timeline and writes a silent video. See the
[low-level usage guide](docs/inference.md#低层视频修复) and
[repair prompt skill](skills/h3-lowlevel-prompt/SKILL.md).

### Streaming generation

`script/sample/stream.sh` supports T2V, single-image TI2V, mixed, pose and mesh
rendering. It uses the eight-step adapter with Base. The defaults are a 136-frame
window and a 34-frame overlap.

```bash
bash script/sample/stream.sh --task t2v --prompt-file examples/quickstart/prompt.txt \
  --frames 240 --seed 7300 --output output/stream_10s.mp4
```

**Each chunk is sampled once.** Overlapping video states are reused at each
denoising step. T2V, TI2V, and mixed continue stereo audio on the same timeline.
Pose and mesh streaming write silent video. The native VAE decodes the full
sequence at the end, producing one MP4.

<details>
<summary><strong>Custom captions, pose controls, and longer clips</strong></summary>

For custom captions, pass `--stream-prompts` a JSON file that contains one caption
per chunk. A dry run prints the chunk boundaries. Keep the captions consistent
across the overlap.

The 120-second pose preset uses your own 24 fps hand-motion guide covering all
2880 frames. Set `POSE_GUIDE` to a rendered hand skeleton or untextured hand
model video, `POSE_IMAGE` to the appearance image, and `POSE_PROMPT` to the
caption file.

```bash
: "${POSE_GUIDE:?Set POSE_GUIDE to your hand-pose video}"
: "${POSE_IMAGE:?Set POSE_IMAGE to your appearance image}"
: "${POSE_PROMPT:?Set POSE_PROMPT to your caption file}"

bash script/sample/pose_120s.sh --task hand-pose --prompt-file "$POSE_PROMPT" \
  --ref "image:$POSE_IMAGE" --ref "aligned-video:$POSE_GUIDE" \
  --output output/pose_120s.mp4
```

See [continuous generation options](docs/inference.md#连续生成) and
[single-pass GPU validation](verification/stream_single_pass.json).

</details>

### 1080p regeneration

Add `--upscale` for standard T2V, mixed, or either mesh-rendering task. Use
`--upscale-draft` to reuse an existing 24 fps draft with matching frame count.
Mixed retains its references during regeneration. Mesh rendering uses its
references for the draft and text conditioning for the high-resolution stage.

```bash
bash script/sample/standard/bf16/t2v.sh --prompt-file examples/quickstart/prompt.txt \
  --frames 120 --seed 0 --upscale --output output/t2v_1080p.mp4
```

See [1080p regeneration options](docs/inference.md#1080p-重建与再生成).

## Usage guides

| What to explore | Documentation |
| :--- | :--- |
| Sampling commands and reference inputs | [Inference guide](docs/inference.md) |
| Prompt writing, launcher selection, and reproduction | [Omni 2 Skill](skills/lynnreal-omni-2/SKILL.md) |
| Same-seed comparisons across the five bundles | [32-case GPU validation](verification/recheck_20261206.json) |
| Original eight-step target and retained BF16 precision | [Eight-step equivalence](verification/eight_step_reference_equivalence.json) |
| Single-pass streaming and historical 120-second pose runs | [Single-pass verification](verification/stream_single_pass.json) · [Historical pose runs](verification/continuous_pose_120s.json) |
| Reference audio and first-frame conditioning | [Lip-sync verification](verification/reference_audio_lipsync.json) · [First-frame verification](verification/first_frame_control.json) |
| Standard and Flash portability | [Same-seed baseline](verification/portable_inference_equivalence.json) |

## Runtime notes

<details>
<summary><strong>Installation and single-GPU setup</strong></summary>

The native release was validated on one NVIDIA H100 or H200 per run with Python
3.12, PyTorch 2.7.1 built for CUDA 12.6, and Hopper FA3. Use these reference
conditions to reproduce the published measurements. [Runtime guide](docs/runtime.md)

Drama Platform runs Omni 2 on your own computer and provides its own local
deployment instructions. [Local web deployment](../drama-platform/README.md#本机部署)

</details>

<details>
<summary><strong>Deterministic comparisons and output receipts</strong></summary>

Keep the model bundle, GPU model, runtime, seed, canvas, frame count, caption, and
reference inputs fixed. Set `--no-prompt-rewrite` for alignment tests. Use
`--prepared-input` to replay saved conditioning and `--lossless-rgb` when
checking decoded pixels. `--dry-run` validates inputs and model manifests.
`--prepare-only` encodes references without running the sampler.

The sampling receipt records the video and audio latent SHA-256 digests and,
for streaming, each window's boundaries, denoising pass count, and reused latents.
Compressed MP4 streams can differ even when their generation latents match.

</details>

## Repository layout

```text
model/                                     Inference, conditioning, schedules and decode
script/sample/                             Native sampling and continuation launchers
script/runtime/                            Runtime patch and weight utilities
examples/quickstart/                       Prompt, first frame and aligned video
skills/                                    Prompt and inference skills
docs/                                      Runtime and task guides
verification/                              Demos, receipts and reproducibility reports
LynnReal-Omni-2-base/                       Standard model
Lynnreal-Omni-2-8-step-distil-lora/          Standard distillation adapter
Lynnreal-Omni-2-flash/                      Flash model
Lynnreal-Omni-2-flash-3-step-distil/         Flash distilled model
Lynnreal-Omni-2-upscale-Regenerate/         1080p reconstruction and regeneration
qwen3.8-27B-Director-W4A4-W8A8/             Complete mixed-precision Agent model
```

## Roadmap

The following release milestones are available in this checkout.

- [x] Offline native inference with standard and Flash bundles.
- [x] Single-pass continuation for visual and audiovisual tasks.
- [x] Native 1080p regeneration with documented reference handling.
- [x] Same-seed validation and an inference skill.

Release changes are tracked in [CHANGELOG.md](CHANGELOG.md).

## Organization

**[Lynnreal Lab](https://github.com/LynnReal-AI)** develops LynnReal-Omni.
Project background and the original release are available in the
[LynnReal-Omni 1.0 repository](https://github.com/LynnReal-AI/LynnReal-Omni).

## Acknowledgments

Omni 2 uses the [MiniMax H3 architecture](https://github.com/MiniMax-AI/MiniMax-H3)
and Qwen conditioning components. The runtime builds on Diffusers, SolarWM, and
FlashAttention. See [LICENSE](LICENSE) and [NOTICE](NOTICE) for licensing and
upstream attribution.

### Citation

Cite the LynnReal-Omni technical report when referring to the project.

```bibtex
@misc{mao2026lynnrealomni,
  title         = {LynnReal-Omni: Native multi-modal Video Generation for Agentic Visual Workflows},
  author        = {Mao, Xiaofeng and Lin, Peijia and Rui, Shaohao and Zhang, Yibo and Wan, Haibin and Ma, Weijie},
  year          = {2026},
  eprint        = {2609.15863},
  archivePrefix = {arXiv},
  primaryClass  = {cs.CV},
  url           = {https://arxiv.org/abs/2609.15863}
}
```

---

<p align="center">
  <strong>LynnReal Omni 2</strong><br>
  <a href="#overview">Back to overview ↑</a>
</p>
