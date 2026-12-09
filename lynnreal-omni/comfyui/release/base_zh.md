# LynnReal–Omni 2.0 Base｜双图参考 · 动作打斗 · 白模渲染 · 1080P 二采

![base cover](covers/base.png)

把人物、场景与动作组织成完整镜头。Base 面向重视参考还原、动作表现和清晰度的影视创作，提供原生 30 步配方，并支持 8 步蒸馏 LoRA。

重点展示多参考生成、连续动作与打斗、清晰的材质和轮廓，以及从白模几何到成片的渲染能力。开发团队希望展示这些方向相对 H3 原版的提升；现有 ComfyUI 集成测试验证的是逻辑、输出和速度一致性，并非同条件的模型优劣评测。

**1080P 二采是这套工作流的重点。** 先用首采确定构图与动作，再用独立二采做去模糊、去伪影与超分辨率处理，输出 1920×1080，并保留已有音轨。本包二采采用提供的修复代码中的 8 步流程，不与项目另一条 1+3 步重生成配方混称。

下载包内有 Base 双图参考、机器人白模渲染和 1080P 二采三份 JSON。白模默认保留机器人组装视频及原文提示词：结构视频只进 VAE，不进入 Qwen 视频编码；Qwen 接收文本。白模模式按原生逻辑输出无音轨。

[下载 base 工作流包（仅 JSON）](Omni2_base_workflows_only.zip)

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
