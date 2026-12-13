# Base 8 Lite MCP

[English](README.md) · **简体中文** · [下载 ZIP](release/LynnReal-Base8-Lite-MCP.zip?raw=true) · [校验值](release/LynnReal-Base8-Lite-MCP.zip.sha256)

让 Agent 直接生成视频。用一张枪灰色超跑的首帧确定车身与灯光，再用灰模动画控制车辆位置与超车时机。随包的 **4 秒隧道追车** 与项目的 Base 8 工作流使用相同的输入、原始 H3 提示词和随机种子。

[![隧道追车首帧](../comfyui/examples/input/race_first.png)](../comfyui/prompts/race_4s.txt)

## 复制给你的 Agent

```text
从 https://raw.githubusercontent.com/LynnReal-AI/LynnReal/main/lynnreal-omni/agent_mcp_lite/release/LynnReal-Base8-Lite-MCP.zip 安装 Base 8 Lite MCP，复用已有权重，缺失时下载。接入 Codex，跑完自带的 4 秒赛车白模示例，给我成片和耗时。
```

脚本直接调用 ComfyUI Python 内核，无需打开网页或导入工作流。精简 AdaLN 的 Base 8、NVFP4 Qwen、26 层 Light VAE 和音频 VAE 共约 60.36 GiB，模型另行下载。默认保留模型进程 10 分钟，连续生成可复用加载好的模型对象。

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
| `--whitebox-only` | 只做白模时可跳过音频 VAE |
| `--gpu 1` | 选择单张 GPU，默认使用第一张可见卡 |
| `--idle-seconds 600` | 空闲 10 分钟退出。设为 0，队列清空后立即释放显存 |
| `--home /data/lite` | 改变环境、配置、输入与任务的根目录 |
| `--input /data/materials` | 指定允许读取的素材目录 |
| `--mcp-python /data/mcp/bin/python` | 复用已装 MCP SDK v1 的环境 |

## 检查和出片

默认安装后，第一条命令检查标准 MCP 连接、权重目录和白模素材。第二条命令会在 GPU 上实际渲染 4 秒赛车示例。若安装时更改了 `--home`，检查时也要传入相同路径。复用 MCP 环境时使用该环境的 Python。

```bash
~/.lynnreal/base8-lite/mcp/bin/python agent_mcp_lite/smoke.py
~/.lynnreal/base8-lite/mcp/bin/python agent_mcp_lite/smoke.py --render
```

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
| 白模 | `whitebox` | 静音 |
| 首帧加白模 | `first_frame` 和 `whitebox` | 静音 |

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
