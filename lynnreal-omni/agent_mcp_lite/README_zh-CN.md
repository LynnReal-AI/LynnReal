# Base 8 Lite MCP

[English](README.md) · **简体中文** · [下载 ZIP](release/LynnReal-Base8-Lite-MCP.zip?raw=true) · [校验值](release/LynnReal-Base8-Lite-MCP.zip.sha256)

让 Agent 直接生成视频。用一张枪灰色超跑的首帧确定车身与灯光，再用灰模动画控制车辆位置与超车时机。随包的 **4 秒隧道追车** 与项目的 Base 8 工作流使用相同的输入、原始 H3 提示词和随机种子。

如需发挥模型的全部性能，请参考[普通推理脚本](../README_zh-CN.md#快速开始)，使用完整模型包。

[![隧道追车首帧](../comfyui/examples/input/race_first.png)](../comfyui/prompts/race_4s.txt)

## 复制给你的 Agent

```text
从 https://raw.githubusercontent.com/LynnReal-AI/LynnReal/main/lynnreal-omni/agent_mcp_lite/release/LynnReal-Base8-Lite-MCP.zip 安装 Base 8 Lite MCP，先按 AGENTS.md 报额外下载量并询问是否安装增强权重，复用已有权重，缺失时下载。接入 Codex，跑完自带的 4 秒赛车白模示例，给我成片和耗时。
```

脚本直接调用 ComfyUI Python 内核，无需打开网页或导入工作流。精简 AdaLN 的 Base 8、NVFP4 Qwen、26 层 Light VAE 和音频 VAE 共约 60.36 GiB，模型另行下载。首次生成后，模型进程默认无限驻留，客户端断开后也可复用。需要释放显存时，调用 `base8_lite_unload`，进程会在队列清空后退出。

## 安装到本机 Codex

把解压目录放到长期使用的位置，在包含 `agent_mcp_lite` 的目录打开终端。使用 Linux 或 WSL2、NVIDIA GPU、Python 3.12（含 venv）、带 libx264 的 FFmpeg、ffprobe 和 Codex CLI。默认 PyTorch 2.7.1 使用 CUDA 12.6。先用 `nvidia-smi` 查看显存、正在运行的任务和驱动。模型文件之外还要为 Python 环境与成片留出空间。

```bash
python3.12 agent_mcp_lite/install.py --download --codex
```

安装脚本创建独立推理和 MCP 环境、检查 GPU、校验新下载的文件，最后注册 `lynnreal-base8-lite`。打开新的 Codex 会话后可以直接说：

> 用 Base 8 Lite MCP 跑自带的 4 秒隧道追车示例，使用原始首帧、白模和提示词。完成后给我视频和用时。

其他 MCP 客户端省略 `--codex`，把生成的 `~/.lynnreal/base8-lite/mcp.json` 中的服务条目合并到客户端配置。安装后保留解压目录，注册信息指向其中的脚本。

## 已有模型或推理环境

如果已经有四份 Lite 权重，可复用原目录。目录下应包含 `diffusion_models`、`text_encoders` 和 `vae`，具体文件名见 `agent_mcp_lite/weights.json`。

```bash
python3.12 agent_mcp_lite/install.py --models /data/models --codex
```

在已有 H3 推理环境的 GPU 主机上也可以复用内核和 Python。将下面的路径替换为本机路径。

```bash
python3.12 agent_mcp_lite/install.py \
  --engine /data/ComfyUI --engine-python /data/env/bin/python \
  --models /data/ComfyUI/models --gpu 0 --codex
```

| 参数 | 用途 |
|---|---|
| `--download` | 下载缺失的权重，已有文件先检查大小 |
| `--verify` | 额外计算已有权重的 SHA-256 |
| `--gpu 1` | 选择单张 GPU，默认使用第一张可见卡 |
| `--idle-seconds -1` | 默认无限驻留。设为 `0` 时队列清空后立即退出，正数指定空闲退出秒数 |
| `--home /data/lite` | 改变环境、配置、输入与任务的根目录 |
| `--input /data/materials` | 指定允许读取的素材目录 |
| `--mcp-python /data/mcp/bin/python` | 复用已装 MCP SDK v1 的环境 |

**已有安装升级**　先卸载旧的工作进程，再用新版安装脚本、原安装路径和 `--download --idle-seconds -1` 补齐音频 VAE 并更新配置。通过 `base8_lite_info` 确认 `idle_seconds` 为 `-1`。未更新的配置会沿用原来的超时值。

## 检查和出片

默认安装后，第一条命令检查标准 MCP 连接、权重目录和白模素材。第二条命令在 GPU 上生成 4 秒赛车视频，校验 1024×576、24 fps、96 帧和 4 秒立体声。若安装时更改了 `--home`，检查时也要传入相同路径。复用 MCP 环境时使用该环境的 Python。

```bash
~/.lynnreal/base8-lite/mcp/bin/python agent_mcp_lite/smoke.py
~/.lynnreal/base8-lite/mcp/bin/python agent_mcp_lite/smoke.py --render
```

## 1080p 超分与二采

给安装命令的 `--download` 加上 `--enhancement refiner`，下载约 40.85 GB 的共享精修文件。需要二采时改用 `--enhancement second`，包含精修，总计 40.93 GB。已装精修时仅增加 78.73 MB。安装时 Agent 会先报告实际增量并询问选择。

首采保持 1024 × 576。两个开关默认关闭。将可选文件放到权重根目录下的 `diffusion_models/omni2_1080p/`。先用 `base8_lite_info` 检查 `missing_1080p` 和 `missing_second_pass`。

- `enable_1080p=true` 在 16∶9 首采后增加一步重建，输出 1920 × 1080。
- 白模或纯文字任务同时设置 `enable_1080p=true`、`enable_second_pass=true`，再做三步细节二采。音频沿用首采。

用 `smoke.py --enable-1080p` 或 `smoke.py --enable-second-pass` 预检赛车示例。追加 `--render` 出片。任务回执分别记录 `sampling_s`、`refiner_s`、`second_pass_s` 和 `decode_save_s`。

主存充足时自动预读重建权重，三步二采优先复用首采卸载到 CPU 的主干参数。设置 `LYNNREAL_PREFETCH=0` 并重启推理进程可关闭预读。

## 赛车示例实测

下表为关闭音频解码时的冷、热启动数据。新任务默认生成立体声。

单张 RTX 4090 48 GB 连续生成两次。**第二次用时 7 分 36 秒**，比首次少 123.25 秒（21.3%）。后台进程复用了 Base 8 Lite、Qwen 和 Light VAE，重新编码输入并完整采样 8 步。两次输出的 MP4 逐字节一致。

| 同一条 4 秒赛车 | 总耗时 | 其中采样阶段 | 进程显存峰值 | PyTorch 分配峰值 |
|---|---:|---:|---:|---:|
| **热启动 · 第二次** | **456.24 s** | 379.67 s | 46.87 GiB | 46.04 GiB |
| 冷启动 · 第一次 | 579.49 s | 401.54 s | 42.71 GiB | 41.99 GiB |

总耗时从工作进程接单算到成片校验完成，包括输入编码、模型调度、采样、解码和保存。不计排队、安装和下载。进程显存由 NVML 每 0.2 秒采集一次，PyTorch 峰值取自每次任务的 `peak_torch_gib`。

- **输入与输出**　[首帧](../comfyui/examples/input/race_first.png) + [白模](../comfyui/examples/input/race_whitebox.mp4?raw=true) + [H3 原文](../comfyui/prompts/race_4s.txt)，`rewrite=false`。1024×576，24 fps，96 帧，静音。白模只经视频 VAE 编码，Qwen 接收文字和首帧。
- **推理参数**　精简 AdaLN 的 Base 8 Lite、NVFP4 Qwen、26 层 FP16 Light VAE。种子 `20261209`，Euler 8 步，`simple` 调度，视频与音频的 sigma 偏移分别为 12 和 3。使用 PyTorch 注意力，预留 2 GiB 显存。
- **测试环境**　Ubuntu 24.04，10 vCPU、100 GiB 主机内存配额，驱动 595.71.05，Python 3.12.14，PyTorch 2.7.1+cu126，ComfyUI 内核 0.35.0（`f42b24efbe`），MCP SDK 1.27.2。

**对比有声版冷、热启动**　从未加载模型的状态开始，连续执行上面的 `smoke.py --render` 两次。第二次任务的 `status.json` 应显示 `warm=true`，两次 `pid` 相同，`reused` 包含 `diffusion`、`text` 和 `vae`。本次冷、热各测一次，保留系统文件缓存。测试时空闲上限为 600 秒，两次间隔 1.7 秒，期间未卸载模型。新安装默认无限驻留。

## Agent 调用

先用 `base8_lite_info` 查看 GPU、可用模式、权重与输入目录，再用 `base8_lite_submit` 提交。默认 4 秒、1024×576、24 fps、种子 0。支持 1–15 整秒，宽高为 32 的倍数，总像素不超过 1344×768。给普通描述加 `rewrite=true` 可在本地套用 H3 模板。默认保留原文。

安装脚本把三份示例素材复制到输入目录的 `base8_lite_race/`。在能直接访问该目录的 Python 客户端中，可用已初始化的 MCP 会话 `session` 运行下面的异步代码。

```python
from pathlib import Path

info = (await session.call_tool("base8_lite_info")).structuredContent
demo = Path(info["input"]) / "base8_lite_race"
job = await session.call_tool("base8_lite_submit", arguments={
    "prompt": (demo / "race_4s.txt").read_text(encoding="utf-8"),
    "first_frame": "base8_lite_race/race_first.png",
    "whitebox": "base8_lite_race/race_whitebox.mp4",
    "seconds": 4, "width": 1024, "height": 576,
    "seed": 20261209, "rewrite": False,
})
print(job.structuredContent["job_id"])
```


| 模式 | 除提示词外的素材参数 | 音频 |
|---|---|---|
| 文生视频 | 无 | 双声道 |
| 首帧 | `first_frame` | 双声道 |
| 图片参考 | `image_refs`，按顺序提供 1–9 张图 | 双声道 |
| 白模 | `whitebox` | 双声道 |
| 首帧加白模 | `first_frame` 和 `whitebox` | 双声道 |

所有模式默认生成新的立体声音轨。需要静音时，在 `base8_lite_submit` 中设置 `generate_audio=false`。

素材路径以输入目录为基准。图片支持 PNG、JPEG、WebP，白模支持 MP4、MOV、MKV。白模使用专门制作的结构动画，经视频 VAE 编码。Qwen 接收文字和可选的静态首帧。用文字描述运镜。

- `dry_run=true` 只做参数、素材与文件预检，返回 `validated`。
- `base8_lite_status(job_id, wait_seconds=20)` 等待进度，单次最多 30 秒。`completed` 后读取 `video` 和 `receipt`。
- `base8_lite_jobs` 找回最近更新的 10 条任务。`base8_lite_cancel(job_id)` 立即取消排队任务，运行中的任务在下个检查点停止。
- `base8_lite_unload` 在队列清空后退出工作进程。每次提交都会重新采样 8 步，同一进程复用已创建的模型对象，显存由内核动态调配。

默认输出在 `~/.lynnreal/base8-lite/jobs/<job_id>/`。每个任务保留请求、原始和实际使用的提示词、状态。出片后写入 `video.mp4` 和 `video.sampling.json`。后者记录种子、步骤、各阶段耗时、模型复用与 PyTorch 峰值分配量。排队时间单列在状态中。失败时查看任务内的 `error.log` 和安装目录的 `engine.log`。

## 本机 Agent 连接远程 GPU

GPU 主机执行安装命令时省略 `--codex`。从它的 `mcp.json` 取出 Python、server.py、config.json 三个绝对路径。确认本机可免交互 SSH 登录后，在本机注册。

```bash
codex mcp add lynnreal-base8-lite -- ssh -T -o BatchMode=yes -o ServerAliveInterval=25 my-gpu /path/to/mcp/bin/python /path/to/agent_mcp_lite/server.py --config /path/to/config.json
```

账号保留在客户端。输入和输出路径位于 GPU 主机，通过共享目录或 scp 传输文件。
