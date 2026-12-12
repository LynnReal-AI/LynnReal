# Omni 2 · ComfyUI script bridge

[Download workflow-only packages / 下载工作流包](release/BRIDGE.md) · [Reference inputs / 示例素材](examples/input)

[中文使用说明](BRIDGE_zh-CN.md)

Native-runtime ComfyUI nodes for Base 30, Base with the 8-step distillation
adapter, Flash 30, Flash 3, and a separate 1080p video restoration pass.
The nodes launch the native sampler in a separate process and retain its model
recipes, reference inputs and sampling records. See [tested configurations](VERIFICATION.md).

## Install

1. Keep this repository's `lynnreal-omni` directory intact. Prepare its
   [native runtime](../docs/runtime.md) in a separate Python environment.
2. Copy `custom_nodes/ComfyUI-LynnReal-Omni2` into `ComfyUI/custom_nodes/`, or
   symlink it. Restart ComfyUI.
3. Download the model bundles from the
   [weight collection](https://huggingface.co/collections/stdstu123/lynnreal-omni-20)
   into one common parent directory. Preserve bundle names and nested files.
4. Load a workflow below. In **Native runtime**, set `source_root` to the
   repository's `lynnreal-omni` directory, `weights_root` to the model parent,
   and `python` to the native environment's executable. Set `device` to one
   CUDA device. `resident_blocks=-1` uses the native sampler's memory policy.

Tested on Linux with Python 3.12, PyTorch 2.7.1/CUDA 12.6 and the patched
native Diffusers runtime: H100 80 GB uses Hopper FA3; RTX 4090 uses PyTorch
Flash SDPA automatically. The 48 GB RTX 4090 configuration passed all four
variants at 832×480 for 5 and 15 seconds, robot whitebox rendering, and the
5-second 1080p second pass. See [verification](VERIFICATION.md).

For the tested 48 GB RTX 4090, set `resident_blocks=12` for Flash 3 at
5 seconds, and `8` for all variants at 15 seconds and for the second pass.
The second pass alternates cached Qwen and VAE residency between encoding
stages to reduce peak VRAM. These settings were measured on the 48 GB card.

## Workflows

| File | Model and purpose |
|---|---|
| [Base reference](workflows/omni2_base_reference.json) | Base 30; change `variant` to `Base 8 (LoRA)` for the exact 8-step projection state |
| [Flash 30 reference](workflows/omni2_flash30_reference.json) | Flash 30-step model |
| [Flash 3 reference](workflows/omni2_flash3_reference.json) | Flash three-step distilled model |
| [1080p second pass](workflows/omni2_1080p_second_pass.json) | Full-video aligned-reference restoration with Base + 8-step adapter + detail LoRA |
| [Whitebox rendering](workflows/omni2_whitebox_render.json) | Base 30 structure-conditioned rendering with the six-second robot-assembly prompt |

API-format versions are in `workflows/api/`. Regenerate both formats with
`python build_workflows.py`.

**References:** copy media into `ComfyUI/input` and enter its relative filename
in **Add reference**, or use an absolute server path. Chain reference nodes in
the same order used by the prompt. Select `image`, `video`, `audio`,
`aligned-video`, or `structure` according to the input's actual role.
The native runtime validates task-specific combinations; see
[reference modes](../docs/inference.md). For T2V, disconnect references.
TI2V takes one or two ordered image references. White rendering uses
`structure` alone or an `image` followed by `structure`.

`frames` sets the output frame count at 24 fps (120 = 5 seconds) and is passed
directly to the native sampler. For streaming generation, use the
[native streaming launcher](../README.md#streaming-generation).
Prompt rewriting can be disabled when supplying a complete structured H3
prompt. Preserve explicit reference roles, initial/final states and action order.

Outputs are saved under `ComfyUI/output/lynnreal_omni2/`, including a video,
native sampling receipt, prompt and execution log. The node shows a playable
preview and provides paths for downstream nodes. ComfyUI interruption terminates
the native child process. Each execution reloads the native model, so its total
runtime includes model loading, sampling, decoding and encoding.

## 1080p restoration

Set `video_path` to an existing MP4 or connect a generation node's `video_path`
output. Set `detail_lora_dir` to `detail_lora/` inside the downloaded upscale
bundle. The file is checked against the original repair implementation's
SHA-256. Base and the complete 8-step adapter, including its projection state,
must be present under `weights_root`.

This node ports the supplied `h3_repair_540p_2s/code` implementation. It uses
8 TDM Euler steps from pure noise, video shift 12 and aligned video reference
conditioning throughout all 8 steps by default. The native launcher's separate
`--upscale` workflow uses one reconstruction step and three regeneration steps.

The input is normalized to 24 fps and processed in 48-frame windows with
8-frame overlap. It retains the full video, joins at overlap midpoints, and
outputs 1920×1080; portrait and wide content is letterboxed. The model canvas
is 1920×1088. AAC audio is copied; other audio is encoded as AAC. `cuts` accepts
shot-start frame indices on the normalized 24 fps timeline to avoid windows
crossing scene cuts. Window boundaries can still differ in brightness or texture.

Choose deblur, deartifact, denoise and/or super-resolution. Optional `scene`
text should describe the existing content. `reference_steps=4` and
`detail_scale=0` are explicit diagnostic controls; default production values
are 8 and 1.0. These settings and per-window results are recorded in the receipt.
Failed runs retain the `.repair-*` intermediate directory for diagnosis; successful
runs remove it. Window cutting and cropping explicitly preserve the 24 fps clock.

## Distribution

Community downloads should contain workflow JSON only, with links to the
weight collection above and the repository. To run a workflow on a hosted
platform, install this custom node pack, native dependencies and complete weight
bundles, then import the JSON and configure the runtime paths.

[Original-script output and speed comparison](PARITY.md)

## Whitebox example

The whitebox workflow uses `white-without-image` with one `structure` video,
Base 30, 144 frames at 24 fps, 1024×576 and seed 20261209. Copy the supplied
clip to `ComfyUI/input/04-robot-assembly-whitebox.mp4`. Its geometry, animation and
camera timing are structural conditions. This is explicitly video-driven
whitebox rendering. The source's 30 fps timeline is resampled by the native
entry point to 24 fps while retaining six seconds.
The structure video is encoded through the VAE; Qwen receives only the text
prompt in this no-appearance-image workflow.

The [supplied prompt](prompts/robot_assembly_whitebox.txt) is preserved verbatim in
the workflow, with automatic rewriting disabled. Its soundscape section remains
intact, although the native white-render mode outputs no audio. No appearance
image, soundtrack, or additional sound generation is used for this example.

## Default dual-image example

The first three reference workflows now use the verified rooftop confrontation setup. Copy both files from [examples/input](examples/input) into `ComfyUI/input`: Picture 1 is `red_superboy_on_city_roof.png` (red-caped hero), followed by Picture 2, `mecha_dragon_lightning.png` (mechanical dragon). The two reference nodes are chained in that order.

The [verbatim tested prompt](prompts/dual_image_rooftop.txt) places the defending hero on the left and the dragon behind the right side of the roof, with a slow forward dolly. Images provide appearance only; camera movement is specified in text. Defaults: 832×480, 48 frames at 24 fps (2 seconds), seed 20261209, prompt rewriting disabled, and the respective Base 30 / Flash 30 / Flash 3 recipes. Base also offers the tested `Base 8 (LoRA)` variant.

Configure runtime paths for your installation. The workflow ZIP contains JSON only; reference images are supplied separately. The robot-assembly whitebox and independent second-pass configurations are preserved.
