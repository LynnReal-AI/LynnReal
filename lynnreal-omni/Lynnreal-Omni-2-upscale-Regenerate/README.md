---
library_name: diffusers
pipeline_tag: video-to-video
license: other
license_name: component-specific-licenses
license_link: LICENSE
---

# Lynnreal Omni 2 1080p Upscale Regenerate

Use this package with the sibling `LynnReal-Omni-2-base` and `Lynnreal-Omni-2-8-step-distil-lora` directories in the LynnReal Omni 2 inference repository.

| Component | Contents |
| --- | --- |
| `reconstruction/` | LynnReal-trained BF16 weights for 300 attention and feed-forward linear tensors at step 6400. The loader overlays them on the standard Base DiT. |
| `detail_lora/` | LynnReal-trained rank-16 LoRA for 1080p T2V detail regeneration, with its PEFT configuration. |
| `latent_upsampler/` | Frozen LBH-123-AI Minimax H3 Latent Upscaler v1, using the upstream BF16 checkpoint for spatial latent upsampling. |
| `upscale_config.json` | Model dependencies, output canvas, and regeneration parameters. |

The refiner receives a lifted draft latent and predicts a clean latent in one forward. The standard Base then regenerates video from a noisy version of this latent using the 8-step distillation and native 1080p detail adapters together for three Euler forwards. The final output is cropped from the 1920×1088 model canvas to 1920×1080. In both white-box modes, the original appearance and aligned control media condition the draft only. The three regeneration forwards use text-only T2V conditioning. Mixed-reference regeneration uses the original reference media.

```bash
bash script/sample/standard/bf16/t2v.sh --prompt-file prompt.txt \
  --frames 120 --seed 0 --upscale --upscale-comparison --output output/result.mp4
```

## Provenance and licensing

The BF16 weights in `latent_upsampler/` come from the pinned release of **LBH-123-AI/Minimax_h3_latent_Upscaler**. The weights are licensed under **Apache-2.0**. The accompanying LBH reference implementation is licensed separately under **MIT**, copyright © 2026 LBH-123-AI. [Pinned weight release](https://huggingface.co/LBH-123-AI/Minimax_h3_latent_Upscaler/tree/3f941d5d182014dd5c0a5e16330420ee2d4aa0c6) · [Weight provenance and SHA-256](latent_upsampler/provenance.json) · [LBH code license](https://github.com/LBH-123-AI/Comfyui_Minimax_h3_latent_Upscaler/blob/main/LICENSE)

LynnReal's separately licensable original contributions to `reconstruction/` and `detail_lora/` are released under **MIT**. The **MiniMax H3 Community License Agreement** governs MiniMax H3 material and its model derivatives, including the H3-derived reconstruction and detail adaptation and the separately distributed Base and eight-step adapter. [Full license texts](LICENSE) · [Attribution notices](NOTICE)
