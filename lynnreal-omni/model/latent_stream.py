"""Native AV continuation. Decode on one global VAE grid, holding back its five lookahead frames."""

from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json

import torch
from diffusers.modular_pipelines.minimax_h3.packing import build_packed_sequence
from conditioning import Reference, prepare_entry, request_references, validate_media
from continuous_pose import AlignedControl, Window
from reference import encode_video, relative_record, text_entry, write_sampling_receipt
from v2v_layout import add_pose_reference, consecutive_video_layout, prepend_video_conditions

from latent_clock import ticks, windows
import runtime


def add_sink(entry, anchor):
    # Put the immutable origin before both guide and AV. Preserve native control and AV offsets.
    g = entry["layout"]
    pos = g.position_ids.clone()
    grid = pos[g.video_indices[g.num_condition_video_rows :][: len(anchor)]].clone()
    from diffusers.modular_pipelines.minimax_h3.packing import (
        _temporal_position_grid,
        _temporal_position_span,
    )

    _, h, w = entry["latent_shape"]
    cells = (h // 2) * (w // 2)
    n, rem = divmod(len(anchor), cells)
    if rem or n != 2:
        raise ValueError("Expected two complete sink grids")
    grid[:, 0] = _temporal_position_grid(n, float(len(g.text_indices))).repeat_interleave(cells)
    span = _temporal_position_span(n)
    pos[g.video_indices, 0] += span
    pos[g.audio_indices, 0] += span
    entry["extra_clean_sink_rows"] = len(anchor) - cells
    g = prepend_video_conditions(replace(g, position_ids=pos), grid)
    old = entry["clean_condition"]
    entry.update(
        layout=consecutive_video_layout(g),
        clean_condition=anchor if old is None else torch.cat((anchor.to(device=old.device), old.float())),
    )


def sample_window(entry, model, device, section, steps, seed, tail, audio_tail, sink):
    layout = entry["layout"]
    runtime.set_padless(model, layout.token_tags)
    request = runtime.NativeRequest(entry, device, seed)
    tr = request.trajectory
    x, a = request.noise
    a = a.reshape(2, entry["num_audio"], -1)
    p = section["dit_prefix_latents"]
    h = section["audio_prefix"]
    cells = len(x) // entry["latent_shape"][0]
    count = p * cells
    video_indices = tr.indices["video_indices"]
    future = video_indices[layout.num_condition_video_rows + count :]
    if p:
        assert len(tail) == count and audio_tail.shape == a[:, :h].shape
        tr.video[: len(sink)].copy_(sink)
        x[:count].copy_(tail)
        prefix = video_indices[layout.num_condition_video_rows :][:count]
        sound_prefix = tr.indices["audio_indices"].view(2, -1)[:, :h].flatten()
        a[:, :h].copy_(audio_tail)
    _, vt, at = runtime.tdm_schedule(device, steps)
    for i, (tv, ta) in enumerate(zip(vt[:-1].tolist(), at[:-1].tolist(), strict=True)):
        kwargs = tr.forward_kwargs(tv, ta)
        if p:
            times = kwargs["timestep"][kwargs["timestep_indices"]]
            times[prefix] = 1.0
            times[video_indices[: len(sink)]] = 1.0
            times[sound_prefix] = 1.0
            kwargs["timestep"], kwargs["timestep_indices"] = torch.unique(
                times, sorted=True, return_inverse=True
            )
        vx, ax = tr.with_generated(x, a.flatten(0, 1))
        v, da = runtime.predict_curriculum(model, vx[None], ax[None], kwargs, future)
        v, da = tr.generated(v[0].float(), da[0].float())
        x[count:].add_(v[count:] * (vt[i + 1] - vt[i]))
        a[:, h:].add_(da.view_as(a)[:, h:] * (at[i + 1] - at[i]))
        runtime.emit("denoise", start=section["start"], completed_forwards=i + 1, total_forwards=steps)
    if p:
        assert torch.equal(a[:, :h], audio_tail) and torch.equal(x[:count], tail)
    if not x.isfinite().all() or not a.isfinite().all():
        raise FloatingPointError("Non-finite AV")
    return x, a


def render(decoder, video, entry, first, last):
    raw = decoder.video(video, dict(entry, prefix_output_frames=first, output_frames=last - first))
    return raw[0].permute(1, 2, 3, 0).mul(255).round().byte().cpu().contiguous()


@torch.no_grad()
def sample_latent(args, base, device, record, load_model):
    width, height = args.width or 1344, args.height or 768
    frames = args.frames
    cells = (height // 32) * (width // 32)

    if width < 32 or height < 32 or width % 32 or height % 32:
        raise ValueError("Use a canvas in multiples of 32 pixels")
    refs = request_references(args)
    sources = validate_media(args.case, refs)
    if args.case != "t2v" and [r.kind for r in refs] != ["aligned-video"]:
        raise ValueError(
            "Latent pose needs exactly one aligned video. Use --stream-mode v2v for appearance images."
        )
    sections = list(windows(frames, record["seed"], cells, bool(refs)))
    if refs:
        record.update(guide_frame_limit=frames, guide_padding=sections[-1]["stop"] - frames)
    record.update(
        sink_latents=2,
        recent_latents=2,
        appearance_reference=False,
        stream_mode="latent",
        frames=frames,
        resolution=[width, height],
        fps="24",
        with_audio=True,
        windows=sections,
        references=sources,
        history_noise=0.0,
        pose_lead_frames=0,
        shared_noise=False,
        prompt_sha256=hashlib.sha256(args.prompt_text.encode()).hexdigest(),
    )
    print(json.dumps(relative_record(record, args.output.parent), ensure_ascii=False), flush=True)
    if args.dry_run:
        return
    dest = args.output.parent
    dest.mkdir(parents=True, exist_ok=True)
    args.output.with_suffix(".prompt.txt").write_text(args.prompt_text + "\n", encoding="utf-8")
    decoder = runtime.Decoders(device, audio=True)
    patch = (1, 2, 2)
    decoder.patch_size, decoder.audio_latent_channels = patch, runtime.AUDIO_CHANNELS
    shared = {"codecs": decoder}
    rgb = torch.empty(frames, height, width, 3, dtype=torch.uint8)
    sink = tail = audio_tail = None
    sounds = []
    with torch.enable_grad():
        model = load_model().eval()
    reader = AlignedControl(refs[0].path, width, height) if refs else nullcontext()
    with reader as control, TemporaryDirectory(dir=dest) as tmp:
        for i, s in enumerate(sections):
            # Only the two most recent grids go to the DiT. Keep ten more for VAE context.
            origin = s["guide_start"]
            skip = origin - s["source_start"]
            length = s["stop"] - origin
            shape = (s["pred_latents"] + s["dit_prefix_latents"], height // 16, width // 16)
            runtime.emit("conditioning", **s)
            if control:
                drive = Path(tmp) / "guide.mp4"
                control.write(drive, Window(origin, s["stop"], 0, 0), lambda j: min(j, frames - 1))
                local = [Reference("aligned-video", drive)]
                pose, _ = prepare_entry(
                    args.case,
                    local,
                    args.prompt_text,
                    dict(record, frames=length),
                    base,
                    runtime,
                    device,
                    shared=shared,
                )
                text = pose["prompt"]
                tags = pose["layout"].token_tags[pose["layout"].text_indices]
                if "text_pipeline" in shared:
                    shared["text_pipeline"][1].to("cpu")
                    torch.cuda.empty_cache()
            elif not i:
                source, _ = text_entry(
                    dict(record, frames=120), args.prompt_text, dest / "text_cache", base, runtime, torch
                )
                text = source["prompt"]
                tags = source["layout"].token_tags[source["layout"].text_indices]
            layout = build_packed_sequence(tags, *shape, s["audio_len"], patch, ())
            entry = dict(
                layout=layout,
                prompt=text,
                clean_condition=None,
                latent_shape=shape,
                num_audio=s["audio_len"],
                output_frames=length,
                has_audio=True,
                audio_condition=None,
            )
            if control:
                entry = add_pose_reference(entry, pose)
            if skip:
                # Keep audio on the unshortened global tick grid.
                layout = entry["layout"]
                positions = layout.position_ids.clone()
                positions[layout.audio_indices, 0] -= skip * 5 / 3
                entry["layout"] = replace(layout, position_ids=positions)

            if i:
                add_sink(entry, sink)
            if entry["layout"].num_condition_video_rows != s["sink_rows"] + s["pose_rows"]:
                raise ValueError("Unexpected number of conditioning rows")
            runtime.emit("sampling", start=s["start"], total_rows=entry["layout"].sequence_length)
            recent = tail[-2 * cells :] if i else None
            x, a = sample_window(
                entry, model, device, s, record["forwards"], s["seed"], recent, audio_tail, sink
            )
            if not i:
                sink = x[: 2 * cells].clone()
            else:
                x = torch.cat((tail[: -2 * cells], x))
                entry = dict(entry, latent_shape=(s["latent_frames"], *shape[1:]))
            origin = s["source_start"]
            tail = x[-12 * cells :].clone()
            audio_tail = a[:, -65:].clone()
            sounds.append(a[:, s["audio_prefix"] :].cpu())
            first, last = s["output_from"], s["output_until"]
            # 34 frames of real decoder context, then the previous five provisional
            # frames. Release each output frame exactly once, with its true lookahead.
            rgb[first:last] = render(decoder, x, entry, first - origin, last - origin)
            runtime.emit("window_done", start=first, stop=last)
            del x, a, entry
    del model
    shared.clear()
    runtime.release_memory()
    sound = torch.cat(sounds, dim=1)
    assert sound.shape[1] == ticks(sections[-1]["stop"])
    decoded = (
        decoder.audio(
            sound.flatten(0, 1).to(device),
            dict(num_audio=sound.shape[1], audio_prefix_output_frames=0, output_frames=frames),
        )
        .cpu()
        .numpy()
    )
    assert decoded.shape == (2, frames * 32000 // 24)
    encode_video(args.output, rgb.numpy(), decoded, record)
    write_sampling_receipt(args.output, record)
