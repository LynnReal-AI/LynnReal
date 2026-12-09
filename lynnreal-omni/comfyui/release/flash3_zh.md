# LynnReal–Omni 2.0 Flash 3｜三步迭代 · W8A8 全能参考

![flash3 cover](covers/flash3.png)

用三次去噪前向完成一轮生成，让构图、提示词和参考组合的尝试更轻快。Flash 3 是 W8A8 三步蒸馏配方，面向降低模型权重显存开销、保留主要参考生成能力的快速创作流程。

默认示例保持双图参考、原文提示词和音视频输出。先用三步首采确定方向，再接独立 1080P 二采细化画面。下载包仅含两份工作流 JSON；二采使用标准 Base 栈，需另备相应模型包。

三步是去噪前向次数，不是三秒出片承诺。当前节点每次运行重新加载原生组件，端到端耗时包含加载与编码。“低显存”指 W8A8 权重的内存优势；当前自动驻留测试未证明整程峰值同比降低，也未验证消费级最低显存。

[下载 flash3 工作流包（仅 JSON）](Omni2_flash3_workflows_only.zip)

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
