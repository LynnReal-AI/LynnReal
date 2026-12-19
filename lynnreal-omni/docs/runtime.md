# 推理环境

## 原生采样与复现

采样器按 GPU 架构选择注意力后端：Hopper 使用 FA3，RTX 4090 使用 PyTorch Flash SDPA；两条路径均执行原生数值检查。4090 环境可跳过下方 Hopper FA3 的编译安装，其余依赖照常安装。48GB 卡的已测驻留参数见 [ComfyUI 配置](../comfyui/README_zh-CN.md)。

原生采样器的参考验证环境为单张 NVIDIA H100 或 H200、Python 3.12、PyTorch 2.7.1（CUDA 12.6）及 Hopper FlashAttention-3。复现发行报告时使用相同的 GPU 型号、采样设置和依赖版本。运行需要兼容的 CUDA 驱动，以及 `ffmpeg` 和 `ffprobe`。从源码编译 FA3 还需要 CUDA Toolkit、C++ 编译器、Ninja 和足够的内存。

通过网页在自己的电脑上运行 Omni 2 时，按 Drama Platform 的指南准备本机 NVIDIA CUDA GPU、系统内存和 SSD 空间。实际可选配置取决于显卡架构、可用显存和模型包。 [本机部署](../../drama-platform/README.md#本机部署)

在独立环境中，从 LynnReal 仓库根目录进入 `lynnreal-omni/`。以下命令都从该目录执行。

```bash
cd lynnreal-omni
python -m pip install --index-url https://download.pytorch.org/whl/cu126 \
  torch==2.7.1 torchvision==0.22.1 torchaudio==2.7.1
python -m pip install -r requirements.txt ninja packaging
```

下面的命令固定依赖源码版本，并应用 [H3 兼容补丁](../script/runtime/diffusers-h3.patch)。如果之前因缺少补丁而中断，更新 LynnReal 仓库后，已有指定版本的 Diffusers 源码可从 `git apply --check` 这一步继续。已应用补丁的环境无需重复应用。

```bash
mkdir -p .runtime
git clone https://github.com/huggingface/diffusers.git .runtime/diffusers
git -C .runtime/diffusers checkout --detach abc5e9bf71fd38f53cd471bc3acaa84bc5ecbfdc
git -C .runtime/diffusers apply --check ../../script/runtime/diffusers-h3.patch
git -C .runtime/diffusers apply ../../script/runtime/diffusers-h3.patch
python -m pip install .runtime/diffusers
python -c "from diffusers.models.transformers.transformer_minimax_h3 import MiniMaxH3TransformerBlock as Block; print(Block.set_training_feed_forward_chunking)"

git clone https://github.com/Junchao-cs/SolarWM.git .runtime/SolarWM
git -C .runtime/SolarWM checkout --detach 2fe1ea9aca072f787bbba07ee9380b0e1ea7563b
python -m pip install .runtime/SolarWM

git clone https://github.com/Dao-AILab/flash-attention.git .runtime/flash-attention
git -C .runtime/flash-attention checkout --detach ce088ab9ce0fc0434dcd8afa0a791da9fcc3a820
python -m pip install --no-build-isolation .runtime/flash-attention/hopper
```

在 [推理命令](inference.md) 后加上 `--dry-run`，可检查模型文件和输入格式。正式复采样时固定种子与输入条件。

## Same-seed comparisons

Apply the [H3 patch](../script/runtime/diffusers-h3.patch) to the pinned Diffusers revision for both Base and Flash. The patch supplies the block methods used by the sampler. [Omni’s runtime](../model/runtime.py) installs the inference block forward, projection dtype overrides and pointwise kernels.

For Flash 3-step, the loader sets `fast_adaln` and `fp32_adaln`, but the [released forward path](../model/flash_transformer.py) does not branch on either flag. It computes the time embedding with autocast disabled. AdaLN applies SiLU before casting to the projection weight dtype. Keep this order when reproducing the sampler.
