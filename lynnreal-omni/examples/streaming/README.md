# Streaming with Base and the eight-step adapter

## One minute of T2V or aligned pose

Run from `lynnreal-omni` after [model setup](../../README.md). Supply your own
60-second hand pose guide for the second command. The example prompt describes
red yarn on a matte yellow tabletop. Edit it to match your scene. The camera
and lighting instructions live in the prompt files.

```bash
bash script/sample/stream.sh --stream-mode latent --task t2v \
  --prompt-file examples/streaming/latent_t2v.txt --no-prompt-rewrite \
  --width 1344 --height 768 --frames 1440 --seed 7300 --output output/cat.mp4

bash script/sample/stream.sh --stream-mode latent --task hand-pose \
  --ref aligned-video:pose.mp4 --prompt-file examples/streaming/latent_pose.txt \
  --no-prompt-rewrite --width 1344 --height 768 --frames 1440 --seed 7300 \
  --output output/hands.mp4
```

Use `--task body-pose` with a matching prompt and body guide. The latent mode
takes one prompt and a positive multiple of 120 frames at 24 fps. Add
`--dry-run` to check the inputs, seeds and window boundaries.

Each of the 13 windows in these examples uses eight forwards with seed
`7300 + window_index`. The DiT keeps two clean latents from the beginning
and two from the preceding window at full spatial resolution. The VAE decoder
retains twelve latents, including those two recent ones, and defers five RGB
frames for context. The pose guide follows the output clock without an offset.
The final window pads the guide with its last frame and crops the decoded
output to length. Each channel reuses 65 audio latents. Stereo audio is decoded
once at the end. No separate still image is used.

## Five-second V2V continuation

This example uses LynnReal-Omni 2 Base and its eight-step adapter to generate
10 seconds of hand motion at 1344 × 768 and 24 fps. The
[appearance image](../../../lynnreal-hand/examples/06/image.png) and
[aligned hand guide](../../../lynnreal-hand/examples/06/hand.mp4) come from the
LynnReal Hand examples. See the [model setup](../../README.md) for dependencies
and weights.

[Watch the generated 10-second sample](hand_pose.mp4).

From the `lynnreal-omni` directory, run

```bash
bash examples/streaming/hand_pose.sh
```

The script uses seed 7300 and the [saved prompt](hand_pose.txt). It saves
`output/stream_hand_pose.mp4` and a sampling receipt next to the video. Add
`--dry-run` to inspect the plan. On an H200 the sampler defaults to the tested
setting of 34 GPU-resident blocks for pose.

Both five-second chunks run the eight-step schedule once. The second uses
1,992 compressed history tokens at this resolution, plus a separately encoded
final frame from the first chunk. The example uses a history noise fraction of
0.10 and a 20-latent (0.5-second) overlap per audio channel. Only the new frames
and new audio latents are added to the output timeline.

For T2V, use the same mode with a single text prompt.

```bash
bash script/sample/stream.sh --stream-mode v2v --task t2v \
  --prompt-file examples/quickstart/prompt.txt --frames 240 --seed 7300 \
  --output output/stream_v2v_10s.mp4
```

The default history noise fraction is zero, which keeps the history fixed.
Set `--stream-audio-overlap 0` to disable audio overlap. Use `--stream-mode overlap` for a 136-frame window with 34 shared frames.
