# Flash Lite MCP

[English](FLASH.md) · **简体中文** · [下载安装包](release/LynnReal-Flash-Lite-MCP.zip?raw=true) · [SHA-256](release/LynnReal-Flash-Lite-MCP.zip.sha256)

**首选 Flash 3。** 用 3 步生成带立体声的视频，支持文生视频、首帧生成和 1–9 张图片参考。Flash 30 使用独立权重，运行完整的 30 步采样。两版都能由 Agent 直接调用，无需启动网页。

如需发挥模型的全部性能，请参考[普通推理脚本](../README_zh-CN.md#快速开始)，使用完整模型包。

## 复制给你的 Agent

```text
从 https://raw.githubusercontent.com/LynnReal-AI/LynnReal/main/lynnreal-omni/agent_mcp_lite/release/LynnReal-Flash-Lite-MCP.zip 安装 Flash 3 Lite MCP，先按 AGENTS.md 报额外下载量并询问是否安装增强权重，复用已有权重，接入 Codex，跑自带的 5 秒深海甲兽双图示例，返回成片和耗时。
```

## 选择版本

| 版本 | 安装参数 | 权重总大小 | 工具前缀 |
|---|---|---:|---|
| **Flash 3** | `--variant flash3` | 38.77 GiB | `flash3_lite_` |
| Flash 30 | `--variant flash30` | 42.55 GiB | `flash30_lite_` |

两版共用 Qwen、Light VAE 和音频 VAE。每次安装只下载所选主模型及缺失的公共文件。每个版本单独注册、排队和驻留。权重总大小指磁盘空间。

## 安装

在 Linux 或 WSL2 的 NVIDIA GPU 主机准备 Python 3.12、venv、FFmpeg（含 libx264）、ffprobe 和 Codex CLI。默认推理环境使用 PyTorch 2.7.1、CUDA 12.6。解压到长期保留的目录，在包含 `agent_mcp_lite` 的目录下运行。

```bash
python3.12 agent_mcp_lite/install.py --variant flash3 --download --codex
```

- 用已有模型时加 `--models /data/ComfyUI/models`，该目录下应有 `diffusion_models`、`text_encoders` 和 `vae`。已有 Base 8 默认安装可指定 `--models ~/.lynnreal/base8-lite/models`。新下载的权重自动校验 SHA-256，添加 `--verify` 可检查已有文件。
- 安装 Flash 30 时将命令里的 `flash3` 换成 `flash30`。两个 Flash 版本默认共用 `~/.lynnreal/models`。可通过 `--gpu 1` 选择单卡。两版使用同一张卡时，先调用当前版本的 `unload` 工具释放显存。
- 用其他客户端时省略 `--codex`，将 `~/.lynnreal/flash3-lite/mcp.json` 中的服务条目合并到客户端配置。安装后保留解压目录。远程部署时在 GPU 主机安装，客户端通过 SSH 标准输入输出调用该配置中的 Python 和参数。

## 深海甲兽双图参考

**[观看 Flash 3 的 5 秒实测成片](release/deepsea_flash3_mcp_5s.mp4?raw=true)** · 单张 RTX 4090 48 GB 冷启动用时 192.90 秒，包含模型加载、采样和成片校验。输出 120 帧和 32 kHz 立体声。

| 图 1 · 甲兽与受损平台 | 图 2 · 直升机 |
|---|---|
| ![甲兽与平台](../comfyui/examples/input/deepsea_Picture1_platform_destroyed.png) | ![直升机](../comfyui/examples/input/deepsea_Picture2_aircraft.png) |

安装器将两张图和[原始提示词](../comfyui/prompts/deepsea.txt)放入输入目录下的 `flash_lite_deepsea/`。示例沿用原工作流的图序、种子 777、1792×768、24 fps、Euler、simple 调度和视频/音频偏移 12/3。默认生成 5 秒，完整示例加 `--seconds 15`。

```bash
~/.lynnreal/flash3-lite/mcp/bin/python agent_mcp_lite/smoke.py --variant flash3
~/.lynnreal/flash3-lite/mcp/bin/python agent_mcp_lite/smoke.py --variant flash3 --render
```

第一条验证连接、模型与素材，第二条实际出片。测试 Flash 30 时同时替换 Python 路径和版本参数。自定义部署用 `--home` 指定安装目录，复用 SDK 时改用相应的 Python。

## 可选单步 1080p

给安装命令的 `--download` 加上 `--enhancement refiner`，下载约 40.85 GB 的共享精修文件。安装时 Agent 会先报告实际增量并询问选择。

在 `flash3_lite_submit` 或 `flash30_lite_submit` 中传入 `enable_1080p=true`。默认关闭。21∶9 输出 2520 × 1080，16∶9 输出 1920 × 1080，保留首采音频。总步数分别为 4 和 31。

在模型目录的 `diffusion_models/omni2_1080p/` 放入 `omni2_refiner.safetensors`、`minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors` 和 `provenance.json`。两个 Flash 版本共用这些文件。用对应的 `lite_info` 查看 `missing_1080p`。自测命令追加 `--enable-1080p`，再加 `--render` 出片。主存充足时自动预读，可设置 `LYNNREAL_PREFETCH=0` 后重启推理进程关闭。

## Agent 调用

先用 `flash3_lite_info` 查看 GPU、模型、步数、输入和输出目录。将图片放到输入目录，再调用 `flash3_lite_submit`。以下是文生视频请求示例。

```json
{"prompt":"清晨的薄雾掠过海面，镜头缓慢推近一座白色灯塔，海浪声渐强。","seconds":5,"width":896,"height":384,"seed":777}
```

- 用 `first_frame` 指定首帧，或用 `image_refs` 按提示词中的图号传入图片路径列表。路径相对于输入目录。时长 1–15 秒，宽高为 32 的倍数，像素总数不超过 1792×768。
- 默认保留提示词原文并生成立体声。可设置 `generate_audio=false` 静音，`rewrite=true` 套用本地提示词模板，`dry_run=true` 仅预检。
- 保存返回的 `job_id`，用 `flash3_lite_status` 查询。状态为 `completed` 时读取 `video`、`receipt` 和 `elapsed_s`。用 `flash3_lite_jobs` 找回任务，`flash3_lite_cancel` 取消任务。
- 模型默认无限驻留。用 `flash3_lite_unload` 在队列清空后释放显存。安装时设置 `--idle-seconds 0` 可在队列清空后自动退出。
