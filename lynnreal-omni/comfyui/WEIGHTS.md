# Omni 2 · Weights and paths · 权重与路径

[English guide](README.md) · [中文指南](README_zh-CN.md) · [Agent](AGENTS.md)

Choose **one** diffusion file. Every workflow uses Qwen, Light VAE and the audio VAE for stereo output. The Base 8 Lite file includes its 8-step adapter and fixed-step AdaLN tables.

选择一份扩散模型，再下载 Qwen、Light VAE 和音频 VAE。所有工作流默认输出立体声。Base 8 Lite 已包含 8 步蒸馏分支与固定时间步 AdaLN 查表。

## Diffusion model · 扩散模型

[Omni 2 collection · 模型合集](https://huggingface.co/collections/stdstu123/lynnreal-omni-20)

| Workflow | Save under `ComfyUI/models/diffusion_models/` | Size |
|---|---|---:|
| **Base 8** | [`omni2_base8_lite.safetensors`](https://huggingface.co/stdstu123/LynnReal-Omni-2-Base-8-ComfyUI/resolve/main/diffusion_models/omni2_base8_lite.safetensors?download=true)（HF ❤0、下载 0，最近更新 7 分钟前） | 41.59 GiB |
| **Flash 3** | [`omni2_flash3_lite.safetensors`](https://huggingface.co/stdstu123/LynnReal-Omni-2-Flash-3-ComfyUI/resolve/main/diffusion_models/omni2_flash3_lite.safetensors?download=true)（HF ❤0、下载 0，最近更新 19 小时前） | 20.00 GiB |
| Flash 30 | [`omni2_flash30_lite.safetensors`](https://huggingface.co/stdstu123/LynnReal-Omni-2-Flash-30-ComfyUI/resolve/main/diffusion_models/omni2_flash30_lite.safetensors?download=true)（HF ❤0、下载 0，最近更新 19 小时前） | 23.78 GiB |

SHA-256 · 权重校验值　[Base 8](release/BASE8_SHA256SUMS) · [Flash](release/FLASH_SHA256SUMS)

## Shared files · 共用权重

Save the files under `ComfyUI/models/`. 已有同名文件可直接复用。

| Destination · 保存位置 | Download · 下载 |
|---|---|
| `text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors` | [Qwen3-VL NVFP4](https://huggingface.co/Comfy-Org/MiniMax-H3/resolve/main/text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors)（HF ❤2,820、下载 33,470,645，最近更新 27 天前） |
| `vae/lynnreal_omni_light_vae_fp16.safetensors` | [Light VAE · 26 layers](https://huggingface.co/stdstu123/LynnReal-Onmi-beta-0.1/resolve/main/comfyui/models/vae/lynnreal_omni_light_vae_fp16.safetensors)（HF ❤35、下载 261，最近更新 81 天前） |
| `vae/minimax_h3_audio_vae_fp32.safetensors` | [Stereo · 音频 VAE](https://huggingface.co/Comfy-Org/MiniMax-H3/resolve/main/vae/minimax_h3_audio_vae_fp32.safetensors)（HF ❤2,820、下载 33,470,645，最近更新 27 天前） |

## Flash · Optional conversion · 可选的原始权重转换

Use the [Flash 3 source](https://huggingface.co/stdstu123/Lynnreal-Omni-2-flash-3-step-distil)（HF ❤1、下载 86，最近更新 4 天前） or [Flash 30 source](https://huggingface.co/stdstu123/Lynnreal-Omni-2-flash)（HF ❤1、下载 80，最近更新 4 天前）. Only the matching `transformer/` folder is required. Keep its parent directory name. Run the following from your ComfyUI directory using its Python environment and a CUDA GPU. The converter temporarily stores one full model in the output directory.

按版本下载对应的 `transformer/` 子目录，保留上级目录名。在 ComfyUI 根目录用其 Python 和 CUDA 显卡运行。转换时在输出目录临时保存一份完整模型。

```text
releases/
  Lynnreal-Omni-2-flash-3-step-distil/transformer/
  Lynnreal-Omni-2-flash/transformer/
```

```bash
python custom_nodes/ComfyUI-LynnReal-Omni2-Native/convert_lite.py models flash3 --from-release releases
```

For Flash 30, replace `flash3` with `flash30`. If you have already converted the full diffusion and projection files, omit `--from-release releases`.

Flash 30 将命令中的 `flash3` 换为 `flash30`。已有完整转换版扩散主干及配套投影时，去掉 `--from-release releases`。

The converter precomputes the exact AdaLN rows for the supported schedules and includes the low-rank branch before deduplication. Keep the shifts at 12 for video and 3 for audio.

转换器按采样时间步计算含低秩分支的 AdaLN，逐行去重。视频与音频时间偏移分别保留 12 和 3。

*HF statistics snapshot · 数据快照 2026-12-13 14:56（Asia/Shanghai）*

<a id="base-8-1080p"></a>

## Base 8 and Flash · 1080p

**Optional · 默认关闭**　Flash 3、Flash 30 和 Base 8 共用单步精修，含放大器共 **40.85 GB**。Base 8 三步二采再加 **78.73 MB**，合计 **40.93 GB**。文件存入 `models/diffusion_models/omni2_1080p/`。已装精修时可以直接补齐二采。

Run the helper from the ComfyUI root with the same Python used by the app. The first command reports missing bytes offline. Choose one download command. Use `flash3` or `flash30` for Flash and select only `refiner`. Base 8 supports both. The second pass includes the Refiner. All switches stay off until enabled.

在安装根目录用运行节点的 Python 执行。第一行只检查本地文件，后两行按需选一条。Flash 请将 `base8` 换为 `flash3` 或 `flash30`，只选 `refiner`。使用 `huggingface_hub` 下载并校验 SHA-256。

```bash
python custom_nodes/ComfyUI-LynnReal-Omni2-Native/enhancements.py --models models --variant base8
python custom_nodes/ComfyUI-LynnReal-Omni2-Native/enhancements.py --models models --variant base8 --download refiner
python custom_nodes/ComfyUI-LynnReal-Omni2-Native/enhancements.py --models models --variant base8 --download second
```

[1080p 精修与二采权重 · Weights and racing comparison](https://huggingface.co/stdstu123/LynnReal-Omni-2-1080p-Refiner)（当时 HF ❤0、下载 0，最近更新 0 分钟前，2026-12-14 15:18 UTC+8 快照）

| Stage / 阶段 | File | Size |
|---|---|---:|
| 1-step Refiner / 单步重建 | `omni2_refiner.safetensors` | 40.16 GB |
| Latent lift / 潜空间放大 | `minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors` + `provenance.json` | 691 MB |
| 3-step second pass / 三步二采 | `omni2_second.safetensors` | 78.7 MB |

### Convert from source · 自行转换（可选）

Run these commands in the source tree's `comfyui` directory. Set `RELEASE` to the directory containing the original Base, 8-step distillation and upscale packages. Skip the first conversion when the full Base and Base 8 files already exist. 在源码的 `comfyui` 目录执行。将 `RELEASE` 设为原始模型包的上级目录，已有完整版转换文件时跳过第一条 Python 命令。

```bash
NODES=custom_nodes/ComfyUI-LynnReal-Omni2-Native
RELEASE=/path/to/releases
FULL_MODELS=/path/to/full-conversion
MODELS=/path/to/ComfyUI/models
python "$NODES/convert.py" "$RELEASE" "$FULL_MODELS" base base8
python "$NODES/convert_refiner.py" "$FULL_MODELS" "$RELEASE/Lynnreal-Omni-2-upscale-Regenerate" --output "$MODELS"
```

`FULL_MODELS` is temporary conversion storage. `MODELS` is the models directory shared with the runtime. To build just one component add `--stage refiner` or `--stage second`.

`FULL_MODELS` 存放中间转换文件，`MODELS` 指向运行时使用的模型目录。单独转换可加 `--stage refiner` 或 `--stage second`。重建保留 50 层的全部 300 个 BF16 矩阵，只预计算固定时间步的 AdaLN。二采复用 Base 8，附带专用时间表和原始细节适配器。
