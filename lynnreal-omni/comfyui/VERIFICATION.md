# GPU integration checks · 2026-12-09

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
both referenced subjects; these are integration smoke tests, not a ranking
of model quality or a full motion-fidelity evaluation.

## 1080p second pass

A real ComfyUI request restored the generated Flash 3 clip using the supplied
8-step repair pipeline, seed 9182, exact rank-384 projection replay and the
verified detail LoRA at scale 1.0. All eight forwards retained 34,680 aligned
reference rows. The final output is 1920×1080, 48 frames, 24 fps and 2.000 s.
Its full video/audio decode passed and ComfyUI reported success. The active
picture is 1872×1080 with 24-pixel side bars, preserving the input aspect ratio.

The copied AAC packet SHA-256 is identical before and after restoration:
`d2fe70e69016b1cc3c90c3612b2fedef9ef423a30c406bcb228a74fb4a5f307c`.
The input was this test's own generated clip, not external footage used to
condition a camera-reproduction request. Multi-window GPU restoration has not
yet been tested; its cutting, padding and muxing were checked on CPU fixtures.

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

These checks do not establish Windows support, consumer-GPU minimum VRAM,
hosted-platform readiness, all reference modalities, long streaming generation,
or superiority over another model. Cold subprocess startup reloads components;
native warm-service speed claims do not apply to this bridge's end-to-end latency.

[Original-script output and speed comparison](PARITY.md)
