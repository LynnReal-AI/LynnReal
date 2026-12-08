# 推理示例

[English](README.md) · **简体中文**

七组示例展示手部动作控制的交互。每个目录都包含完整输入，以及 Base 和 Fast 的参考视频。

推荐从[宠物互动](05/example.json)开始。 [Fast 视频](05/fast.mp4) · [Base 视频](05/base.mp4)

| 目录 | 场景 | 帧数 | 帧率 | 相机位姿条目数 |
| --- | --- | ---: | ---: | ---: |
| [01](01/example.json) | 操作瓶子 | 124 | 24 fps | 37 |
| [02](02/example.json) | 处理玉米 | 124 | 24 fps | 37 |
| [03](03/example.json) | 准备食材 | 124 | 24 fps | 37 |
| [04](04/example.json) | 打开纸盒 | 124 | 30 fps | 37 |
| [05](05/example.json) | 宠物互动 | 243 | 24 fps | 72 |
| [06](06/example.json) | 黏土塑形 | 243 | 24 fps | 72 |
| [07](07/example.json) | 木制拼图 | 243 | 24 fps | 72 |

使用 `05` 宠物互动场景运行快速开始。`image.png` 是起始图像，`prompt.txt` 和 `example.json` 包含文本条件。`hand.mp4` 与 `camera.npz` 提供对齐的手部动作和相机位姿，可选的 `reference.mp4` 用于视觉对比。

使用自己的输入时，请同时替换素材和更新 `example.json`。让起始图像、手部动作和相机位姿的视野与帧序一致。让 `frames`、`fps` 与手部视频匹配，并将相机数组对齐到原生潜变量帧的时间轴。格式与相机数据转换见[数据准备](../docs/data.md)。

用 `lynnreal-hand prepare` 分别准备 Base 和 Fast 的缓存，再按[快速开始](../README_zh-CN.md#快速开始)运行对应推理命令。

## 参考结果

| 示例 | Base | Fast |
| --- | --- | --- |
| 01 | [视频](01/base.mp4) | [视频](01/fast.mp4) |
| 02 | [视频](02/base.mp4) | [视频](02/fast.mp4) |
| 03 | [视频](03/base.mp4) | [视频](03/fast.mp4) |
| 04 | [视频](04/base.mp4) | [视频](04/fast.mp4) |
| 05 | [视频](05/base.mp4) | [视频](05/fast.mp4) |
| 06 | [视频](06/base.mp4) | [视频](06/fast.mp4) |
| 07 | [视频](07/base.mp4) | [视频](07/fast.mp4) |

参考视频的分辨率为 1344 × 768。发布版 Fast 快速开始配置输出 960 × 540，可用 `--accelerated` 启用优化推理。每个目录中的 `results.json` 记录了参考视频的输出尺寸和帧数。
