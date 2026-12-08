# LynnReal Drama Platform

[English](README.md) · **简体中文**

在浏览器的无限画布里组织图片、音频和视频，调用本机的 LynnReal-Omni 2 生成有声视频。支持文生视频、首帧与首尾帧、参考图像／视频／音频、白模渲染、视频编辑以及导入 ComfyUI 工作流。单段视频为 4–15 秒，支持 540p、720p、768p 和 1080p，可选画幅与采样种子。

## 本机部署

项目需要 Linux，Windows 用户可通过 WSL 2 的 Ubuntu 运行。视频推理需要支持 BF16 的 NVIDIA CUDA GPU，以及足够的系统内存和 SSD 空间。先把 `drama-platform/` 与 [Omni 2 推理源码](../lynnreal-omni/README_zh-CN.md)放在同一上级目录。模型权重可以随后下载。

**Linux**

```bash
cd drama-platform
bash deploy.sh --check
bash deploy.sh
```

**Windows**

1. 在 Windows 安装支持 WSL 2 CUDA 的 NVIDIA 驱动。
2. 双击 `drama-platform/deploy.cmd`。首次启用 WSL 2 时，按 Windows 提示完成 Ubuntu 的安装和初次登录，再运行一次。
3. 大模型建议放在 WSL 的 Linux 文件系统和 SSD 上。可在 Ubuntu 内运行 `bash deploy.sh --data-dir ./local-data` 选定数据位置。

安装器准备 Python、Node.js、FFmpeg 和画布依赖，随后打开 [http://127.0.0.1:8765/](http://127.0.0.1:8765/)。默认数据位置是当前用户的应用数据目录下的 `drama-studio/`。需要更换端口时追加 `--port 8766`，在对应端口打开页面。服务、模型、素材和输出都在本机，关闭启动终端会停止服务。

### 下载或导入模型

1. 进入画布，点击左上方的 **模型** → **下载模型**，选择所需发行包。默认仓库来自 [stdstu123](https://huggingface.co/stdstu123)。可以选 Hugging Face 或其镜像。如果仓库受限，可为该次请求填写 Hugging Face Token。
2. 已有权重可放入项目的 `models/` 或同级 `lynnreal-omni/`，每套保留完整的组件目录。打开 **本地模型** → **重新扫描**。其他位置可复制 `config.example.json` 到 `config.json`，在 `models.roots.video` 添加相对目录，再运行 `bash deploy.sh --config config.json`。
3. 模型发现会检查发行配置、组件索引和分片，再自动准备匹配的本地 CUDA 推理环境。准备期间可以继续使用画布。视频服务就绪后，在模型面板选择 **导入并使用**，用 540p、4 秒文生视频验证本机配置。

| 发行包 | 权重与采样 | 配套 |
| --- | --- | --- |
| [LynnReal-Omni-2-base](https://huggingface.co/stdstu123/LynnReal-Omni-2-base) | BF16，30 步 | 完整组件目录 |
| [Lynnreal-Omni-2-flash](https://huggingface.co/stdstu123/Lynnreal-Omni-2-flash) | W8A8，30 步 | 完整组件目录 |
| [Lynnreal-Omni-2-8-step-distil-lora](https://huggingface.co/stdstu123/Lynnreal-Omni-2-8-step-distil-lora) | BF16，8 步 | Base、LoRA 和精确投影数据 |

下载的文件按仓库提交版本固定，权重有 LFS 校验值时会核对 SHA-256。仓库上传并开放后，预设才可下载。三套同时保存需要两百多 GiB 的 SSD 空间。可通过 `models.download_limit_gib` 调整下载上限。

Omni 2 发行版按阶段加载文本条件、DiT 与解码器，并根据空闲显存分配 DiT 常驻块。所需 RAM、显存和耗时随时长、画幅、参考数量与权重而变。小显存电脑先测试低分辨率短片。原生发行的对照环境见 [Omni 2 推理环境](../lynnreal-omni/docs/runtime.md)。首次准备视频运行库的安装记录在数据目录的 `video-setup.log`，页面和任务日志分别在 `gateway.log` 与 `worker.log`。

### 创作与 3D 渲染

如需启用创作页的导演模型，将完整的 `qwen3.8-27B-Director-W4A4-W8A8` 放在 `models/` 或同级 `lynnreal-omni/`，用支持 ModelOpt 混合精度的本机 vLLM 启动。以下示例从 `drama-platform/` 运行。

```bash
vllm serve ./models/qwen3.8-27B-Director-W4A4-W8A8 \
  --served-model-name qwen3.8-27B-Director-W4A4-W8A8 \
  --quantization modelopt_mixed --dtype bfloat16 --max-model-len 4096 \
  --host 127.0.0.1 --port 8000
```

端口 8000 上的本机模型就绪后再启动平台。短剧 Agent 还需要本地故事 harness，在配置中填写包含 `story_render.py` 的 `harness.root` 和对应的 `harness.director`。3D 渲染使用本地 Qwen、Blender 4.5 和 Base 加八步 LoRA，支持 4–120 秒、内置或自定义风格，以及 Blender 工程下载。安装 Blender 并将其加入 `PATH`，也可以通过 `code_video.blender` 指定程序。创作页会显示已就绪的功能。

## 上游框架与本项目设计

- **Infinite Canvas** 提供画布、节点和素材交互。保留上游 MIT 许可证。 [GitHub](https://github.com/basketikun/infinite-canvas) · [许可证](vendor/canvas/LICENSE)
- **LynnReal-Omni、Diffusers、SolarWM** 提供 H3 组件和推理接口。平台将这些接口接到本地模型发现、下载校验、素材引用和生成队列。 [LynnReal-Omni](https://github.com/LynnReal-AI/LynnReal-Omni) · [Diffusers](https://github.com/huggingface/diffusers) · [SolarWM](https://github.com/Junchao-cs/SolarWM)
- **ComfyUI** 提供工作流交换格式。导入器将可识别的 H3 节点、连接与媒体引用转换为画布节点。 [GitHub](https://github.com/Comfy-Org/ComfyUI)
- **FastAPI、PyTorch、Accelerate、Triton 和 SGLang** 分别用于本地服务、模型计算、权重卸载和可选算子。平台还实现了视频与音频参考统一输入、逐镜的场景和道具连续性检查、Blender 几何引导与 DiT 分镜渲染。 [FastAPI](https://github.com/fastapi/fastapi) · [PyTorch](https://github.com/pytorch/pytorch) · [Accelerate](https://github.com/huggingface/accelerate) · [Triton](https://github.com/triton-lang/triton) · [SGLang](https://github.com/sgl-project/sglang) · [Blender](https://github.com/blender/blender)
