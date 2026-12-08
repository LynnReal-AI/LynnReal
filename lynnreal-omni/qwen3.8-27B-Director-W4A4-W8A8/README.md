---
base_model: nerkyor/Qwen3.8-27B-Coder390-EfficientThink-Opus5.5-GPT6Astra-Grok4.7-DSV4Pro-K3-SFT-RLOO-MTP-DFlash2
base_model_relation: finetune
pipeline_tag: image-text-to-text
tags:
- multimodal
- modelopt
- nvfp4
- fp8
- lynnreal-omni
---

# qwen3.8-27B-Director-W4A4-W8A8

A complete vision-language checkpoint for the LynnReal Omni 2 Agent. It prepares
H3 generation and editing captions, plans shots, and reviews visual inputs.
The v609 SFT adaptation is merged into the model weights.

## Training base

The immediate training base was the frozen **BF16** build of
[Qwen3.8-27B Coder390](https://huggingface.co/nerkyor/Qwen3.8-27B-Coder390-EfficientThink-Opus5.5-GPT6Astra-Grok4.7-DSV4Pro-K3-SFT-RLOO-MTP-DFlash2/tree/7eced947d7132dffbc2c0ea4db332081360afbf8/BF16),
at revision `7eced947d7132dffbc2c0ea4db332081360afbf8`. Its architecture is
`Qwen3_5ForConditionalGeneration` (`model_type: qwen3_5`). Coder390 derives from
[Merkyor EfficientThink](https://modelscope.cn/models/Merkyor/Qwen3.8-27B-EfficientThink-K3-Opus5-Grok4.6-GPT5.6Sol-SFT-SimPO-DFlash2).

The rank-32 LoRA trained 418 language and vision projections. The v609 anchor
includes 608 SFT updates in that run and 17,584 SFT plus 388 RLOO updates across
the adapter's training lineage.

## Checkpoint precision

The release accumulates the v609 LoRA deltas in FP32 for the BF16 merge, then
calibrates and packs the model with ModelOpt using the Coder390 mixed-precision
layer assignments. Calibration uses 36 text and multimodal examples from the SFT
training partition. The bundle includes the full model, tokenizer, chat template
and multimodal processors.

| Components | Precision |
| --- | --- |
| 192 language projections | NVFP4 W4A4, 16-element weight blocks |
| 208 language projections | FP8 W8A8 |
| Vision tower, MTP and unquantized layers | BF16 |

## Use with LynnReal Omni 2

Serve this folder directly with vLLM and the ModelOpt mixed-precision backend.
Validation used the Omni 2 Agent's vLLM 0.29.0 Hopper runtime on H100.

```bash
vllm serve ./qwen3.8-27B-Director-W4A4-W8A8 \
  --served-model-name qwen3.8-27B-Director-W4A4-W8A8 \
  --quantization modelopt_mixed --dtype bfloat16 --max-model-len 4096 \
  --host 127.0.0.1 --port 8000
```

Use [h3_system_prompt.txt](h3_system_prompt.txt) as the system message. The user
message supplies the task, duration, scene and any references. For short captions,
use a few sentences per shot with temperature 0.25, top-p 0.9, repetition penalty
1.14 and frequency penalty 0.30. Save the returned
caption to `caption.txt` and supply the referenced media to the video sampler.
The [H3 prompt guide](../skills/lynnreal-omni-2/references/prompts.md) documents the
caption fields, keyframes and reference labels.

```bash
bash script/sample/run.sh --task t2v --weights LynnReal-Omni-2-base \
  --prompt-file caption.txt --no-prompt-rewrite --frames 96 --seed 0 --output output/shot.mp4
```

Check the files with `sha256sum -c SHA256SUMS` from the model directory.
