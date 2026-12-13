# Base 8 Lite MCP

**English** · [简体中文](README_zh-CN.md) · [Download ZIP](release/LynnReal-Base8-Lite-MCP.zip?raw=true) · [SHA-256](release/LynnReal-Base8-Lite-MCP.zip.sha256)

Generate video directly from your agent. In the included **4-second tunnel chase**, a first frame sets the car's appearance and lighting. A whitebox animation guides its position and the timing of each pass. The inputs, H3 prompt and seed match the Base 8 racing workflow.

[![Tunnel chase first frame](../comfyui/examples/input/race_first.png)](../comfyui/prompts/race_4s.txt)

## Copy this to your agent

```text
Install Base 8 Lite MCP from https://raw.githubusercontent.com/LynnReal-AI/LynnReal/main/lynnreal-omni/agent_mcp_lite/release/LynnReal-Base8-Lite-MCP.zip for Codex. Reuse existing weights, download any missing files and run the included 4-second racing whitebox test. Return the MP4 and elapsed time.
```

The worker calls the ComfyUI Python core directly, without a browser or a workflow import. Base 8 with compact AdaLN tables, NVFP4 Qwen, the 26-layer Light VAE and the audio VAE total about 60.36 GiB. Weights download separately. The worker stays available for ten minutes after a job so the next request can reuse the model objects.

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
| `--whitebox-only` | Skip the audio VAE when installing for silent whitebox rendering |
| `--gpu 1` | Select a single GPU. Defaults to the first visible GPU |
| `--idle-seconds 0` | Exit when the queue drains. Default is 600 seconds |
| `--home /data/lite` | Change the installation, configuration and jobs root |
| `--input /data/media` | Set the allowed input directory |
| `--mcp-python /data/mcp/bin/python` | Reuse a Python environment with MCP SDK v1 |

## Verify with the tunnel chase

The first command checks the MCP connection, weights and assets. The second renders the race. Pass the same `--home` if customized and use your MCP Python if you supplied one.

```bash
~/.lynnreal/base8-lite/mcp/bin/python agent_mcp_lite/smoke.py
~/.lynnreal/base8-lite/mcp/bin/python agent_mcp_lite/smoke.py --render
```

The installer copies [the first frame](../comfyui/examples/input/race_first.png), [the whitebox](../comfyui/examples/input/race_whitebox.mp4?raw=true) and [the original prompt](../comfyui/prompts/race_4s.txt) into `base8_lite_race/` inside the input directory. The test uses seed 20261209 and eight Euler steps. Expect a silent 1024 × 576 MP4 with 96 frames at 24 fps. The video VAE encodes the whitebox. Qwen receives the text and the still image.

## Generate with MCP

Call `base8_lite_info` for available modes, GPU and input paths. Pass `prompt` to `base8_lite_submit` with any of the inputs below. Use paths relative to the input folder. Defaults are 4 seconds, 1024 × 576, 24 fps and seed 0. Choose 1–15 whole seconds and dimensions divisible by 32, up to 1344 × 768 total pixels. The default preserves the prompt. Use `rewrite=true` for local H3 formatting.

| Mode | Additional input | Audio |
|---|---|---|
| Text to video | None | Stereo |
| First frame | `first_frame` | Stereo |
| Image reference | `image_refs` with 1–9 images | Stereo |
| Whitebox | `whitebox` | Silent |
| First frame and whitebox | `first_frame` and `whitebox` | Silent |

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
