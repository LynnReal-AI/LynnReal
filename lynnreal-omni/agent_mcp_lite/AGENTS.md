# Base 8 Lite MCP

- **下载前先询问可选权重，等待用户选择。** 即使已指定版本，也要另问是否下载增强权重。沿用用户已明确的选择，避免重复询问。用用户的语言列出仅基础生成（额外 0 GB，默认）、1080p 单步精修（含潜空间放大器，约 +40.85 GB）、精修和三步二采（共约 +40.93 GB，已安装精修时只需 +78.73 MB）。
- 先离线运行 `python3.12 comfyui/custom_nodes/ComfyUI-LynnReal-Omni2-Native/enhancements.py --variant base8 --models MODELS`，按所选版本替换 variant，MODELS 指向实际模型根目录。分开报告必需下载量和各选项的实际增量，已有文件只计一次。全部齐备时直接复用。安装命令中基础版使用普通 `--download`，精修加 `--enhancement refiner`，选精修和二采加 `--enhancement second`（包含精修）。安装后保留默认关闭状态。
- 在包含 agent_mcp_lite 的目录执行安装。先读该目录的 README.md。检查 NVIDIA GPU、空闲显存、驱动、主机内存、磁盘和 Python 3.12。优先复用已有 Lite 权重。
- 在本机使用 Codex 时执行 `python3.12 agent_mcp_lite/install.py --download --codex`。有模型目录时加 `--models`。远程 GPU 请按 README 的 SSH 方式连接，账号保留在本机。
- 用 smoke.py 做连接预检。用户要求生成或端到端验证时再运行推理。预检状态 validated 和成片状态 completed 分开报告。
- 使用 base8_lite_info 查看输入目录与显卡。默认验证运行 `smoke.py --render`，使用 base8_lite_race 下的首帧图、白模和原始提示词，4 秒、1024×576、24 fps、种子 20261209。使用用户原文，用户同意本地套用 H3 模板时才设置 rewrite=true。白模输入使用专门制作的结构素材，运镜写进文字。
- 所有模式默认生成立体声。安装时检查音频 VAE，缺失时用 `--download` 补齐。赛车验收需确认 `audio=true`。仅在用户要求静音时传 `generate_audio=false`。
- 默认 `--idle-seconds -1`，生成后模型进程持续驻留。用户需要释放显存时调用 `base8_lite_unload`。设为 0 可让队列清空后退出，正数按空闲秒数退出。
- 每条生成请求只提交一次，保留 job_id。通过 base8_lite_status 查询，断线时通过 base8_lite_jobs 找回任务。交付视频时列出实际条件、时长和运行时间，分开记录排队时间。
- Base 8 默认跑首采。用户要 1080p 时先检查 `base8_lite_info.missing_1080p`，用 1024 × 576 首采和 `enable_1080p=true`。用户要二采时再检查 `missing_second_pass`，同时开启 `enable_second_pass=true`，适用于白模和纯文字。检查最终 1920 × 1080、24 fps 和总步数 9 或 12。
