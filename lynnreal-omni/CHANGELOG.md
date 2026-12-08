# Changelog

## Omni 2

- Added Standard Base, Standard 8-step distillation, Flash, Flash 3-step distillation,
  and 1080p regeneration bundles with native sampling launchers.
- Added single-pass streaming for T2V, single-image TI2V, mixed, pose, and mesh rendering.
  Audiovisual modes reuse both video and stereo audio states across chunks.
- Enabled local H3 prompt structuring for natural-language input and added
  `--no-prompt-rewrite` for fixed-input replays.
- Verified 32 cases with one NVIDIA H100 or H200 per run.
- Added the [Omni 2 prompt and inference skill](skills/lynnreal-omni-2/SKILL.md).

[Release verification](verification/recheck_20261206.json)
