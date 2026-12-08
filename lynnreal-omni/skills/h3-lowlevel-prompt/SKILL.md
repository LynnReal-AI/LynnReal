---
name: h3-lowlevel-prompt
description: Write LynnReal Omni prompts for denoising, deblurring, and super-resolution by combining an input-grounded visual description with the fixed training instruction.
---

# H3 low-level restoration prompts

Choose one repair task. Inspect the opening, middle, and end of the degraded input before writing. Use the source frames as the evidence for its content and motion.

## Write the observed scene

Use one or two sentences per existing shot, normally 20–45 English words per shot. Name the main subject, what visibly moves, and the camera behavior. Mention one or two edges or textures that can be located in the actual scene. Place them in the frame when that helps the model keep them attached to the correct subject. If a feature is faint or ambiguous, use the more general object, surface, or shape that is visible.

| Task | Details to describe |
| --- | --- |
| Denoise | Stable foreground texture, portions that stay smooth, and whether light or the camera changes. Visible surface texture should survive grain removal. |
| Deblur | Moving subject boundaries and nearby fixed edges. Preserve intentional streaks, depth of field, and existing motion timing. |
| Super-resolution | Small repeatable structures, contour spacing, and how those patterns move through the frame. Readable lettering can be transcribed exactly. |

Use `[Shot N]` and original timing only at actual cuts. A single continuous view needs just one shot. Keep the observed motion, composition, materials, and lighting in the same order. Omit effects, new objects, implied actions, dramatic relighting, brand guesses, and generic quality tags such as “8K masterpiece.” Put only observed scene text in the scene file.

- Denoise: A dog turns its head toward a window in a dim room. Fine whiskers remain visible against a soft, even curtain.
- Deblur: A cyclist rounds a bend as the camera pans. The wheels and rider stay in profile, with a fixed lane marking behind them.
- Super-resolution: A wide view glides along a waterfront. Small roof ridges and rows of windows repeat on the far buildings, above the dark water.

## Assemble and compare

`python model/lowlevel_prompt.py denoise --scene-file scene.txt` emits the three H3 fields. The visual field joins the observed description, fixed task instruction, and training retention sentence in that order. The sampler accepts the same scene file. Omit it to get the fixed-only prompt. Audio fields are N/A for this route.

For a quality check, run the fixed-only and described captions on identical input frames, seed, weights, and restoration settings. Compare the same timestamps and crop coordinates. Check background tone and edges as well as the detail named in the description. Prefer compact observed descriptions when they help the individual shot.
