"""Keep the 24 fps video and stereo 40 Hz audio on one codec timeline."""


def ticks(frames):
    return (5 * frames + 1) // 3


def windows(frames, seed, cells, pose):
    """Each 17 RGB frames advance five latent grids after the initial five frames."""
    if frames < 120 or frames % 120:
        raise ValueError("Expected a positive multiple of 120 frames")
    start = index = 0
    while start < frames:
        # First window uses 2 + 35 grids. Limit the last one to complete codec blocks.
        head = start if index else 5
        blocks = min(7, (frames - head + 16) // 17)
        stop = head + blocks * 17
        source = start - 39 if index else 0
        guide = start - 5 if index else 0
        pred = 5 * blocks if index else 37
        section = dict(
            start=start, stop=stop, source_start=source, guide_start=guide,
            pred_latents=pred, latent_frames=pred + (12 if index else 0),
            prefix_frames=start - source, prefix_latents=12 if index else 0,
            dit_prefix_frames=start - guide, dit_prefix_latents=2 if index else 0,
            audio_prefix=ticks(start) - ticks(source), audio_len=ticks(stop) - ticks(source),
            output_from=guide, output_until=stop - 5 if stop < frames else frames,
            seed=(seed + index) % (2**63), sampling_passes=1,
            sink_rows=2 * cells if index else 0, image_rows=0, initial_reference_rows=0,
            pose_rows=(5 * blocks + 2) * cells if pose else 0,
        )
        if pose:
            section.update(guide_frames=stop - guide, target_offset=0)
        yield section
        start = stop
        index += 1
