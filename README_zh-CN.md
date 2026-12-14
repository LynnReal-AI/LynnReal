<h1 align="center">LynnReal</h1>

<p align="center"><strong>可控音视频生成、世界交互与本地创作</strong></p>

LynnReal 是一个开源多模态视频生成与交互项目，包含 [LynnReal-Omni 2](lynnreal-omni/README_zh-CN.md) 和 [LynnReal-Hand](lynnreal-hand/README_zh-CN.md) 两大模型系列，以及本地影视创作平台 [Drama Platform](drama-platform/README_zh-CN.md)。

**LynnReal-Omni 2** 支持最长 15 秒的 1080p 音视频联合生成，覆盖多模态参考、[姿态控制](lynnreal-omni/README_zh-CN.md#任务)、白模渲染、[流式生成](lynnreal-omni/README_zh-CN.md#连续生成)与视频编辑。Flash 版本仅需 **3 步推理**即可生成高质量有声视频。

<p align="center">
  Omni 支持本地 <a href="#开始使用">MCP</a> 和 <a href="lynnreal-omni/comfyui/README_zh-CN.md">ComfyUI</a>。让 Agent 按 <a href="AGENTS.md"><strong>AGENTS.md</strong></a> 安装。
</p>

<p align="center">
  <a href="README.md">English</a> ·
  <a href="#演示">演示</a> ·
  <a href="#模型与权重">权重</a> ·
  <a href="#评测与复现">评测</a> ·
  <a href="#论文与引用">论文</a>
</p>

<a id="演示"></a><a id="demo"></a><a id="lynnreal-omni-2"></a>

![LynnReal-Omni 2 的 Standard、Flash 和 1080p 工作流](lynnreal-omni/docs/assets/readme-banner.svg)

[![左侧为 3D 白模，右侧为 Base 8 渲染的隧道追车](lynnreal-omni/comfyui/examples/demo/race_base8.webp)](lynnreal-omni/comfyui/examples/demo/race_base8_15s.mp4?raw=true)

<p align="center">
  <strong>左侧 3D 白模 → 右侧 Base 8</strong> · <a href="lynnreal-omni/comfyui/README_zh-CN.md#base-8--隧道追车">15 秒赛车工作流</a>
</p>

https://github.com/user-attachments/assets/c0742908-d1b8-4c47-9a5c-a5bfc47fdd4c

<p align="center"><a href="lynnreal-omni/lynnreal-omni-2-demo.mp4">下载完整演示</a> &nbsp;·&nbsp; 1080p &nbsp;·&nbsp; 3 分 46 秒</p>

## 开始使用

> [!IMPORTANT]
> 在 Codex 中发送下面这句话。[安装指引](AGENTS.md)会先让你选择版本，默认推荐 Base 8，再询问是否下载 1080p 精修等可选权重。
>
> ```text
> 帮我安装 LynnReal Omni 2。
> ```
>
> **[Base 8 Lite MCP](lynnreal-omni/agent_mcp_lite/README_zh-CN.md)** · 首帧配合白模控制画面与运动。[下载安装包](lynnreal-omni/agent_mcp_lite/release/LynnReal-Base8-Lite-MCP.zip?raw=true) · [复制安装提示词](lynnreal-omni/agent_mcp_lite/README_zh-CN.md#复制给你的-agent) · [观看 4 秒赛车](lynnreal-omni/agent_mcp_lite/release/race_mcp_4s.mp4?raw=true)
>
> **[Flash Lite MCP](lynnreal-omni/agent_mcp_lite/FLASH_zh-CN.md)　让 Agent 直接生成有声视频**
>
> **[下载 Flash 3 / 30](lynnreal-omni/agent_mcp_lite/release/LynnReal-Flash-Lite-MCP.zip?raw=true)** · [复制安装提示词](lynnreal-omni/agent_mcp_lite/FLASH_zh-CN.md#复制给你的-agent) · 默认 3 步，支持文生视频、首帧和多图参考。[深海甲兽双图示例](lynnreal-omni/agent_mcp_lite/FLASH_zh-CN.md#深海甲兽双图参考)
>
> 如需发挥模型的全部性能，请参考[普通推理脚本](lynnreal-omni/README_zh-CN.md#快速开始)，使用完整模型包。

**[ComfyUI 原生工作流](lynnreal-omni/comfyui/README_zh-CN.md)** · [Base 8 步 · 超强白模参考，超强画质](lynnreal-omni/comfyui/examples/demo/race_base8_15s.mp4?raw=true) · [Flash 3 步 · 超快速度，精细画质](lynnreal-omni/comfyui/examples/demo/deepsea_flash3_15s.mp4?raw=true) · [下载安装包](lynnreal-omni/comfyui/release/README.md) · [1080p 单步精修与 Base 8 三步二采](lynnreal-omni/comfyui/WEIGHTS.md#base-8-1080p)已支持 ComfyUI 和 MCP。

[复制 ComfyUI 安装提示词](lynnreal-omni/comfyui/README_zh-CN.md#复制给你的-agent)

[在本机部署](#在本机浏览器生成视频) · [运行命令](#快速开始) · [手物交互示例](#lynnreal-hand)

### 可控音视频生成、手物交互与本地创作

LynnReal 提供两种视频模型和一个本地创作工作台。Omni 2 可以用文本和参考素材生成有声视频，也能按姿态、白模或编辑指令控制画面。Hand 用手部动作与相机轨迹控制交互过程。Drama Platform 把 Omni 2 接入浏览器画布，让素材、分镜和生成结果保存在同一项目里。

**Omni 2 支持最长 15 秒的 1080p 连续生成。** 适用模式包括文生视频（T2V）、单图 TI2V、混合参考、身体与手部姿态控制和白模渲染。 [15 秒 1080p 采样命令](lynnreal-omni/README_zh-CN.md#15-秒-1080p-连续生成)

| 我想做什么 | 使用哪个项目 | 从这里开始 |
| --- | --- | --- |
| 生成有声视频，按参考图、动作视频或白模控制镜头，或者编辑原视频 | **LynnReal-Omni 2** | [模型说明](lynnreal-omni/README_zh-CN.md) · [推理参数](lynnreal-omni/docs/inference.md) |
| 指定手如何抓取、摆放或操作物体，并控制相机视角 | **LynnReal-Hand** | [中文文档](lynnreal-hand/README_zh-CN.md) · [七组输入与输出](lynnreal-hand/examples/README_zh-CN.md) |
| 在本机画布上导入素材、生成镜头，或用 Agent 和 Blender 制作短剧 | **Drama Platform** | [本机部署](drama-platform/README_zh-CN.md#本机部署) · [创作与 3D 渲染](drama-platform/README_zh-CN.md#创作与-3d-渲染) |

## LynnReal-Hand

![LynnReal-Hand 的手物交互示例](lynnreal-hand/assets/teaser-v2.jpg)

每组示例附带首帧、文本、手部视频、相机位姿和两套模型的生成结果，可用同一组输入重跑。

| 示例 | 输入记录 | Base | Fast |
| --- | --- | --- | --- |
| 瓶体抓取与放置 | [输入](lynnreal-hand/examples/01/example.json) | [视频](lynnreal-hand/examples/01/base.mp4) | [视频](lynnreal-hand/examples/01/fast.mp4) |
| 宠物互动 | [输入](lynnreal-hand/examples/05/example.json) | [视频](lynnreal-hand/examples/05/base.mp4) | [视频](lynnreal-hand/examples/05/fast.mp4) |
| 黏土塑形 | [输入](lynnreal-hand/examples/06/example.json) | [视频](lynnreal-hand/examples/06/base.mp4) | [视频](lynnreal-hand/examples/06/fast.mp4) |

[中文文档](lynnreal-hand/README_zh-CN.md) · [完整演示](lynnreal-hand/assets/demo.mp4) · [全部七组示例](lynnreal-hand/examples/README_zh-CN.md)

## 模型与权重

### Omni 2

Omni 2 在同一次采样中生成视频与立体声音轨。可按任务单独提供首尾帧、角色外观、参考音频、动作或结构。连续生成会在相邻窗口复用重叠状态，1080p 流程可基于已有草稿重建和再生成。 [参考输入与提示词写法](lynnreal-omni/docs/inference.md)

| 模型 | 采样 | 适用方式 | 权重与说明 |
| --- | --- | --- | --- |
| **Standard Base** | BF16 · 30 步 | 标准 DiT，也作为八步 LoRA 和 1080p 再生成的底模 | [Hugging Face](https://huggingface.co/stdstu123/LynnReal-Omni-2-base) |
| **Standard 八步 LoRA** | BF16 · 8 步 | 在同级 Base 上运行，随包提供复现所用的投影数据 | [Hugging Face](https://huggingface.co/stdstu123/Lynnreal-Omni-2-8-step-distil-lora) |
| **Flash** | W8A8 · 30 步 | 使用独立的 Flash 权重进行低精度推理 | [Hugging Face](https://huggingface.co/stdstu123/Lynnreal-Omni-2-flash) |
| **Flash 三步蒸馏** | W8A8 · 3 步 | 减少去噪次数，适合快速迭代 | [Hugging Face](https://huggingface.co/stdstu123/Lynnreal-Omni-2-flash-3-step-distil) |
| **1080p Regenerate** | 默认 1 步重建 + 3 步再生成 | 将标准模型生成的草稿再生成到 1080p，沿用草稿音频 | [Hugging Face](https://huggingface.co/stdstu123/Lynnreal-Omni-2-upscale-Regenerate) |
| **Director** | NVFP4 与 FP8 混合精度 | 用于分镜编排、视觉复核和生成提示词 | [Hugging Face](https://huggingface.co/stdstu123/qwen3.8-27B-Director-W4A4-W8A8) |

Drama Platform 的下载面板预设 Base、八步 LoRA 和 Flash 的 Hugging Face 仓库，也可扫描导入已有完整权重。 [下载与本地导入](drama-platform/README_zh-CN.md#下载或导入模型)

### Hand

Hand 用首帧和文本设定初始场景，用手部动作和相机轨迹指定抓取、释放、双手协作等行为。Base 使用双向采样，Fast 每块用三步因果采样并复用历史上下文。 [权重布局](lynnreal-hand/docs/weights.md) · [手部与相机数据准备](lynnreal-hand/docs/data.md)

| 模型 | 采样或用途 | 默认输出 | 下载 |
| --- | --- | --- | --- |
| **LynnReal-Hand-Base** | 33B 双向生成，默认 30 步 | 1344 × 768 | [Hugging Face](https://huggingface.co/shaohao011/LynnReal-Hand-Base-1.0) |
| **LynnReal-Hand-Fast** | 33B 因果生成，三步采样，保留首帧锚点 | 960 × 540 | [Hugging Face](https://huggingface.co/shaohao011/LynnReal-Hand-Fast-preview) |
| **Ultra-Fast-VAE** | Fast 使用的视频解码器 | 随 Fast 流程配置 | [Hugging Face](https://huggingface.co/shaohao011/LynnReal-ultra-fast-vae-1.0) |

HandiVid v1 提供 H3 预编码的手物交互训练数据。分片包含视频与手部条件、首帧和相机等对齐信息，并配有数据读取示例。 [下载数据集](https://huggingface.co/datasets/shaohao011/handivid) · [H3 数据格式](https://huggingface.co/datasets/shaohao011/handivid/blob/main/v1/h3/README.md)

<a id="快速开始"></a>

## 本机部署与命令行

### 在本机浏览器生成视频

从本仓库根目录进入 `drama-platform`。Linux 运行下面的命令，Windows 双击 `drama-platform/deploy.cmd`，通过 WSL 2 的 Ubuntu 启动。

```bash
cd drama-platform
bash deploy.sh --check
bash deploy.sh
```

1. 打开浏览器中的本地画布。
2. 在 **模型** 面板下载 Omni 2 权重，或用 **本地模型 → 重新扫描** 导入已下载的完整模型。
3. 等视频服务就绪，试生成一段 **540p、4 秒** 的文生视频。随后可上传图片、音频和视频作为条件，或者导入 ComfyUI 工作流。

**创作**页提供 Agent 和 **3D 渲染**。Agent 使用本地 Qwen 与故事 harness 编排分镜，支持审片和补拍。3D 渲染由 Blender 生成场景和机位引导，再用 Base 加八步 LoRA 渲染成片，支持 4–120 秒及自定义风格，可下载 Blender 工程。 [打开本地画布](http://127.0.0.1:8765/) · [依赖与配置](drama-platform/README_zh-CN.md#创作与-3d-渲染)

### 从命令行运行 Omni 2

按运行环境指南准备依赖和 Base 权重。以下命令从仓库根目录运行，生成 96 帧、24 fps 的有声视频。

```bash
cd lynnreal-omni
mkdir -p output
printf '%s\n' '雨后的站台上，一位旅客收起雨伞，远处传来列车进站声。' > output/prompt.txt
bash script/sample/run.sh --task t2v --weights LynnReal-Omni-2-base \
  --prompt-file output/prompt.txt --frames 96 --seed 0 --output output/first.mp4
```

参考素材、视频编辑、连续生成和 1080p 再生成的完整命令见推理手册。 [运行环境](lynnreal-omni/docs/runtime.md) · [任务与命令](lynnreal-omni/docs/inference.md)

### 从命令行运行 Hand

按安装指南安装 CLI 和推理依赖。以下命令选择宠物互动示例，先准备条件，再用 Fast 生成视频。

```bash
cd lynnreal-hand
python scripts/download_weights.py --component fast
lynnreal-hand prepare --config configs/fast.json --weights-root checkpoints \
  --example examples/05/example.json --output outputs/cache/fast/example_05
lynnreal-hand infer --config configs/fast.json --weights-root checkpoints \
  --cache outputs/cache/fast/example_05 --output outputs/fast/example_05.mp4 --seed 42
```

[安装依赖](lynnreal-hand/docs/installation.md) · [Base、Fast 与流式推理](lynnreal-hand/docs/inference.md)

## 评测与复现

以下 GPU 型号用于复现实验。本机网页部署的硬件与依赖要求参见 [Drama Platform 部署指南](drama-platform/README_zh-CN.md#本机部署)。

| 项目 | 已记录的结果 | 复现资料 |
| --- | --- | --- |
| **Hand-Fast** | 单张 H200 在 540p 加速模式下达到 **18.03 FPS**。热启动平均每 17 帧响应 **741 ms** | [计时口径与命令](lynnreal-hand/docs/benchmark.md) |
| **HandWorldBench** | 在手部控制榜单的 500 个案例上，Hand-Base 为 **67.20**，Hand-Fast 为 **61.87** | [榜单](https://embodiedcity.github.io/HandWorldBench/leaderboard.html#hand-conditioned) · [Hand 评测说明](lynnreal-hand/docs/benchmark.md) |

复现 Omni 2 时固定模型包、种子、提示词、输入素材、帧数和运行环境。采样回执记录视频和音频 latent 的摘要，流式任务还会记录分块与重叠状态。 [Omni 2 复现说明](lynnreal-omni/README_zh-CN.md#运行说明)

## 论文与引用

| 研究 | 论文 | BibTeX |
| --- | --- | --- |
| **LynnReal-Omni 2.0** | [Scaling Agentic Multimodal Video Models with a Director LLM for 1080p Film Production and World Interaction](https://arxiv.org/abs/2612.11071) | [引用格式](lynnreal-omni/README_zh-CN.md#lynnreal-omni-20) |
| **LynnReal-Omni 1.0** | [Native multi-modal Video Generation for Agentic Visual Workflows](https://arxiv.org/abs/2609.15863) | [引用格式](lynnreal-omni/README_zh-CN.md#lynnreal-omni-10) |
| **LynnReal-Hand** | [Unlocking World Interaction with Hand Control](https://arxiv.org/abs/2611.21479) | [引用格式](lynnreal-hand/README_zh-CN.md#lynnreal-hand-模型与-ultra-fast-vae) |
| **HandiVid** | [A High-Quality Dataset for Hand-Driven Interactive Video Generation](https://arxiv.org/abs/2611.29693) | [引用格式](lynnreal-hand/README_zh-CN.md#handivid-数据集) |

## 许可与致谢

Omni 2 和 Hand 的 H3 组件适用 MiniMax H3 Community License Agreement。第三方组件和数据各自保留许可条款。 [Omni 许可证](lynnreal-omni/LICENSE) · [Hand 许可证](lynnreal-hand/LICENSE) · [HandiVid 许可证](https://huggingface.co/datasets/shaohao011/handivid/blob/main/LICENSE.md)

Omni 2 和 Hand 的上游组件见各自声明。Drama Platform 的画布保留 Infinite Canvas 的 MIT 许可。 [Omni 声明](lynnreal-omni/NOTICE) · [Hand 声明](lynnreal-hand/NOTICE) · [画布许可证](drama-platform/vendor/canvas/LICENSE) · [平台上游框架](drama-platform/README_zh-CN.md#上游框架与本项目设计)
