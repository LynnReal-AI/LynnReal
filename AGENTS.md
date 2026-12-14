# Install LynnReal Omni 2

Treat “帮我安装 LynnReal Omni 2”, “Install LynnReal-Omni 2”, and spelling variants such as “LynnReal Omini 2” as general installation requests. In Codex, use local Lite MCP and register it with Codex unless the user requests another interface. Honor explicit ComfyUI, standard script, remote host or download-only requests.

## 1. Choose a version

When no variant is specified, **ask which version to install and wait for the answer before installing or downloading files**. Use the user's language. Present Base 8 first and preselect it if the interface supports a default. A preselection alone is not a response. If the user asks for the default or delegates the choice, use Base 8. Honor a named version directly. Flash without a step count means Flash 3.

**想安装哪个版本？ / Which version would you like to install?**

1. **Base 8（默认推荐 / Recommended）** · 8 步，适合高画质生成和白模渲染。High fidelity and whitebox rendering.
2. **Flash 3** · 3 步，适合快速出片和多图参考。Fast generation with image references.
3. **Flash 30** · 30 步，适合需要更多采样步数的多图参考。Image references with a longer sampling schedule.

## 2. Follow the selected guide

Work from `lynnreal-omni`. Keep the user's selection across guides. Ask about optional weights below before starting a model download.

- **Base 8 MCP** · Follow [the Base 8 guide](lynnreal-omni/agent_mcp_lite/AGENTS.md). Use the Base 8 starter or pass `--variant base8` in the source checkout. The included example is a four-second tunnel chase.
- **Flash MCP** · Follow [the Flash guide](lynnreal-omni/agent_mcp_lite/FLASH_AGENTS.md) with `--variant flash3` or `--variant flash30`. The example uses two still images.
- **ComfyUI** · Follow [the workflow guide](lynnreal-omni/comfyui/AGENTS.md) for the selected variant.

For local Codex MCP installs, check the host requirements first, use `--codex` and verify registration and connectivity. Run a render only if requested.

## 3. Optional downloads for Lite MCP and ComfyUI

After choosing Base 8, Flash 3 or Flash 30, **ask about optional weights before downloading**. This covers both ComfyUI and MCP, including when the variant is already known. Ask once in the user's language and wait for the choice. Honor an explicit choice already made. Choosing a variant alone does not select any extras.

Check the target models directory with `python comfyui/custom_nodes/ComfyUI-LynnReal-Omni2-Native/enhancements.py --models MODELS --variant VARIANT` from `lynnreal-omni`. Use `base8`, `flash3` or `flash30`. Without `--download` this checks local files offline. Quote only missing bytes per choice, separately from required weights. Shared files count once. If everything is present, report reuse.

**还要下载哪些增强权重？** / **Which optional weights should I download?**

- 仅基础生成，额外 0 GB / Standard generation only, +0 GB (default).
- 1080p 单步精修，额外约 40.85 GB / One-step Refiner, +40.85 GB including the latent upscaler.
- **Base 8 only** · 精修与三步二采，合计约 40.93 GB / Refiner plus second pass, +40.93 GB total. If Refiner is installed, only 78.73 MB remains. Omit this option for Flash.

Download only the selection. Keep generation switches off until the user requests enhanced output. For download-only requests, respect explicit filenames.
