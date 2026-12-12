# Omni 2 · ComfyUI 脚本桥接版

[Download workflow-only packages / 下载工作流包](release/BRIDGE.md) · [Reference inputs / 示例素材](examples/input)

提供 Base 30、Base 8 步 LoRA、Flash 30、Flash 3 的参考生成，以及独立的 1080P 二采工作流。
节点通过独立进程调用原生采样器，保留模型配方、参考条件和采样记录。按下方说明配置原生环境、安装节点并下载模型包即可使用。

## 安装和路径

1. 保留仓库的整个 `lynnreal-omni` 目录，按[原生环境说明](../docs/runtime.md)准备依赖。
2. 将 `custom_nodes/ComfyUI-LynnReal-Omni2` 复制或软链接到 `ComfyUI/custom_nodes/`，重启 ComfyUI。
3. 从[权重合集](https://huggingface.co/collections/stdstu123/lynnreal-omni-20)下载需要的完整模型包，放在同一个父目录下，保留原目录名。
4. 导入下表中的 JSON，在 **Native runtime** 节点填写路径。

| 参数 | 填法 |
|---|---|
| `source_root` | 仓库中的 `lynnreal-omni` 目录 |
| `weights_root` | 包含各模型文件夹的父目录 |
| `python` | 已配置原生依赖的 Python 解释器绝对路径，也可使用设置好依赖路径的可执行启动脚本 |
| `device` | 一个 CUDA 设备编号或 UUID |
| `resident_blocks` | 默认 `-1`，使用原生内存策略；二采不支持 `0` |

已验证 Linux、Python 3.12、PyTorch 2.7.1/CUDA 12.6 和原生补丁版 Diffusers。H100 80GB 使用 Hopper FA3；RTX 4090 自动使用 PyTorch Flash SDPA。48GB RTX 4090 已通过四种配置的 832×480、5/15 秒生成，以及机器人白模和五秒 1080P 二采，详见[验证记录](VERIFICATION.md)。

48GB RTX 4090 的已测配置：Flash 3 五秒设 `resident_blocks=12`；所有版本十五秒及二采设为 `8`。二采按编码阶段交替调度缓存的 Qwen 和 VAE，降低峰值显存。以上参数来自 48GB 卡实测。

## 五套工作流

| 工作流 | 用途 |
|---|---|
| [Base 全能参考](workflows/omni2_base_reference.json) | 默认 Base 30；将 `variant` 切换为 `Base 8 (LoRA)` 使用完整的 8 步蒸馏包及精确投影状态 |
| [Flash 30 全能参考](workflows/omni2_flash30_reference.json) | 固定 30 步配方 |
| [Flash 3 全能参考](workflows/omni2_flash3_reference.json) | 固定 3 步配方 |
| [1080P 二采](workflows/omni2_1080p_second_pass.json) | 对首采视频做去模糊、去伪影、去噪和超分辨率处理 |
| [白模渲染](workflows/omni2_whitebox_render.json) | Base 30，无外观图的结构视频渲染；内置六秒机器人组装样例提示词 |

**输入参考：**先将素材放入 `ComfyUI/input`，在 **Add reference** 中填写相对文件名；也可填写服务器绝对路径。多个参考通过 `previous` 串联，顺序应与提示词一致。参考类型支持图像、视频、音频、对齐视频和结构条件。任务和参考的组合要求见[推理说明](../docs/inference.md)。文生视频断开参考输入；首尾帧按先后顺序连接图像；白模渲染使用结构条件，可在前面增加外观图像参考。

`frames` 设置 24 fps 下的输出帧数，例如 120 帧为 5 秒，直接传给原生采样器。流式连续生成使用[原生启动脚本](../README_zh-CN.md#连续生成)。完整结构化提示词可以关闭 `rewrite_prompt`；简短提示词使用原生改写功能。

生成视频、原生采样记录、提示词和日志均在 `ComfyUI/output/lynnreal_omni2/`。输出节点提供播放预览、视频路径和采样记录路径。中断 ComfyUI 任务会终止原生子进程。每次运行都会重新加载组件，因此端到端耗时包含冷启动。

## 1080P 二采

`video_path` 填首采 MP4 路径，或连接生成节点的 `video_path` 输出。`detail_lora_dir` 填超分模型包中的 `detail_lora` 目录。`weights_root` 下还必须有 Base 和完整的 8 步蒸馏包。

二采移植自提供的修复代码：从纯噪声开始，使用 8 步 TDM Euler、video shift 12，默认全程保留对齐视频参考并叠加 detail LoRA。采用的是该代码的 8 步流程。

视频先规范到 24 fps，再以 48 帧窗口处理，相邻窗口重叠 8 帧，最终在重叠中点拼接。输出为 1920×1080，保留画面比例并补边；模型内部画布为 1920×1088。已有 AAC 音轨直接复制，其他音轨转为 AAC。`cuts` 可填写规范化后时间线上的镜头起始帧编号，用逗号分隔，避免窗口跨切镜。长视频窗口拼接处仍可能有亮度或纹理差异。

`scene` 描述现有内容；勾选需要的修复操作。默认 `reference_steps=8`、`detail_scale=1.0`。失败时保留 `.repair-*` 中间目录和日志，成功后清理中间文件。

社区分发包提供工作流 JSON。在托管平台运行时，先安装节点、原生依赖及完整权重，再导入 JSON 并配置运行路径。[验证记录](VERIFICATION.md)提供已完成的集成检查。

[原项目脚本一致性与速度对照](PARITY.md)

## 白模机器人组装默认样例

导入 `omni2_whitebox_render.json`，将白模视频放入 `ComfyUI/input/04-robot-assembly-whitebox.mp4`。该工作流使用 `white-without-image` 和一个 `structure` 参考，默认 Base 30、1024×576、144 帧、24 fps、种子 20261209。原生入口将输入的 30 fps 白模视频对齐到 24 fps，保留六秒时长。结构条件包括白模的几何、动画和相机时序；样片属于白模视频驱动渲染。白模视频仅通过 VAE 编码，Qwen 只接收文本。

[机器人组装提示词](prompts/robot_assembly_whitebox.txt) 保留提供的原文，工作流内嵌文本与该文件一致，自动提示词改写关闭。原文的声音和音乐段落也完整保留；原生白模模式自身输出无音轨，节点没有另加音效。

`variant` 可选择其他模型配方。当前样例验证以 Base 30 为准；需要外观图时，须选择 `white-with-image`，并按外观图、结构视频的顺序连接参考。参考素材和权重不包含在工作流包里。

## 双图默认样例

前三套参考工作流已使用验证过的屋顶对峙配置：将 [examples/input](examples/input) 中两张图片复制到 `ComfyUI/input`。Picture 1 为 `red_superboy_on_city_roof.png`（红披风英雄），Picture 2 为 `mecha_dragon_lightning.png`（机械龙），通过 `previous` 按此顺序串联。

[提示词](prompts/dual_image_rooftop.txt) 与实际测试原文一致：英雄在左侧防御，机械龙在右后方低头，镜头缓慢前推。两图只提供外观，运镜由文字指定。默认 832×480、48 帧（24 fps / 2 秒）、种子 20261209，自动改写关闭；分别使用 Base 30、Flash 30、Flash 3。Base 可切换为已测试的 `Base 8 (LoRA)`。

运行环境路径仍需按安装位置填写。工作流 ZIP 只含 JSON；参考图片单独提供。白模机器人组装及独立二采工作流保持原有配置。
