# Base 8 Lite MCP

- 在包含 agent_mcp_lite 的目录执行安装。先读该目录的 README.md。检查 NVIDIA GPU、空闲显存、驱动、主机内存、磁盘和 Python 3.12。优先复用已有 Lite 权重。
- 在本机使用 Codex 时执行 `python3.12 agent_mcp_lite/install.py --download --codex`。有模型目录时加 `--models`。远程 GPU 请按 README 的 SSH 方式连接，账号保留在本机。
- 用 smoke.py 做连接预检。用户要求生成或端到端验证时再运行推理。预检状态 validated 和成片状态 completed 分开报告。
- 使用 base8_lite_info 查看输入目录与显卡。默认验证运行 `smoke.py --render`，使用 base8_lite_race 下的首帧图、白模和原始提示词，4 秒、1024×576、24 fps、种子 20261209。使用用户原文，用户同意本地套用 H3 模板时才设置 rewrite=true。白模输入使用专门制作的结构素材，运镜写进文字。
- 所有模式默认生成立体声。安装时检查音频 VAE，缺失时用 `--download` 补齐。赛车验收需确认 `audio=true`。仅在用户要求静音时传 `generate_audio=false`。
- 默认 `--idle-seconds -1`，生成后模型进程持续驻留。用户需要释放显存时调用 `base8_lite_unload`。设为 0 可让队列清空后退出，正数按空闲秒数退出。
- 每条生成请求只提交一次，保留 job_id。通过 base8_lite_status 查询，断线时通过 base8_lite_jobs 找回任务。交付视频时列出实际条件、时长和运行时间，分开记录排队时间。
