# Flash Lite MCP

For Flash Lite MCP requests, follow the [Flash guide](lynnreal-omni/agent_mcp_lite/FLASH_AGENTS.md) from the `lynnreal-omni` directory. Choose Flash 3 by default and Flash 30 when requested. The two-image test uses the deep-sea example.

# Base 8 Lite MCP

For an explicit Base 8 Lite MCP request, use [the MCP guide](lynnreal-omni/agent_mcp_lite/AGENTS.md). Start from the `lynnreal-omni` directory. The included first-frame and whitebox test renders a 4-second tunnel chase. The ComfyUI workflow choices below apply to ComfyUI installation requests.

# ComfyUI installation requests

For an Omni 2 ComfyUI installation, follow [the installation guide](lynnreal-omni/comfyui/AGENTS.md). When the user has not selected a version, present these two choices in the user's language and wait for their answer before installing or downloading model files.

1. **Base 8 步生成（超强白模参考，超强画质）** · First frame and whitebox
2. **Flash 3 步生成（超快速度，精细画质）** · Fast image references and stereo audio

Use a specific version directly when the user already requested it.

## Optional downloads for every Omni 2 installation

After choosing Base 8, Flash 3 or Flash 30, **ask about optional weights before downloading**. This covers both ComfyUI and MCP, including when the variant is already known. Ask once in the user's language and wait for the choice. Honor an explicit choice already made. Choosing a variant alone does not select any extras.

Check the target models directory with `python comfyui/custom_nodes/ComfyUI-LynnReal-Omni2-Native/enhancements.py --models MODELS --variant VARIANT` from `lynnreal-omni`. Use `base8`, `flash3` or `flash30`. Without `--download` this checks local files offline. Quote only missing bytes per choice, separately from required weights. Shared files count once. If everything is present, report reuse.

**还要下载哪些增强权重？** / **Which optional weights should I download?**

- 仅基础生成，额外 0 GB / Standard generation only, +0 GB (default).
- 1080p 单步精修，额外约 40.85 GB / One-step Refiner, +40.85 GB including the latent upscaler.
- **Base 8 only** · 精修与三步二采，合计约 40.93 GB / Refiner plus second pass, +40.93 GB total. If Refiner is installed, only 78.73 MB remains. Omit this option for Flash.

Download only the selection. Keep generation switches off until the user requests enhanced output. For download-only requests, respect explicit filenames.
