# Flash Lite MCP

- **下载前先询问可选权重，等待用户选择。** 即使已指定版本，也要另问是否下载增强权重。沿用用户已明确的选择，避免重复询问。用用户的语言列出仅基础生成（额外 0 GB，默认）、1080p 单步精修（含潜空间放大器，约 +40.85 GB）。Flash 不提供二采选项。
- 先离线运行 `python3.12 comfyui/custom_nodes/ComfyUI-LynnReal-Omni2-Native/enhancements.py --variant flash3 --models MODELS`，按所选版本替换 variant，MODELS 指向实际模型根目录。分开报告必需下载量和各选项的实际增量，已有文件只计一次。全部齐备时直接复用。安装命令中基础版使用普通 `--download`，精修加 `--enhancement refiner`。安装后保留默认关闭状态。
- 在包含 agent_mcp_lite 的目录中操作。使用 Flash 3 作为默认版本，用户指定 Flash 30 时选择 flash30。先检查 Python 3.12、GPU、空闲显存、磁盘、驱动和 FFmpeg，优先复用已有模型目录。
- 本机 Codex 安装命令为 `python3.12 agent_mcp_lite/install.py --variant flash3 --download --codex`。复用权重时加 `--models`。其他客户端使用安装器输出的 mcp.json。远端部署在 GPU 主机上安装和执行，凭据保留在本机。
- 用 `~/.lynnreal/flash3-lite/mcp/bin/python agent_mcp_lite/smoke.py --variant flash3` 预检。用户要求出片时加 `--render`，按原图序和原文跑 5 秒深海甲兽示例。完整示例加 `--seconds 15`。Flash 30 同时替换命令中的版本、路径和工具前缀。
- 调用 flash3_lite_info 检查模型与目录。flash3_lite_submit 默认生成立体声并保留原文。图像输入用 first_frame 或按图号排列的 image_refs。每条任务提交一次，用 flash3_lite_status 查询，断线后用 flash3_lite_jobs 恢复。validated 代表预检，completed 代表成片通过校验。
- 默认无限驻留。用 flash3_lite_unload 释放显存，同一张卡切换模型前先卸载旧模型。交付时说明实际参考素材、时长、步数与耗时。
- 用户需要 1080p 时检查对应 lite_info 的 missing_1080p，确认重建文件齐全后加 enable_1080p=true。Flash 3 共 4 步，Flash 30 共 31 步。16∶9 输出 1920×1080，21∶9 输出 2520×1080。默认保留首采分辨率。
