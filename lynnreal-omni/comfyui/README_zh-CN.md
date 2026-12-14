# Omni 2 · ComfyUI 原生工作流

[English](README.md) · **简体中文**　|　[权重与路径](WEIGHTS.md) · [全部下载](release/README.md) · [15 秒赛车原片](examples/demo/race_base8_15s.mp4?raw=true)

**用 Agent 直接出片**　[Flash Lite MCP](../agent_mcp_lite/FLASH_zh-CN.md) 生成 3 步或 30 步双图参考视频。[Base 8 Lite MCP](../agent_mcp_lite/README_zh-CN.md) 支持首帧与白模渲染。

如需发挥模型的全部性能，请参考[普通推理脚本](../README_zh-CN.md#快速开始)，使用完整模型包。

| 选择版本 | 适合你的镜头 | 节点、素材和工作流 | 仅工作流 |
|---|---|---|---|
| **Base 8 步生成** | **超强白模参考，超强画质** · 首帧 + 白模，4 秒立体声隧道追车 | [Base 8 安装包](release/Omni2_Base8_ComfyUI.zip?raw=true) | [赛车 JSON](release/Omni2_base8_race_workflow.zip?raw=true) |
| **Flash 3 步生成** | **超快速度，精细画质** · 双图参考，立体声同步生成 | [Flash 安装包](release/Omni2_Flash_ComfyUI.zip?raw=true) | [甲兽 JSON](release/Omni2_flash3_lite_workflow.zip?raw=true) |

## 复制给你的 Agent

```text
请按 https://github.com/LynnReal-AI/LynnReal/blob/main/lynnreal-omni/comfyui/AGENTS.md 安装 ComfyUI 工作流。先选 Base 8 或 Flash 3，报出可选增强权重的额外下载量并询问我，再按选择安装和测试。
```

## Base 8 · 隧道追车

**左侧 · 3D 白模**　|　**右侧 · Base 8 渲染**　·　15 秒同步对比

[![隧道追车，左侧为白模，右侧为 Base 8 成片](examples/demo/race_base8.webp)](examples/demo/race_base8_15s.mp4?raw=true)

**[15 秒原片](examples/demo/race_base8_15s.mp4?raw=true)** · 1024 × 576 · 24 fps · 360 帧 · 原片无声 · [展示片提示词](prompts/race_15s.txt)

**新版工作流默认生成立体声。** [试听 4 秒 MCP 赛车成片](../agent_mcp_lite/release/race_mcp_4s.mp4?raw=true)。需要静音时，断开 **Create Video** 节点的音频输入。

从冷白灯带下的隧道冲上城市高架，枪灰车身、尾翼和贯穿式尾灯来自[首帧图](examples/input/race_first.png)。[白模视频](examples/input/race_whitebox.mp4?raw=true)提供道路结构、构图和车辆运动。白模只经过视频 VAE，Qwen 只接收首帧图和文字。首帧图也经 VAE 编码，用于外观参考和首帧定位。

- **默认 4 秒**　打开 [赛车工作流](workflows/omni2_base8_race_4s.json)，首帧图、白模和[提示词](prompts/race_4s.txt)已连接。保留 8 步、Euler、simple、偏移 12/3 和种子 20261209，点击**运行**即可输出 96 帧。
- **完整 15 秒**　保留同一张首帧图，另将 [`race_whitebox_15s.mp4`](https://huggingface.co/stdstu123/LynnReal-Omni-2-Base-8-ComfyUI/resolve/main/examples/input/race_whitebox_15s.mp4)（HF ❤0、下载 0，最近更新 7 分钟前） 保存到 `ComfyUI/input/`，打开 [15 秒工作流](workflows/omni2_base8_race_15s.json)。展示片使用单独对齐的 15 秒白模。

### 1080p 超分与细节二采

在赛车工作流左上角的 **输出画质** 里切换。金框是单步超分，紫框是三步二采。开启二采会一起开启超分，关闭超分会一起关闭二采。

| 超分 | 二采 | 推理步数 | 赛车输出 |
|---|---|---|---|
| 关 | 关 | 8 | 1024 × 576，默认 |
| 开 | 关 | 8 + 1 | 1920 × 1080，单步重建 |
| 开 | 开 | 8 + 1 + 3 | 1920 × 1080，进一步细化材质 |

增强使用 16∶9 首采结果，直接传递视频潜变量，保留首采音频。两个开关默认关闭。开启前按[权重说明](WEIGHTS.md#base-8-1080p)准备可选文件。

[查看同一段 4 秒赛车首采、精修和二采对比](https://huggingface.co/stdstu123/LynnReal-Omni-2-1080p-Refiner/resolve/main/examples/race_compare.mp4)（当时 HF ❤0、下载 0，最近更新 0 分钟前，2026-12-14 15:18 UTC+8 快照）

### Base 8 · RTX 4090 单卡实测

下表数据采集时关闭了音频解码。同一份 4 秒赛车工作流，48 GB 档比 24 GiB 限额档快 **1 分 24 秒**，两次解码后的 96 帧逐帧一致。下表另列 15 秒展示片和早期 12 秒试片。

| 显存档位 | 片长 | 提交到保存 | 8 步采样 | 进程显存峰值 |
|---|---:|---:|---:|---:|
| **24 GiB¹** | 4 s | 9m 22s | 6m 10s | 21.15 GiB |
| **48 GB** | 4 s | 7m 58s | 6m 06s | 42.71 GiB |
| **24 GiB¹** | **15 s** | **33m 59s** | 30m 24s | **19.34 GiB** |
| **48 GB** | 12 s | 24m 51s | 22m 20s | 43.57 GiB |

[下载实测数据、峰值出现时间与帧哈希 · CSV](release/base8_race_4090.csv)

¹ 测试使用 48 GB 版 RTX 4090。24 GiB 档向 ComfyUI 报告 24 GiB，限制 PyTorch 最多分配 22 GiB。48 GB 档使用显卡实际容量。NVML 每 0.1 秒采样一次生成进程的显存。12 秒试片使用早期提示词。

**全程未使用额外加速插件或推理引擎。** 节点使用内置的 AdaLN 查表、Light VAE、显存自适应分块和 PyTorch 全注意力。欢迎社区尝试 [Tela](https://github.com/sfumato-ai/tela)（★1920，最近更新 34 分钟前） 等加速技术，用同一份 4 秒工作流分享耗时、峰值显存和画面对比。

## Flash 3 · 只需 3 步，生成超高画质有声视频

两张图分别提供甲兽与平台、直升机。用文字安排镜头，只需 3 步完成 H3 架构的音视频联合推理。

[![深海甲兽 · 点击播放带声音的 15 秒原片](examples/demo/flash3.gif)](examples/demo/deepsea_flash3_15s.mp4?raw=true)

[深海甲兽 · 15 秒原片](examples/demo/deepsea_flash3_15s.mp4?raw=true) · 1792 × 768 · 24 fps · 双声道 · [提示词原文](prompts/deepsea.txt)

Flash 安装包同时提供 [Flash 30 工作流](release/Omni2_flash30_lite_workflow.zip?raw=true)。切换时选择对应的扩散权重，其他文件共用。

### Flash 3 / 30 · 可选单步 1080p 超分

打开双图参考工作流上方的 **1080p 超分** 开关，金框亮起。Flash 3 共 4 步，Flash 30 共 31 步。超分直接读取首采视频潜变量，沿用首采立体声音轨。默认关闭，保留原尺寸。

| 首采画幅 | 首采示例 | 开启后 |
|---|---|---|
| 21∶9 | 1792 × 768 | 2520 × 1080 |
| 16∶9 | 1024 × 576 | 1920 × 1080 |

使用[单步重建权重和潜空间放大器](WEIGHTS.md#base-8-1080p)。Flash 无需 Base 8 Lite 和二采文件。Base 8 与 Flash 在主存充足时自动后台预读重建权重。共享存储繁忙时可在启动前设置 `LYNNREAL_PREFETCH=0` 关闭预读。

## 安装和路径

1. 解压所选安装包，将 `custom_nodes`、`input`、`user` 合并到 ComfyUI 根目录。保留已有工作流。
2. 按[权重清单](WEIGHTS.md)下载对应扩散模型、Qwen、Light VAE 和音频 VAE。Base 8 已集成 8 步蒸馏权重。
3. 重启 ComfyUI，在工作流面板打开 `omni2_base8_race_4s` 或 `omni2_flash3_lite_reference`，点击**运行**。输出位于 `output/video/Omni2`。

**安装时先看显存。** 解压后，在 ComfyUI 根目录用运行它的 Python 执行下面的命令，查看每张可见显卡的总显存和空闲显存。

```bash
python custom_nodes/ComfyUI-LynnReal-Omni2-Native/check_gpu.py
```

先用默认显存管理。超过 24 GiB 时，节点根据实际余量放大投影分块，空间充足时一次计算全部查询。24 GiB 及以下每次最多处理 8192 行查询。两种路径都保留全部键值。Agent 可加 `--json` 读取检测结果。

### Flash · 换成你的镜头

| Picture 1 · 甲兽与平台 | Picture 2 · 直升机 |
|---|---|
| ![甲兽和受损平台](examples/input/deepsea_Picture1_platform_destroyed.png) | ![直升机](examples/input/deepsea_Picture2_aircraft.png) |

替换两张图片，按图号修改提示词，用文字描述运镜。要先试短片，将 **Duration · seconds** 改成 5。示例种子为 777。保留对应步数、Euler、simple、denoise 1.0、视频偏移 12 与音频偏移 3。

### Flash · 4090 实测

单张 48 GB 版 RTX 4090，1792 × 768，双图参考。全程从提交算到保存，进程峰值由 NVML 约每 0.1 秒采样。

| 版本 | 时长 | 全程 | 采样 | 进程显存峰值 |
|---|---:|---:|---:|---:|
| **Flash 3** | 5 s | 3m 15s | 1m 26s | 19.06 GiB |
| **Flash 3** | 15 s | **8m 42s** | 5m 57s | **17.94 GiB** |
| Flash 30 | 5 s | 16m 00s | 14m 58s | 15.75 GiB |
| Flash 30 | 15 s | 1h 03m 06s | 1h 00m 44s | 20.18 GiB |

四次运行均限制 PyTorch 分配量为 22 GiB。Flash 3 两条及 Flash 30 的 5 秒样例向工作流报告 24 GiB 总量。Flash 30 的 15 秒样例设置 26 GiB 显存预留，使用去重前的查表文件，展开后的向量与发布版逐值一致。缓存和卸载状态会影响总耗时与峰值。

测试环境为 Linux、Python 3.12、PyTorch 2.7.1 + CUDA 12.6，主程序版本 0.35.0（`29dcf48d`）。24 GiB 显卡遇到显存不足时可临时加上 `--disable-dynamic-vram --disable-cuda-malloc --reserve-vram 2`，并设置 `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`。预留足够系统内存用于模型卸载。

[API 工作流](workflows/api) · [全部下载](release/README.md)

## TODO

- [x] Base 8 · 首帧与白模参考生成
- [ ] Base 30 · 30 步原生工作流

喜欢这个工作流，欢迎在[项目首页](../../)点亮 **Star**。

*GitHub / HF · 2026-12-13 14:56 UTC+8 快照 · snapshot*
