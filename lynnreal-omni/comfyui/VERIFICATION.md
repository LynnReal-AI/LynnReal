# Archived script bridge checks · 2026-12-09

See the [current native workflows](README.md) for installation and benchmarks.

The native-runtime bridge was exercised through real ComfyUI `/prompt`
requests on H100 80 GB GPUs. Tests used ComfyUI commit
`29dcf48dd1e260f172dc055e774edaa1513460b1`, Python 3.12.13 for the native
sampler, PyTorch 2.7.1+cu126, the patched native Diffusers implementation,
and Hopper FA3. The ComfyUI host used Python 3.12.14.

## Dual-image generation

All variants received the same two static appearance images, structured
six-section reference prompt, seed 20261209, 832×480 canvas and 48 output
frames. Prompt rewriting was disabled. Camera movement was described in text.
No source video, motion trajectory or frame sequence conditioned these tests.

| Variant | Actual forwards | Video | Audio | Full decode |
|---|---:|---|---|---|
| Base | 30 | 832×480, 48 frames, 24 fps, 2.000 s | AAC, 2.000 s | Passed |
| Base + distillation adapter | 8 | Same dimensions and timing | AAC, 2.000 s | Passed |
| Flash 30 | 30 | Same dimensions and timing | AAC, 2.000 s | Passed |
| Flash 3 | 3 | Same dimensions and timing | AAC, 2.000 s | Passed |

The eight-step receipt records `projection_state/projections.json`.
All four ComfyUI histories report successful execution. Contact sheets show
both referenced subjects. These integration checks cover execution, reference
presence, media dimensions, timing and decoding.

## 1080p second pass

A real ComfyUI request restored the generated Flash 3 clip using the supplied
8-step repair pipeline, seed 9182, exact rank-384 projection replay and the
verified detail LoRA at scale 1.0. All eight forwards retained 34,680 aligned
reference rows. The final output is 1920×1080, 48 frames, 24 fps and 2.000 s.
Its full video/audio decode passed and ComfyUI reported success. The active
picture is 1872×1080 with 24-pixel side bars, preserving the input aspect ratio.

The copied AAC packet SHA-256 is identical before and after restoration:
`d2fe70e69016b1cc3c90c3612b2fedef9ef423a30c406bcb228a74fb4a5f307c`.
The input was this test's own generated clip. GPU restoration was checked on
one window; multi-window cutting, padding and muxing were checked on CPU fixtures.

## Interface and failure handling

- All four UI JSON graphs passed link/socket checks and loaded in ComfyUI.
- API requests validated and reached the custom nodes without missing nodes.
- CPU subprocess tests cover nonzero exit, missing output, and interruption.
- Five FFmpeg/window tests passed, covering cropped 24 fps output, offset
  windows, one/eight-frame shot padding, multi-window muxing, and full coverage
  for 48, 120, 360 and 384 frames plus explicit cuts.
- A 72-frame two-window CPU fixture retained all 72 frames and its 3 s duration.
- The first GPU restoration exposed FFmpeg defaulting to 25 fps after cropping.
  A CPU reproducer confirmed 48 frames became 49 frames; explicit encoder timing
  fixed this. Short-shot padding also required restoring the filter frame rate
  after `setpts`. Failed runs now preserve their intermediates for diagnosis.

The GPU results cover the Linux/H100 configurations listed above. Further testing
is needed for other platforms, minimum VRAM, additional reference modes and
streaming. Each subprocess reloads the model components, so end-to-end timings
include cold startup.

[Original-script output and speed comparison](PARITY.md)

## Whitebox hourglass · original prompt

An earlier hourglass version of `omni2_whitebox_render.json` was executed through ComfyUI
with Base 30, `white-without-image`, one user-supplied structure video and the
complete supplied prompt unchanged. No appearance image was added; automatic
prompt rewriting was disabled. The original soundscape text was retained,
while the native white-render task itself generated no audio.

The six-second 1920×1080/30 fps input was aligned by the native reference loader
to the target 24 fps clock. Output: 1024×576, 144 frames, 24 fps, exactly six
seconds. Complete decoding passed. Contact sheets show glass, metal, wood and
sand materials with the reference-driven scene progression.

A simultaneous direct run of the original server script used the same input,
prompt, seed 20261209 and parameters. Both the video latent SHA-256 and complete
MP4 file SHA-256 matched; SSIM was 1.0. Mean later-step times were 18.685 s for
ComfyUI and 18.626 s for the original script. The new UI graph passed link and
widget-value checks, and its API request executed without node errors.

An earlier attempt using an edited prompt was cancelled when the user requested
verbatim preservation. It is excluded from these results. The published workflow
and prompt file contain the original supplied text.

## Current default · robot assembly

The default whitebox example now uses `04-robot-assembly-whitebox.mp4` and the
verbatim `robot_assembly_whitebox.txt` prompt. The hourglass results above are
retained as historical parity evidence. No sampler or conditioning logic was
changed for the new example: the structure video goes through the VAE, and
Qwen receives text only.

A real ComfyUI request with Base 30, seed 20261209 and rewriting disabled
produced 1024×576, 144 frames at 24 fps, exactly six seconds, without audio.
Full decoding passed. The native receipt confirms one structure reference,
30 forwards and the original prompt hash. Mean later-step time was 18.430 s.
Contact sheets show the incoming parts, progressive assembly and completed
armoured machine. This example was not separately rerun through the direct CLI;
the unchanged white-render path's direct-CLI parity was checked on the hourglass.


## RTX 4090 48 GB · 2026-12-10

Each request used one GPU. The native runtime used Python 3.12.13,
PyTorch 2.7.1+cu126 and validated PyTorch Flash SDPA. Four physical GPUs
were available for independent requests. The original prompts and references
were retained, with prompt rewriting disabled.

| Configuration | Output | Actual forwards | Result |
|---|---|---:|---|
| Base 30 | 832×480, 120 / 360 frames, 24 fps | 30 | Both passed |
| Base 8 LoRA | Same 5 / 15 second outputs | 8 | Both passed |
| Flash 30 | Same 5 / 15 second outputs | 30 | Both passed |
| Flash 3 | Same 5 / 15 second outputs | 3 | Both passed |
| Robot whitebox, Base 30 | 1024×576, 144 frames, 24 fps | 30 | Passed |
| 1080p second pass | 1920×1080, 120 frames, 24 fps | 24 across 3 windows | Passed |

Core generation includes native 32 kHz AAC. Whitebox uses the original
structure video through the VAE, with zero Qwen references and no audio.
The second pass retains 44 + 36 + 40 frames and copies the input AAC packets
exactly. Every output passed full decoding.

Flash 3 uses 12 resident blocks for 5 seconds; 15-second requests use 8.
The second pass uses 8 and alternates Qwen/VAE residency while reusing its
window encoders. Flash 3's 5-second workflow/native comparison produced
identical video/audio latents and AAC packets; decoded video SSIM was
0.994759, compared with 0.992317 for a native/native repeat.

The published integration selects the validated backend by GPU architecture
and includes the tested second-pass offload changes. CPU regression checks
cover backend selection, subprocess handling and video windows. The server
was unavailable for a fresh GPU run during the 2026-12-11 repository sync;
the GPU results above are from the December 10 validated snapshot.
