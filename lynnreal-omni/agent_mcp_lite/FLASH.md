# Flash Lite MCP

**English** · [简体中文](FLASH_zh-CN.md) · [Download ZIP](release/LynnReal-Flash-Lite-MCP.zip?raw=true) · [SHA-256](release/LynnReal-Flash-Lite-MCP.zip.sha256)

**Start with Flash 3.** Generate stereo video in three steps from text, a first frame or 1–9 reference images. Flash 30 uses its own checkpoint and a full 30-step schedule. Both run directly from your agent without a browser.

For full model performance, use the [standard inference scripts](../README.md#quick-start) with the complete model bundles.

## Copy this to your agent

```text
Install Flash 3 Lite MCP for Codex from https://raw.githubusercontent.com/LynnReal-AI/LynnReal/main/lynnreal-omni/agent_mcp_lite/release/LynnReal-Flash-Lite-MCP.zip. Follow AGENTS.md and ask me which extras to include with their download sizes. Reuse existing weights, run the included 5-second two-image deep-sea demo and return the MP4 and elapsed time.
```

## Choose a version

| Version | Installer option | Weight files on disk | Tool prefix |
|---|---|---:|---|
| **Flash 3** | `--variant flash3` | 38.77 GiB | `flash3_lite_` |
| Flash 30 | `--variant flash30` | 42.55 GiB | `flash30_lite_` |

Both use the same Qwen, Light VAE and audio VAE files. The installer fetches the selected diffusion model and missing shared files. Each version gets its own server, queue and resident process.

## Install

Use Linux or WSL2 on an NVIDIA GPU host with Python 3.12, venv, FFmpeg with libx264, ffprobe and the Codex CLI. The default runtime uses PyTorch 2.7.1 with CUDA 12.6. Keep the extracted folder and run the following from the directory containing `agent_mcp_lite`.

```bash
python3.12 agent_mcp_lite/install.py --variant flash3 --download --codex
```

- To reuse weights, add `--models /data/ComfyUI/models`. The folder should contain `diffusion_models`, `text_encoders` and `vae`. For an existing default Base 8 installation, use `--models ~/.lynnreal/base8-lite/models`. New downloads get SHA-256 checks automatically. Use `--verify` for existing files.
- For Flash 30, replace `flash3` with `flash30`. Both Flash installations default to `~/.lynnreal/models`. Use `--gpu 1` to select a GPU. Before switching models on one GPU, call the active model's unload tool.
- For other clients, omit `--codex` and merge the entry from `~/.lynnreal/flash3-lite/mcp.json` into the client configuration. For remote use, install on the GPU host and run the generated Python command and arguments over SSH with stdio.

## Deep-sea reference test

**[Watch the 5-second Flash 3 result](release/deepsea_flash3_mcp_5s.mp4?raw=true)** · A cold run took 192.90 seconds on a single RTX 4090 48 GB, including model loading, sampling and output validation. The MP4 contains 120 frames and a 32 kHz stereo track.

| Picture 1 · Creature and damaged platform | Picture 2 · Helicopter |
|---|---|
| ![Creature and platform](../comfyui/examples/input/deepsea_Picture1_platform_destroyed.png) | ![Helicopter](../comfyui/examples/input/deepsea_Picture2_aircraft.png) |

The installer copies the two images and the [original prompt](../comfyui/prompts/deepsea.txt) to `flash_lite_deepsea/` under the input directory. The test matches the workflow's image order, seed 777, 1792×768 resolution, 24 fps, Euler sampler, simple scheduler and video/audio shifts of 12/3. The default is 5 seconds. Add `--seconds 15` for the full sequence.

```bash
~/.lynnreal/flash3-lite/mcp/bin/python agent_mcp_lite/smoke.py --variant flash3
~/.lynnreal/flash3-lite/mcp/bin/python agent_mcp_lite/smoke.py --variant flash3 --render
```

The first command validates connectivity, weights and inputs. The second renders the clip. For Flash 30, change both the Python path and the variant. Use the matching MCP interpreter and `--home` for custom installations.

## Optional one-step 1080p

Add `--enhancement refiner` to the install command with `--download` for the shared 40.85 GB upgrade. The agent asks which extras to install and quotes the remaining download first.

Pass `enable_1080p=true` to `flash3_lite_submit` or `flash30_lite_submit`. The default is off. A 21:9 draft produces 2520 × 1080 and a 16:9 draft produces 1920 × 1080, preserving the original audio. Total steps are 4 and 31 respectively.

Place `omni2_refiner.safetensors`, `minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors` and `provenance.json` in `diffusion_models/omni2_1080p/` under the models directory. Both variants share these files. Check `missing_1080p` with the corresponding `lite_info` tool. Add `--enable-1080p` to the smoke test and `--render` to generate. Read-ahead starts automatically when host memory permits. Set `LYNNREAL_PREFETCH=0` before restarting the worker to disable it.

## Agent tools

Call `flash3_lite_info` to check the GPU, variant, steps and paths. Place images in the input directory. For example, pass this text-only request to `flash3_lite_submit`.

```json
{"prompt":"A slow push toward a white lighthouse in the morning mist. Waves grow louder.","seconds":5,"width":896,"height":384,"seed":777}
```

- Use `first_frame` for an opening frame or `image_refs` for paths ordered by picture number. Paths are relative to the input directory. Use 1–15 seconds and multiples of 32 up to 1792×768 total pixels.
- The defaults preserve the prompt and generate stereo. Set `generate_audio=false` for a silent clip, `rewrite=true` for the local prompt template or `dry_run=true` to check inputs.
- Save the returned `job_id`. Poll `flash3_lite_status` for `completed`, then read `video`, `receipt` and `elapsed_s`. Use `flash3_lite_jobs` to recover IDs and `flash3_lite_cancel` to cancel a job.
- The model stays resident indefinitely by default. Call `flash3_lite_unload` to release GPU memory when the queue drains. Install with `--idle-seconds 0` for automatic release.
