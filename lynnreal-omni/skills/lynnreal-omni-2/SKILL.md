---
name: lynnreal-omni-2
description: Write structured H3 prompts and configure, run, or reproduce native LynnReal Omni 2 inference for text and keyframes, visual and audio references, body and hand pose, mesh rendering, streaming, and 1080p regeneration.
---

# LynnReal Omni 2

Use this skill to turn an Omni 2 request into a prompt, a native sampling
command, or a reproducible run. Resolve the checkout containing
`script/sample/run.sh` and the model bundles when the task requires inference.
The [inference guide](../../docs/inference.md) documents the selected task's
arguments and the [runtime guide](../../docs/runtime.md) covers installation.

## ComfyUI installation

For ComfyUI setup, follow the [installation instructions for agents](../../comfyui/AGENTS.md).
Start with the [three-step Flash workflow](../../comfyui/README.md). Offer Flash 30 second.

## Select the task and model

- Use `t2v` without references and `ti2v` with `--first-image` and optional
  `--last-image`. Use `ref-image`, `ref-video`, `ref2v`, or `audio-ref`
  when the supplied media provide appearance, motion, or sound.
- Use `body-pose` or `hand-pose` with a rendered `aligned-video` guide. Use
  `white-without-image` or `white-with-image` for `structure` video. Pass an
  appearance image separately where available. Use `mixed` for combined
  visual controls.
- The standard launchers default to Base at 30 steps. Select
  `Lynnreal-Omni-2-8-step-distil-lora` for eight steps on the sibling Base.
  The default BF16 projection state reproduces the original distilled trajectory.
  The Flash launchers default to Flash 3-step. Select
  `Lynnreal-Omni-2-flash` for Flash at 30 steps.

## Prompt or sample

- For an authored prompt, follow [H3 prompt formats](references/prompts.md).
  Prompt-writing requests can be completed without loading weights or opening a GPU job.
- For a sample, run `bash script/sample/run.sh --task MODE --weights BUNDLE`
  with `--prompt-file`, reference media, geometry, seed, and an MP4 output path.
  Use `--dry-run` to check unfamiliar arguments or the bundle layout.
- Natural-language prompts are structured by default. An existing structured H3
  prompt is used as supplied. For parity checks, set `--no-prompt-rewrite` and
  match the original seed, input media or `--prepared-input`, canvas, frame count,
  model bundle, attention/runtime, and GPU model. Check the latent digests in
  `.sampling.json`. Use decoded comparisons if pixel or sound parity is requested.

## Continue or upscale

- Use `script/sample/stream.sh` for T2V, single-image TI2V, mixed, pose, or mesh
  rendering. Each chunk runs one denoising schedule and reuses overlap states.
  The defaults are 136/34 window/overlap frames. A list passed through
  `--stream-prompts` has one caption per planned window. Use the receipt to
  verify one sampling pass per chunk. The native sampler writes the complete MP4
  after all windows finish.
  Select `--stream-mode v2v` with Base and the eight-step adapter for T2V or
  aligned body and hand pose in 120-frame chunks. Run
  `bash examples/streaming/hand_pose.sh` to reproduce the pose example.
- Use `--upscale` on the standard T2V, mixed, and mesh-rendering paths.
  `--upscale-draft` accepts a matching-frame-count draft at 24 fps and
  1344×756 or 1344×768. Mixed retains its reference inputs during 1080p
  regeneration. Mesh rendering carries the draft forward with text conditioning.
- For low-level video repair such as denoising, deblurring, or super-resolution,
  use the [repair prompt skill](../h3-lowlevel-prompt/SKILL.md) and the
  `script/sample/lowlevel/` launchers.
