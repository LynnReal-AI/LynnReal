# Installing Omni 2 in ComfyUI

## Ask which version to install

For a general ComfyUI installation request, ask one question in the user's language **before downloading or installing anything**. Use an interactive choice if available, otherwise show the two numbered options in chat. Wait for the answer. If the user already named a version, follow that choice directly. A request to compare versions is still an open choice.

**你想安装哪一版？**

1. **Base 8 步生成（超强白模参考，超强画质）** · 首帧图 + 白模视频，4 秒立体声赛车示例
2. **Flash 3 步生成（超快速度，精细画质）** · 双图参考 + 立体声，5 秒甲兽测试

**Which version would you like to install?**

1. **Base 8 steps** · Precise whitebox control and high fidelity. First frame + whitebox, 4-second racing example with stereo sound.
2. **Flash 3 steps** · Fast generation and fine detail. Two images + stereo audio, 5-second creature test.

Install only the requested variant. Flash 30 remains available on explicit request through the Flash starter. If the user wants both, reuse the common files.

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
