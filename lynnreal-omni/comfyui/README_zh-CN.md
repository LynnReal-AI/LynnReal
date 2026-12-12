# Omni 2 Flash 3 · 只需 3 步，生成超高画质有声视频

[English](README.md) · **简体中文**　|　[下载节点和工作流](release/Omni2_Flash_ComfyUI.zip?raw=true) · [直接下载权重](WEIGHTS.md) · [观看 15 秒原片](examples/demo/deepsea_flash3_15s.mp4?raw=true)

**首选 Flash 3。** 在 ComfyUI 里用 3 步完成 H3 架构的音视频联合推理。给出甲兽与平台、直升机两张图，再用文字安排镜头。从甲壳上的水光到直升机穿过烟尘，画面与立体声一次生成。

## 复制给你的 Agent

```text
请按 https://github.com/LynnReal-AI/LynnReal/blob/main/lynnreal-omni/comfyui/AGENTS.md 安装 Flash 3，下载权重并跑通 5 秒示例。
```

[![深海甲兽 · 点击播放带声音的 15 秒原片](examples/demo/flash3.gif)](examples/demo/deepsea_flash3_15s.mp4?raw=true)

**深海甲兽** · Flash 3 实际输出片段 · [完整 MP4](examples/demo/deepsea_flash3_15s.mp4?raw=true) · 1792 × 768 · 24 fps · 15 秒 · 双声道 · [提示词原文](prompts/deepsea.txt)

> [!IMPORTANT]
> **重磅预告｜单步 1080p Refiner 即将上线。** 一步细化首采视频，输出 1080p。

## 选择工作流

| 推荐顺序 | 下载工作流 JSON | 采样 | 扩散模型单文件 |
|---|---|---:|---:|
| 1 · **Flash 3** | [双图参考](release/Omni2_flash3_lite_workflow.zip?raw=true) | 3 步 | 20.00 GiB |
| 2 · **Flash 30** | [双图参考](release/Omni2_flash30_lite_workflow.zip?raw=true) | 30 步 | 23.78 GiB |

两版共用参考图、提示词、Qwen 编码器和音视频 VAE。Flash 采用 W8A8 主干投影、BF16 低秩分支和固定时间步 AdaLN 查表。Lite 单文件包含主干和配套投影。切换版本时用对应的工作流和权重。

如果这个工作流对你有帮助，欢迎在[项目首页](../../)点亮 **Star**。

## 安装和路径

1. 下载并解压[安装包](release/Omni2_Flash_ComfyUI.zip?raw=true)，将包内的 `custom_nodes`、`input`、`user` 合并到 ComfyUI 根目录。包中已放好两张示例图和两套工作流。
2. 按[权重清单](WEIGHTS.md)准备 Flash 3 扩散模型和三个共用文件。已装过 1.0 的用户可复用同名编码器、Light VAE 和音频 VAE。
3. 重启 ComfyUI，打开工作流面板中的 `omni2_flash3_lite_reference`，点击**运行**。也可以直接拖入[工作流 JSON](workflows/omni2_flash3_lite_reference.json)。输出位于 `output/video/Omni2`。

### 换成你的镜头

| Picture 1 · 甲兽与平台 | Picture 2 · 直升机 |
|---|---|
| ![甲兽和受损平台](examples/input/deepsea_Picture1_platform_destroyed.png) | ![直升机](examples/input/deepsea_Picture2_aircraft.png) |

替换两张图片，按图号修改提示词，用文字描述运镜。要先试短片，将 **Duration · seconds** 改成 5。示例种子为 777。保留对应步数、Euler、simple、denoise 1.0、视频偏移 12 与音频偏移 3。

### 4090 实测

单张 48 GB 版 RTX 4090，1792 × 768，双图参考。全程从提交算到保存，进程峰值由 NVML 约每 0.1 秒采样。

| 版本 | 时长 | 全程 | 采样 | 进程显存峰值 |
|---|---:|---:|---:|---:|
| **Flash 3** | 5 s | 3m 15s | 1m 26s | 19.06 GiB |
| **Flash 3** | 15 s | **8m 42s** | 5m 57s | **17.94 GiB** |
| Flash 30 | 5 s | 16m 00s | 14m 58s | 15.75 GiB |
| Flash 30 | 15 s | 1h 03m 06s | 1h 00m 44s | 20.18 GiB |

四次运行均限制 PyTorch 分配量为 22 GiB。Flash 3 两条及 Flash 30 的 5 秒样例向工作流报告 24 GiB 总量。Flash 30 的 15 秒样例设置 26 GiB 显存预留，使用去重前的查表文件，展开后的向量与发布版逐值一致。缓存和卸载状态会影响总耗时与峰值。

测试环境为 Linux、Python 3.12、PyTorch 2.7.1 + CUDA 12.6，主程序版本 0.35.0（`29dcf48d`）。24 GiB 显存配置可用 `--disable-dynamic-vram --disable-cuda-malloc --reserve-vram 2`，并设置 `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`。预留足够系统内存用于模型卸载。

[API 工作流](workflows/api) · [白模渲染、原生脚本桥接与 1080p 二采](BRIDGE_zh-CN.md) · [全部下载](release/README.md)

## TODO

- [ ] Base 8 · 8 步蒸馏版原生工作流
- [ ] Base 30 · 30 步原生工作流
