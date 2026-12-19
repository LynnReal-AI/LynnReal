<p align="center">
  <img src="docs/assets/readme-banner.svg" alt="LynnReal Omni 2，支持 Standard 30 步与 8 步、Flash 30 步与 3 步，以及原生 1080p 再生成。" width="100%">
</p>

[English](README.md) · **简体中文**

<p align="center">
  <strong>有声视频生成、多模态控制与视频编辑</strong>
</p>

<p align="center">
  <a href="https://arxiv.org/abs/2612.11071">论文</a> &nbsp;·&nbsp;
  <a href="#简介">简介</a> &nbsp;·&nbsp;
  <a href="#功能概览">功能概览</a> &nbsp;·&nbsp;
  <a href="#模型">模型</a> &nbsp;·&nbsp;
  <a href="#快速开始">快速开始</a> &nbsp;·&nbsp;
  <a href="#任务">任务</a> &nbsp;·&nbsp;
  <a href="#使用指南">使用指南</a> &nbsp;·&nbsp;
  <a href="#发布进度">发布进度</a> &nbsp;·&nbsp;
  <a href="CHANGELOG.md">更新记录</a> &nbsp;·&nbsp;
  <a href="#开发团队">开发团队</a> &nbsp;·&nbsp;
  <a href="#致谢">致谢</a> &nbsp;·&nbsp;
  <a href="#引用">引用</a>
</p>

