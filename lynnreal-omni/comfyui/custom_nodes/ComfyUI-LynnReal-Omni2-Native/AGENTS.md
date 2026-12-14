# Optional downloads for every Omni 2 installation

After choosing Base 8, Flash 3 or Flash 30, **ask about optional weights before downloading**. This covers both ComfyUI and MCP, including when the variant is already known. Ask once in the user's language and wait for the choice. Honor an explicit choice already made. Choosing a variant alone does not select any extras.

Check the target models directory with `python custom_nodes/ComfyUI-LynnReal-Omni2-Native/enhancements.py --models MODELS --variant VARIANT` from the ComfyUI root. Use `base8`, `flash3` or `flash30`. Without `--download` this checks local files offline. Quote only missing bytes per choice, separately from required weights. Shared files count once. If everything is present, report reuse.

**还要下载哪些增强权重？** / **Which optional weights should I download?**

- 仅基础生成，额外 0 GB / Standard generation only, +0 GB (default).
- 1080p 单步精修，额外约 40.85 GB / One-step Refiner, +40.85 GB including the latent upscaler.
- **Base 8 only** · 精修与三步二采，合计约 40.93 GB / Refiner plus second pass, +40.93 GB total. If Refiner is installed, only 78.73 MB remains. Omit this option for Flash.

Download only the selection. Keep generation switches off until the user requests enhanced output. For download-only requests, respect explicit filenames.

Use the helper with the same arguments plus `--download refiner` or `--download second` after approval. The latter includes the Refiner. Use the runtime Python with `huggingface_hub`. Keep the full node directory, including `web/`. The helper checks SHA-256 and saves under `diffusion_models/omni2_1080p/`.
