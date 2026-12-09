# LynnReal–Omni 2.0 Flash 30｜W8A8 全能参考 · 30 步生成

![flash30 cover](covers/flash30.png)

为保留主要生成能力而设计的 W8A8 配方。Flash 30 沿用多模态参考生成入口，以量化降低模型权重的显存开销，保留 30 步生成流程，适合在效率与画面表现之间做选择。

默认双图工作流保留人物与机械龙的参考关系、文字运镜和音视频输出。下载包包含 Flash 30 参考生成与独立 1080P 二采；二采使用标准 Base 栈，需另备相应模型包。

“低显存”指 W8A8 权重的内存优势，不代表本工作流已验证消费级显卡最低门槛。此次 H100 短片测试中，自动驻留策略下各配置整程峰值接近 54–55 GiB，不能据此宣传固定的整程显存节省比例。

[下载 flash30 工作流包（仅 JSON）](Omni2_flash30_workflows_only.zip)

### 下载与安装

此处只分发 ComfyUI 工作流 JSON，不包含模型权重。需要安装本项目自定义节点及原生 GPU 推理环境，再填写运行路径；不是导入 JSON 即可在任意云平台运行。

- 权重合集：https://huggingface.co/collections/stdstu123/lynnreal-omni-20
- 项目、节点和完整 demo：[LynnReal-AI/LynnReal](https://github.com/LynnReal-AI/LynnReal)（★306，最近更新不足 1 天；2026-12-09 快照）
- 安装说明：https://github.com/LynnReal-AI/LynnReal/tree/main/lynnreal-omni/comfyui
- 全部五套工作流：https://github.com/LynnReal-AI/LynnReal/raw/refs/heads/main/lynnreal-omni/comfyui/release/Omni2_all_workflows_only.zip
- 参考图与机器人白模视频：https://github.com/LynnReal-AI/LynnReal/tree/main/lynnreal-omni/comfyui/examples/input

默认参考例子是真实测试过的两张图：Picture 1 红披风英雄，Picture 2 机械龙。提示词与测试原文一致，832×480、48 帧、24 fps、种子 20261209，自动改写关闭。参考文件需放入 ComfyUI/input。

工作流已在 Linux / H100 80GB 原生环境验证。托管平台仍需接入自定义节点、模型包与依赖；尚未验证 RunningHub 在线执行。速度与显存受画幅、时长、参考数量及驻留策略影响。测试说明：https://github.com/LynnReal-AI/LynnReal/blob/main/lynnreal-omni/comfyui/VERIFICATION.md

### 看什么

完整 demo 的 00:00–01:48 为短剧示例，01:48 后展示各项功能，03:26–03:40 为打斗展示。展示视频为项目整体能力样片，不是三款模型同条件的横向测试。封面是专门设计的宣传视觉，不作为模型输出样本。

Powered by MiniMax H3。各组件遵循项目内许可证。