> [!IMPORTANT]
> 在 Codex 中发送下面这句话。[安装指引](../AGENTS.md)会先让你选择版本，默认推荐 Base 8，再询问是否下载 1080p 精修等可选权重。
>
> ```text
> 帮我安装 LynnReal Omni 2。
> ```
>
> **[Base 8 Lite MCP](agent_mcp_lite/README_zh-CN.md)** · 首帧配合白模控制画面与运动。[下载安装包](agent_mcp_lite/release/LynnReal-Base8-Lite-MCP.zip?raw=true) · [复制安装提示词](agent_mcp_lite/README_zh-CN.md#复制给你的-agent) · [观看 4 秒赛车](agent_mcp_lite/release/race_mcp_4s.mp4?raw=true)
>
> **[Flash Lite MCP](agent_mcp_lite/FLASH_zh-CN.md)　让 Agent 直接生成有声视频**
>
> **[下载 Flash 3 / 30](agent_mcp_lite/release/LynnReal-Flash-Lite-MCP.zip?raw=true)** · [复制安装提示词](agent_mcp_lite/FLASH_zh-CN.md#复制给你的-agent) · 默认 3 步，支持文生视频、首帧和多图参考。[深海甲兽双图示例](agent_mcp_lite/FLASH_zh-CN.md#深海甲兽双图参考)
>
> 如需发挥模型的全部性能，请参考[普通推理脚本](./README_zh-CN.md#快速开始)，使用完整模型包。
>
> **[ComfyUI 原生工作流](comfyui/README_zh-CN.md)** · [Base 8 步 · 超强白模参考，超强画质](comfyui/examples/demo/race_base8_15s.mp4?raw=true) · [Flash 3 步 · 超快速度，精细画质](comfyui/examples/demo/deepsea_flash3_15s.mp4?raw=true) · [下载安装包](comfyui/release/README.md) · [1080p 单步精修与 Base 8 三步二采](comfyui/WEIGHTS.md#base-8-1080p)已支持 ComfyUI 和 MCP。
> [复制 ComfyUI 安装提示词](comfyui/README_zh-CN.md#复制给你的-agent)
>
> **使用原生单 GPU 启动脚本时**，请保留模型包的完整组件。八步适配器和 1080p 再生成包依赖同级的 Base 目录。详见[模型](#模型)和[运行说明](#运行说明)。

**连续生成支持 1080p、最长 15 秒。** 适用模式包括文生视频（T2V）、单图 TI2V、混合参考、身体和手部姿态控制，以及白模渲染。T2V、TI2V 和混合参考可生成随视频连续的立体声音轨。 [15 秒 1080p 采样](#15-秒-1080p-连续生成)

## 选择采样配置

- **Flash 三步版**使用 W8A8，在各配置中去噪步数最少，适合快速迭代。
- **Standard 八步版**在 BF16 Base 上加载蒸馏适配器，适用于需要标准模型架构的任务。
- **1080p 再生成**使用 Standard 流程。可以先生成短片草稿，检查构图和运动。

显存占用随画幅、时长和参考素材数量变化。可根据原生采样器的硬件要求选择模型包。 [运行说明](#运行说明)

## 论文

> [LynnReal-Omni 2.0: Scaling Agentic Multimodal Video Models with a Director LLM for 1080p Film Production and World Interaction](https://arxiv.org/abs/2612.11071)

## 演示

https://github.com/user-attachments/assets/c0742908-d1b8-4c47-9a5c-a5bfc47fdd4c

[下载 1080p 原片](lynnreal-omni-2-demo.mp4) · 3 分 46 秒

## 简介

**同时生成视频和声音。** Omni 2 基于 MiniMax H3，支持文生视频、首帧与首尾帧条件、图像／视频／音频参考、姿态控制、网格渲染和视频编辑。外观图可与时间对齐的动作引导视频一起使用。

**选择 Standard 或 Flash 模型。** Standard Base 使用 BF16，可加载八步蒸馏适配器。Flash 系列使用 W8A8，包含三步蒸馏模型。各启动脚本按默认配置选择模型包与采样日程。

**续接视频或再生成草稿。** 连续生成在窗口之间复用重叠潜变量，每个分块只运行一次去噪流程。独立的 1080p 工作流可对标准模型生成的草稿进行重建和再生成，并沿用其音频。

## 功能概览

| 生成 | 控制 | 编辑与修复 |
| :--- | :--- | :--- |
| 文生视频、首帧和首尾帧条件 | 主体和音频参考 | 按指令编辑图像和视频 |
| 立体声音视频生成 | 身体和手部姿态，可配合外观图 | 去噪、去模糊与超分辨率 |
| 连续音视频生成 | 网格渲染与混合参考 | 草稿重建和 1080p 再生成 |

**Standard · 30 步或 8 步** &nbsp; / &nbsp; **Flash · 30 步或 3 步** &nbsp; / &nbsp; **1080p · 1 步重建 + 3 步再生成**

步数指采样日程中的 DiT 前向次数。连续生成对每个分块执行一次所选日程。

## 模型

表中的链接指向 Hugging Face 发布仓库。在本机放置完整模型包时，请沿用这些目录名。

| 模型 | 采样 | 权重 | 验证状态 |
| :--- | :--- | :--- | :--- |
| **Standard Base** · BF16 DiT | 30 步 | [LynnReal-Omni-2-base](https://huggingface.co/stdstu123/LynnReal-Omni-2-base) | 已验证 |
| **Standard 蒸馏版** · BF16 适配器 | 8 步 | [Lynnreal-Omni-2-8-step-distil-lora](https://huggingface.co/stdstu123/Lynnreal-Omni-2-8-step-distil-lora) | 已与 Base 一起验证 |
| **Flash** · W8A8 DiT | 30 步 | [Lynnreal-Omni-2-flash](https://huggingface.co/stdstu123/Lynnreal-Omni-2-flash) | 已验证 |
| **Flash 蒸馏版** · W8A8 DiT | 3 步 | [Lynnreal-Omni-2-flash-3-step-distil](https://huggingface.co/stdstu123/Lynnreal-Omni-2-flash-3-step-distil) | 已验证 |
| **Upscale Regenerate** · 原生 1080p | 默认 1 + 3 步 | [Lynnreal-Omni-2-upscale-Regenerate](https://huggingface.co/stdstu123/Lynnreal-Omni-2-upscale-Regenerate) | 已在 Standard 流程中验证 |

将这些模型目录放在 `model/` 和 `script/` 旁边。用 `--weights` 指定模型包名称或目录。每套完整模型自带 `transformer/`。八步适配器加载同级 Base，默认使用包内的 BF16 投影权重来复现采样轨迹。用 `--no-exact-projections` 可单独使用适配器。

Agent 用 Director 权重编排分镜、复核画面和编写 H3 提示词。完整权重将 v609 SFT 模型以 NVFP4 和 FP8 打包。 [qwen3.8-27B-Director-W4A4-W8A8](https://huggingface.co/stdstu123/qwen3.8-27B-Director-W4A4-W8A8)

## 快速开始

在 Omni 2 目录下执行命令。[示例输入](examples/quickstart/README_zh-CN.md)中包含提示词、首帧和一段 5 秒动作引导视频。

### 1. 安装

准备 Python 3.12、指定版本的 PyTorch 和 Hopper FA3 运行环境。将完整的 Base 和 Flash 三步模型放在 `model/` 和 `script/` 旁边，即可运行下方两组示例。用 `CUDA_VISIBLE_DEVICES` 选择一张兼容的 GPU，需要时用 `LYNNREAL_PYTHON` 指定 Python 解释器。 [运行环境](docs/runtime.md) · [模型包](#模型)

### 2. 生成视频

```bash
mkdir -p output

bash script/sample/standard/bf16/t2v.sh \
  --prompt-file examples/quickstart/prompt.txt --frames 120 --seed 0 --output output/standard.mp4

bash script/sample/flash/int8/t2v.sh \
  --prompt-file examples/quickstart/prompt.txt --frames 120 --seed 0 --output output/flash3.mp4
```

原生默认画幅为 1344 × 768、24 fps。可用 `--weights` 覆盖启动脚本的默认模型包。

### 3. 使用视觉输入

```bash
bash script/sample/standard/bf16/ti2v.sh \
  --first-image examples/quickstart/first.jpg --prompt-file examples/quickstart/prompt.txt \
  --frames 120 --seed 0 --output output/shot.mp4

bash script/sample/standard/bf16/mixed.sh \
  --ref image:examples/quickstart/first.jpg --ref aligned-video:examples/quickstart/motion.mp4 \
  --prompt-file examples/quickstart/prompt.txt --frames 120 --seed 0 --output output/mixed.mp4
```

采样器将 MP4 和对应的 `.sampling.json` 写入同一目录。自然语言提示词默认在本机转换为结构化格式，保留原措辞、台词和时序。已有结构的 H3 提示词直接使用。如果发生改写，实际使用的提示词会保存在 `*.prompt.txt`。如需比较相同输入，使用 `--no-prompt-rewrite`。采样前可追加 `--dry-run`，检查模型清单和示例输入。预编码输入自带条件数据。

## 任务

| 任务 | 模式 | 输入 |
| :--- | :--- | :--- |
| 文本生成视频和声音 | `t2v` | 文本提示词 |
| 首帧或首尾帧生成 | `ti2v` | `--first-image`，可加 `--last-image` |
| 单个或多个视觉参考 | `ref-image`、`ref-video`、`ref2v` | 重复传入 `--ref image:…` 或 `--ref video:…` |
| 参考声音或人声 | `audio-ref` | 视觉参考和 `--ref audio:…` |
| 身体或手部动作 | `body-pose`、`hand-pose` | `--ref aligned-video:…`，可配外观图 |
| 网格或白模渲染 | `white-without-image`、`white-with-image` | `--ref structure:…`，有外观图时先传入外观图 |
| 混合参考生成 | `mixed` | 图像和视频参考，或逐帧对齐的动作引导 |
| 图像或视频编辑 | `image-edit`、`video-edit` | 编辑指令和原素材 |

各模态的参考编号从 1 开始。[Omni 2 Skill](skills/lynnreal-omni-2/SKILL.md)说明了提示词字段、参考编号及任务选择。

### 视频修复

低层任务脚本支持去噪、去模糊和超分辨率。以下命令先对示例视频加噪和模糊，再分别运行对应的修复任务。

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

修复按 24 fps 时间轴运行，输出无声视频。 [低层任务指南](docs/inference.md#低层视频修复) · [修复提示词 Skill](skills/h3-lowlevel-prompt/SKILL.md)

### 连续生成

**每个窗口只采样一次。** 使用 Base 八步、单条提示词且帧数为 120 的正整数倍时，T2V、单图首帧（`ti2v`）、单个图片或视频参考（`ref-image`、`ref-video`）和单个对齐姿态视频默认使用 `latent` 模式。图片和普通视频参考只在首窗输入。后续窗口保留开头两个视频 latent，近期保留七个（TI2V）或两个（其他模式），每声道延续 65 个音频 latent。查看[一分钟示例与运行命令](examples/streaming/)和[首图与视频参考对比](examples/streaming/reference_comparison.mp4)。

```bash
bash script/sample/stream.sh --task t2v --prompt-file examples/quickstart/prompt.txt \
  --frames 240 --seed 7300 --output output/stream_10s.mp4
```

混合参考、网格渲染、额外参考、自定义窗口或分窗提示词沿用 `--stream-mode overlap`，默认窗口 136 帧、重叠 34 帧。该模式的姿态和网格任务输出无声视频。可用 `--dry-run` 查看窗口计划。

加入 `--stream-mode v2v` 可使用 Base 和八步适配器每次续写 5 秒，支持 T2V、对齐的身体姿态和手部姿态。每个分块基于压缩的视频历史和上一段尾帧生成 120 个新帧。立体声每个声道默认复用 0.5 秒的历史音频 latent。[手部姿态示例](examples/streaming/) 提供参考素材、提示词和运行命令。

```bash
bash examples/streaming/hand_pose.sh
```

<details>
<summary><strong>自定义分窗提示词、姿态控制与长片</strong></summary>

用 `--stream-prompts` 传入 JSON 文件，给每个分块提供一条提示词。通过 dry run 查看分块边界，编写提示词时让相邻分块的动作在重叠区接续。

120 秒姿态预设需要一段覆盖全部 2880 帧、24 fps 的手部动作引导视频。将 `POSE_GUIDE` 设为骨架或无纹理手模视频，`POSE_IMAGE` 设为外观图，`POSE_PROMPT` 设为提示词文件。

```bash
: "${POSE_GUIDE:?Set POSE_GUIDE to your hand-pose video}"
: "${POSE_IMAGE:?Set POSE_IMAGE to your appearance image}"
: "${POSE_PROMPT:?Set POSE_PROMPT to your caption file}"

bash script/sample/pose_120s.sh --task hand-pose --prompt-file "$POSE_PROMPT" \
  --ref "image:$POSE_IMAGE" --ref "aligned-video:$POSE_GUIDE" \
  --output output/pose_120s.mp4
```

详见[连续生成参数](docs/inference.md#连续生成)。

</details>

#### 15 秒 1080p 连续生成

在编码对齐的 1920 × 1088 画布上以 24 fps 生成 360 帧，再裁切为 1920 × 1080。裁切时保留生成的音轨。

```bash
bash script/sample/stream.sh --task t2v --prompt-file examples/quickstart/prompt.txt \
  --frames 360 --width 1920 --height 1088 --seed 7300 --output output/t2v_15s_1088.mp4

ffmpeg -i output/t2v_15s_1088.mp4 -map 0:v:0 -map '0:a?' -vf 'crop=1920:1080:0:4' \
  -c:v libx264 -crf 18 -c:a copy -movflags +faststart output/t2v_15s_1080p.mp4
```

其他连续生成模式可按[推理指南](docs/inference.md#连续生成)切换任务和参考输入。下方的 `--upscale` 草稿重建流程单段最多接收 362 帧。

### 1080p 再生成

Standard 的 T2V、混合参考和两种网格渲染模式可加 `--upscale`。用 `--upscale-draft` 可复用帧数匹配的 24 fps 草稿。混合参考模式在再生成时继续使用参考素材。网格模式在草稿阶段使用参考，高分辨率阶段使用文本条件。

```bash
bash script/sample/standard/bf16/t2v.sh --prompt-file examples/quickstart/prompt.txt \
  --frames 120 --seed 0 --upscale --output output/t2v_1080p.mp4
```

详见[1080p 再生成参数](docs/inference.md#1080p-重建与再生成)。

## 使用指南

| 内容 | 文档 |
| :--- | :--- |
| 采样命令与参考素材格式 | [推理指南](docs/inference.md) |
| 提示词、启动脚本选择和复现 | [Omni 2 Skill](skills/lynnreal-omni-2/SKILL.md) |

## 运行说明

<details>
<summary><strong>安装与单 GPU 环境</strong></summary>

原生发行版分别在单张 NVIDIA H100 或 H200 上验证，使用 Python 3.12、CUDA 12.6 对应的 PyTorch 2.7.1，以及 Hopper FA3。可按这些条件复现已发布的测量结果。 [运行环境指南](docs/runtime.md)

Drama Platform 可在自己的电脑上运行 Omni 2，详见[本机网页部署](../drama-platform/README_zh-CN.md#本机部署)。

</details>

<details>
<summary><strong>确定性比较与采样记录</strong></summary>

固定模型包、GPU 型号、运行环境、种子、画幅、帧数、提示词和参考输入。用 `--no-prompt-rewrite` 做对齐测试，用 `--prepared-input` 重放已保存的条件。检查解码像素时可用 `--lossless-rgb`。`--dry-run` 验证输入与模型清单，`--prepare-only` 仅编码参考素材。

采样记录包含视频和音频潜变量的 SHA-256。连续生成还记录窗口边界、去噪次数和复用的潜变量。即使生成的潜变量一致，压缩后的 MP4 数据也可能不同。

</details>

## 目录结构

```text
model/                                     推理、条件编码、调度与解码
script/sample/                             原生采样和连续生成入口
script/runtime/                            运行环境补丁与权重工具
examples/quickstart/                       提示词、首帧和对齐视频
skills/                                    提示词和推理 Skill
docs/                                      运行环境与任务说明
lynnreal-omni-2-demo.mp4                     1080p 完整演示
```

## 发布进度

- [x] Standard 和 Flash 原生离线推理。
- [x] 视频和音视频任务的单次采样续接。
- [x] 原生 1080p 再生成及参考素材说明。
- [x] 固定种子验证与推理 Skill。

版本变化见[更新记录](CHANGELOG.md)。

## 开发团队

LynnReal-Omni 由 [Lynnreal Lab](https://github.com/LynnReal-AI) 开发。项目背景与初版见 [LynnReal-Omni 1.0 仓库](https://github.com/LynnReal-AI/LynnReal-Omni)。

## 致谢

Omni 2 使用 [MiniMax H3 架构](https://github.com/MiniMax-AI/MiniMax-H3)和 Qwen 条件编码组件，运行环境基于 Diffusers、SolarWM 和 FlashAttention。许可证与上游署名见 [LICENSE](LICENSE) 和 [NOTICE](NOTICE)。

### 引用

#### LynnReal-Omni 2.0

```bibtex
@misc{mao2026lynnrealomni20scalingagentic,
  title         = {{LynnReal-Omni 2.0}: Scaling Agentic Multimodal Video Models with a Director {LLM} for {1080p} Film Production and World Interaction},
  author        = {Mao, Xiaofeng and Lin, Peijia and Rui, Shaohao and Zhang, Yibo and Yan, Ruiyu and Ma, Weijie},
  year          = {2026},
  eprint        = {2612.11071},
  archivePrefix = {arXiv},
  primaryClass  = {cs.CV},
  url           = {https://arxiv.org/abs/2612.11071}
}
```

#### LynnReal-Omni 1.0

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
  <a href="#功能概览">返回功能概览 ↑</a>
</p>
