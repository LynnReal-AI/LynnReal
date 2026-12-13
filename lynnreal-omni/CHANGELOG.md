# Changelog

## Omni 2

- **2026-12-13** · Released [Base 8 Lite MCP](agent_mcp_lite/README.md) with
  six agent tools, resident model reuse and a four-second racing example
  using a first frame and a whitebox.

- Added Standard Base, Standard 8-step distillation, Flash, Flash 3-step distillation,
  and 1080p regeneration bundles with native sampling launchers.
- Added single-pass streaming for T2V, single-image TI2V, mixed, pose, and mesh rendering.
  Audiovisual modes reuse both video and stereo audio states across chunks.
- Added five-second V2V continuation for T2V and aligned body and hand pose,
  with compressed video history, stereo audio history and a reproducible
  [hand pose example](examples/streaming/).
- Enabled local H3 prompt structuring for natural-language input and added
  `--no-prompt-rewrite` for fixed-input replays.
- Added the [Omni 2 prompt and inference skill](skills/lynnreal-omni-2/SKILL.md).
