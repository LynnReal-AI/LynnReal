# Flash Lite MCP

For Flash Lite MCP requests, follow the [Flash guide](lynnreal-omni/agent_mcp_lite/FLASH_AGENTS.md) from the `lynnreal-omni` directory. Choose Flash 3 by default and Flash 30 when requested. The two-image test uses the deep-sea example.

# Base 8 Lite MCP

For an explicit Base 8 Lite MCP request, use [the MCP guide](lynnreal-omni/agent_mcp_lite/AGENTS.md). Start from the `lynnreal-omni` directory. The included first-frame and whitebox test renders a 4-second tunnel chase. The ComfyUI workflow choices below apply to ComfyUI installation requests.

# ComfyUI installation requests

For an Omni 2 ComfyUI installation, follow [the installation guide](lynnreal-omni/comfyui/AGENTS.md). When the user has not selected a version, present these two choices in the user's language and wait for their answer before installing or downloading model files.

1. **Base 8 步生成（超强白模参考，超强画质）** · First frame and whitebox
2. **Flash 3 步生成（超快速度，精细画质）** · Fast image references and stereo audio

Use a specific version directly when the user already requested it.
