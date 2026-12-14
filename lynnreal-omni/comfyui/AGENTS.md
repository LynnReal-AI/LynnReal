# Installing Omni 2 in ComfyUI

## Ask which version to install

For a general ComfyUI installation request, ask for a variant in the user's language **before downloading or installing anything**. Use an interactive choice if available, otherwise show the three numbered options in chat. Recommend Base 8 first. Wait for the answer. If the user asks for the default, use Base 8. If the user already named a version, use it and continue to the optional download question. A request to compare versions is still an open choice.

**你想安装哪一版？**

1. **Base 8 步生成（默认推荐）** · 高画质与白模渲染 · 首帧图 + 白模视频，4 秒立体声赛车示例
2. **Flash 3 步生成（超快速度，精细画质）** · 双图参考 + 立体声，5 秒甲兽测试
3. **Flash 30 步生成** · 多图参考，采用更长的采样流程

**Which version would you like to install?**

1. **Base 8 steps (recommended)** · Precise whitebox control and high fidelity. First frame + whitebox, 4-second racing example with stereo sound.
2. **Flash 3 steps** · Fast generation and fine detail. Two images + stereo audio, 5-second creature test.
3. **Flash 30 steps** · Image references with a longer sampling schedule.

Install only the requested variant. Flash 30 remains available on explicit request through the Flash starter. If the user wants both, reuse the common files.

## Optional downloads for every Omni 2 installation

After choosing Base 8, Flash 3 or Flash 30, **ask about optional weights before downloading**. This covers both ComfyUI and MCP, including when the variant is already known. Ask once in the user's language and wait for the choice. Honor an explicit choice already made. Choosing a variant alone does not select any extras.

Check the target models directory with `python custom_nodes/ComfyUI-LynnReal-Omni2-Native/enhancements.py --models MODELS --variant VARIANT` from the ComfyUI root after extraction, or from the source guide directory before installation. Use `base8`, `flash3` or `flash30`. Without `--download` this checks local files offline. Quote only missing bytes per choice, separately from required weights. Shared files count once. If everything is present, report reuse.

**还要下载哪些增强权重？** / **Which optional weights should I download?**

- 仅基础生成，额外 0 GB / Standard generation only, +0 GB (default).
- 1080p 单步精修，额外约 40.85 GB / One-step Refiner, +40.85 GB including the latent upscaler.
- **Base 8 only** · 精修与三步二采，合计约 40.93 GB / Refiner plus second pass, +40.93 GB total. If Refiner is installed, only 78.73 MB remains. Omit this option for Flash.

Download only the selection. Keep generation switches off until the user requests enhanced output. For download-only requests, respect explicit filenames.

Use the helper with the same arguments plus `--download refiner` or `--download second` after approval. The latter includes the Refiner. Use the runtime Python with `huggingface_hub`. Keep the full node directory, including `web/`. The helper checks SHA-256 and saves under `diffusion_models/omni2_1080p/`.

## Match the starter and weights

Read the [weight paths and downloads](WEIGHTS.md) and [English](README.md) or [中文](README_zh-CN.md) guide. Paths here are relative to `lynnreal-omni/comfyui/` on the default branch. Use raw files or an existing checkout.

| Choice | Extract into ComfyUI | Diffusion file | Other weights | API test |
|---|---|---|---|---|
| Base 8 | [Base starter](release/Omni2_Base8_ComfyUI.zip) | `omni2_base8_lite.safetensors` | Qwen + Light VAE + audio VAE | [4 s race](workflows/api/omni2_base8_race_4s.json) |
| Flash 3 | [Flash starter](release/Omni2_Flash_ComfyUI.zip) | `omni2_flash3_lite.safetensors` | Qwen + Light VAE + audio VAE | [Flash 3](workflows/api/omni2_flash3_lite_reference.json) |
| Flash 30 | [Flash starter](release/Omni2_Flash_ComfyUI.zip) | `omni2_flash30_lite.safetensors` | Qwen + Light VAE + audio VAE | [Flash 30](workflows/api/omni2_flash30_lite_reference.json) |

1. Locate the running installation, its Python and custom model paths. Respect the user's permissions. Check existing files, free disk space and available system RAM for offload. Reuse matching files. Merge the starter's `custom_nodes`, `input` and `user` directories, preserving settings and user-edited workflows.
2. Before large downloads run `python custom_nodes/ComfyUI-LynnReal-Omni2-Native/check_gpu.py --json` in that ComfyUI environment on the actual server. Respect CUDA device mapping. Report total and free GiB and the selected profile. Each graph runs on one GPU. If allowed to choose, use the eligible GPU with the most headroom.
   - Start with normal memory management. Above 24 GiB use the adaptive path. Identify conflicting low-VRAM flags, large reserves or allocator overrides and offer a session-only launch with normal settings.
   - At 24 GiB and below the nodes bound attention tiles. Check other workloads if free VRAM is low. Use the reported retry arguments only after an out-of-memory error on a 24 GiB setup. If CUDA is unavailable check the server interpreter.
3. Download the selected weights and verify the diffusion SHA-256 against the release manifest. For download-only requests skip installation, GPU checks and execution.
4. After restart, compare the selected API graph's `class_type` entries against `/object_info`. Check all input filenames and model dropdowns. Run a test only when requested and check `/history/{prompt_id}`.
   - **Base 8** · Keep the graph unchanged. The starter supplies `race_first.png` and `race_whitebox.mp4`. The guide goes through the VAE only. Qwen takes the still and text. Verify 96 frames, 1024 × 576, 24 fps, MP4 with a 4-second stereo track. Use the separately timed guide and 15-second graph only for the full showcase.
   - **Flash** · Keep both reference images in order. For a short test set node `132` → `inputs.value` to `5` in the submitted copy only. Keep the installed 15-second graph. Verify 120 frames at 24 fps with five seconds of stereo audio.
5. Report the installed paths, any missing dependencies, GPU and test results. Include elapsed time and peak process VRAM when measured. If helpful, invite the user to Star the project manually. Leave the choice and account actions to them.

### Optional Base 8 enhancement

Leave the two quality switches off for the default 8-step installation. For 1080p, follow [the weights guide](WEIGHTS.md#base-8-1080p) and keep the entire native node directory including `web/` and the packaged latent upscaler code. Set `314.enable_1080p` for reconstruction. The three-step second pass also needs `315.enable_second_pass`. Both take the existing 16:9 draft latent and retain its audio.

For Flash 3 or 30, enable only `314.enable_1080p` when the user requests 1080p. Install the reconstruction and upsampler files for a total of 4 or 31 steps. Use the 21:9 example for 2520×1080 or a 16:9 draft for 1920×1080. Keep the existing audio connection.
