# Omni 2.0 · Workflow downloads

Download a workflow-only ZIP, then follow the [installation guide](../README.md). No weights, credentials or machine-specific paths are included in these ZIPs.

| Edition | Workflow-only package | Guide |
|---|---|---|
| Base 30 / optional 8-step LoRA | [Base + whitebox + 1080p](Omni2_base_workflows_only.zip) | [中文](base_zh.md) |
| Flash 30 | [Flash 30 + 1080p](Omni2_flash30_workflows_only.zip) | [中文](flash30_zh.md) |
| Flash 3 | [Flash 3 + 1080p](Omni2_flash3_workflows_only.zip) | [中文](flash3_zh.md) |
| All five UI workflows | [All workflows](Omni2_all_workflows_only.zip) | [验证记录](../VERIFICATION.md) |

Copy the [two appearance images and robot whitebox input](../examples/input) into ComfyUI/input. Runtime paths must be set for your installation. The whitebox prompt is verbatim and its structure video bypasses Qwen video encoding.

[Full project demo](../../README.md#demo): short film 00:00–01:48, capabilities from 01:48, combat 03:26–03:40. Promotional covers below are graphic artwork, not generated-video outputs.

![Base](covers/base.png)
![Flash 30](covers/flash30.png)
![Flash 3](covers/flash3.png)

The native bridge is tested on Linux/H100. RunningHub/cloud execution requires the custom nodes, native environment and complete model bundles; importing a workflow alone does not install them.
