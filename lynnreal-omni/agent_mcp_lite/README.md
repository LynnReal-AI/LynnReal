# Base 8 Lite MCP

**English** · [简体中文](README_zh-CN.md) · [Download ZIP](release/LynnReal-Base8-Lite-MCP.zip?raw=true) · [SHA-256](release/LynnReal-Base8-Lite-MCP.zip.sha256)

Generate video directly from your agent. In the included **4-second tunnel chase**, a first frame sets the car's appearance and lighting. A whitebox animation guides its position and the timing of each pass. The inputs, H3 prompt and seed match the Base 8 racing workflow.

For full model performance, use the [standard inference scripts](../README.md#quick-start) with the complete model bundles.

[![Tunnel chase first frame](../comfyui/examples/input/race_first.png)](../comfyui/prompts/race_4s.txt)

## Copy this to your agent

```text
Install Base 8 Lite MCP from https://raw.githubusercontent.com/LynnReal-AI/LynnReal/main/lynnreal-omni/agent_mcp_lite/release/LynnReal-Base8-Lite-MCP.zip for Codex. Follow AGENTS.md and ask me which extras to include with their download sizes. Reuse existing weights, download any missing files and run the included 4-second racing whitebox test. Return the MP4 and elapsed time.
```

The worker calls the ComfyUI Python core directly, without a browser or a workflow import. Base 8 with compact AdaLN tables, NVFP4 Qwen, the 26-layer Light VAE and the audio VAE total about 60.36 GiB. Weights download separately. After the first render, the worker stays resident by default, even when the client disconnects. Call `base8_lite_unload` to release GPU memory after the queue drains.

## Install on the GPU machine

Use Linux or WSL2 with an NVIDIA GPU, Python 3.12 with venv, FFmpeg with libx264, ffprobe and the Codex CLI. The installer uses PyTorch 2.7.1 with CUDA 12.6. Check the driver, available GPU memory, host RAM and disk space first. Keep the extracted directory in place. Run these commands in the directory containing `agent_mcp_lite`.

```bash
python3.12 agent_mcp_lite/install.py --download --codex
```

For a local model directory containing `diffusion_models`, `text_encoders` and `vae`, add `--models /data/models`. File names and hashes are in `agent_mcp_lite/weights.json`. The installer checks new downloads and creates separate Python environments for inference and MCP. Start a new Codex session to use `lynnreal-base8-lite`.

If you have a working H3 installation, reuse the engine and environment directly.

```bash
python3.12 agent_mcp_lite/install.py \
  --engine /data/ComfyUI --engine-python /data/env/bin/python \
  --models /data/ComfyUI/models --gpu 0 --codex
```

| Option | Effect |
|---|---|
| `--download` | Download missing weights and check existing file sizes |
| `--verify` | Also verify SHA-256 for existing files |
| `--gpu 1` | Select a single GPU. Defaults to the first visible GPU |
| `--idle-seconds -1` | Keep models resident indefinitely (default). Use `0` to exit after the queue drains or a positive number for an idle timeout in seconds |
| `--home /data/lite` | Change the installation, configuration and jobs root |
| `--input /data/media` | Set the allowed input directory |
| `--mcp-python /data/mcp/bin/python` | Reuse a Python environment with MCP SDK v1 |

**Upgrading an existing installation** · Unload the old worker and run the updated installer with your existing paths and `--download --idle-seconds -1` to pick up the audio VAE. Check for `idle_seconds: -1` in `base8_lite_info`. An existing configuration keeps its saved timeout until updated.

## Verify with the tunnel chase

The first command checks the MCP connection, weights and assets. The second renders the race. Pass the same `--home` if customized and use your MCP Python if you supplied one.

```bash
~/.lynnreal/base8-lite/mcp/bin/python agent_mcp_lite/smoke.py
~/.lynnreal/base8-lite/mcp/bin/python agent_mcp_lite/smoke.py --render
```

The installer copies [the first frame](../comfyui/examples/input/race_first.png), [the whitebox](../comfyui/examples/input/race_whitebox.mp4?raw=true) and [the original prompt](../comfyui/prompts/race_4s.txt) into `base8_lite_race/` inside the input directory. The test uses seed 20261209 and eight Euler steps. Expect a 1024 × 576 MP4 with 96 frames at 24 fps and four seconds of stereo sound. The video VAE encodes the whitebox. Qwen receives the text and the still image.

## Optional 1080p reconstruction

Add `--enhancement refiner` to the install command with `--download` for the shared 40.85 GB upgrade. For both stages use `--enhancement second` instead (40.93 GB total, 78.73 MB more if Refiner is present). The agent asks which extras to install and quotes the remaining download first.

Keep the 1024 × 576 draft size. Both options default to off. Place the optional files under `diffusion_models/omni2_1080p/` in the weights directory. Check `missing_1080p` and `missing_second_pass` with `base8_lite_info`.

- Set `enable_1080p=true` to reconstruct a 16:9 draft at 1920 × 1080 in one step.
- For whitebox and text-only requests, set both `enable_1080p=true` and `enable_second_pass=true` for three more steps of detail refinement. The original audio is preserved.

Run `smoke.py --enable-1080p` or `smoke.py --enable-second-pass` to validate the race example. Add `--render` to generate it. The receipt separates `sampling_s`, `refiner_s`, `second_pass_s` and `decode_save_s`.

The worker prefetches reconstruction weights when RAM permits. The second pass reuses offloaded draft tensors. Set `LYNNREAL_PREFETCH=0` before restarting the worker to disable read-ahead.

## Racing benchmark

The cold and warm runs below used `generate_audio=false`. New jobs default to stereo.

On one RTX 4090 48 GB, **the second 4-second clip took 7 min 36 s**, saving 123.25 seconds (21.3%) over the first run. The worker reused Base 8 Lite, Qwen and the Light VAE, encoded the inputs again and ran all eight sampling steps. Both MP4 files were byte-for-byte identical.

| Same racing inputs | Total | Sampling stage | Peak process VRAM | Peak PyTorch allocation |
|---|---:|---:|---:|---:|
| **Warm · second run** | **456.24 s** | 379.67 s | 46.87 GiB | 46.04 GiB |
| Cold · first run | 579.49 s | 401.54 s | 42.71 GiB | 41.99 GiB |

Total time runs from worker pickup through output validation. It includes input encoding, model transfers, sampling, decoding and saving. Installation, downloads and queue time are excluded. NVML sampled process memory every 0.2 seconds. The PyTorch column uses each job’s `peak_torch_gib`.

- **Inputs and output** · [First frame](../comfyui/examples/input/race_first.png), [whitebox](../comfyui/examples/input/race_whitebox.mp4?raw=true) and [original H3 prompt](../comfyui/prompts/race_4s.txt), `rewrite=false`. Silent 1024 × 576 video at 24 fps, 96 frames. Only the video VAE encodes the whitebox. Qwen receives text and the still image.
- **Inference** · Base 8 Lite with compact AdaLN tables, NVFP4 Qwen and the 26-layer FP16 Light VAE. Seed `20261209`, eight Euler steps, `simple` scheduler, video and audio sigma shifts of 12 and 3 respectively. PyTorch attention with 2 GiB VRAM reserved.
- **Environment** · Ubuntu 24.04, 10 vCPU quota, 100 GiB host RAM limit, NVIDIA driver 595.71.05, Python 3.12.14, PyTorch 2.7.1+cu126, ComfyUI core 0.35.0 (`f42b24efbe`), MCP SDK 1.27.2.

**Compare cold and warm starts with stereo** · Start with the worker unloaded and run the `smoke.py --render` command above twice in succession. Check that both jobs share a `pid` and the second `status.json` shows `warm=true` with `diffusion`, `text` and `vae` in `reused`. Each row represents one run with the OS file cache left intact. The benchmark used a 600-second idle timeout with 1.7 seconds between jobs. The worker stayed loaded. New installations default to unlimited residency.

## Generate with MCP

Call `base8_lite_info` for available modes, GPU and input paths. Pass `prompt` to `base8_lite_submit` with any of the inputs below. Use paths relative to the input folder. Defaults are 4 seconds, 1024 × 576, 24 fps and seed 0. Choose 1–15 whole seconds and dimensions divisible by 32, up to 1344 × 768 total pixels. The default preserves the prompt. Use `rewrite=true` for local H3 formatting.

| Mode | Additional input | Audio |
|---|---|---|
| Text to video | None | Stereo |
| First frame | `first_frame` | Stereo |
| Image reference | `image_refs` with 1–9 images | Stereo |
| Whitebox | `whitebox` | Stereo |
| First frame and whitebox | `first_frame` and `whitebox` | Stereo |

All modes generate a new stereo track. Set `generate_audio=false` in `base8_lite_submit` to export a silent MP4.

Use PNG, JPEG or WebP for stills and a purpose-built MP4, MOV or MKV for the whitebox. Describe camera movement in the prompt.

- A submission with `dry_run=true` returns `validated` after input and inventory checks.
- Poll `base8_lite_status(job_id, wait_seconds=20)` for up to 30 seconds per call. A completed job returns `video` and `receipt`.
- Recover the ten most recently updated jobs with `base8_lite_jobs`. Use `base8_lite_cancel(job_id)` to cancel queued work immediately or stop an active job at the next checkpoint.
- Call `base8_lite_unload` to release the GPU after the queue drains. Every new render runs all eight sampling steps.

Outputs are under `~/.lynnreal/base8-lite/jobs/<job_id>/`. Each job keeps the request, original and effective prompts, and status. Completed jobs add `video.mp4` and `video.sampling.json` with seed, timings, model reuse and peak PyTorch allocations. Check the job's `error.log` and the installation's `engine.log` for failures.

## Other clients and remote GPUs

Omit `--codex` and merge the server entry from `~/.lynnreal/base8-lite/mcp.json` into any stdio MCP client. For a remote GPU, install on that host without `--codex`. On your computer, replace the host and all three paths below with those from the GPU configuration. Use non-interactive SSH.

```bash
codex mcp add lynnreal-base8-lite -- ssh -T -o BatchMode=yes -o ServerAliveInterval=25 my-gpu /path/to/mcp/bin/python /path/to/agent_mcp_lite/server.py --config /path/to/config.json
```

Credentials stay on the client. Transfer inputs and results with a shared folder or scp.
