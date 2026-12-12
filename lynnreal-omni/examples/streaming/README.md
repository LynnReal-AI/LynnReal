# Five-second V2V continuation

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
Set `--stream-audio-overlap 0` to disable audio overlap. The default streaming
mode still uses the 136-frame window with a 34-frame overlap.
