"""Sample overlapping windows once on one latent timeline."""

from contextlib import nullcontext
from dataclasses import dataclass
import gc
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
import torch
import torch.nn.functional as F

from conditioning import ALIGNED, Reference, prepare_entry, request_references, validate_media
from prompt_rewrite import rewrite
from reference import relative_record, run_euler, text_entry


POSE_TASKS = ("body-pose", "hand-pose", "white-with-image", "white-without-image")
STREAM_TASKS = (*POSE_TASKS, "t2v", "ti2v", "mixed")
FRAME_BLOCK = 17
LATENT_BLOCK = 5


@dataclass(frozen=True)
class Window:
    start: int
    stop: int
    latent_start: int
    latent_stop: int


def latent_count(frames):
    if frames < 1:
        raise ValueError("A pose window requires a positive frame count")
    blocks = (frames - 5 + FRAME_BLOCK - 1) // FRAME_BLOCK
    return blocks * LATENT_BLOCK + 2


def window_plan(frames, window, overlap):
    if any(value % FRAME_BLOCK for value in (window, overlap)) or not FRAME_BLOCK <= overlap <= window - 2 * FRAME_BLOCK:
        raise ValueError("Use codec-aligned window and overlap lengths with room for two new blocks")
    if window + overlap > 357:
        raise ValueError("The final pose window must fit the model's maximum frame count")
    windows = []
    start = 0
    while True:
        end = min(frames, start + window)
        if frames - end < FRAME_BLOCK:
            end = frames
        windows.append(Window(start, end, start // FRAME_BLOCK * LATENT_BLOCK, latent_count(end)))
        if end == frames:
            return windows
        start = end - overlap


def committed_stop(job, final):
    # Codec lookahead at a local endpoint includes repeated control frames.
    # Let the next window generate that lookahead from its real reference frames.
    return job.latent_stop if final else job.stop // FRAME_BLOCK * LATENT_BLOCK


class AlignedControl:
    """Decode the reference once and retain only the frames needed by the next window."""

    def __init__(self, path, width, height):
        self.width, self.height = width, height
        self.frame_bytes = width*height*3//2
        self.size = f"{width}x{height}"
        self.source = subprocess.Popen([
            "ffmpeg","-nostdin","-v","error","-threads","2","-i",str(path),"-map","0:v:0",
            "-vf",f"fps=24:start_time=0,scale={width}:{height}:flags=bilinear",
            "-an","-pix_fmt","yuv420p","-fps_mode","passthrough","-threads","1","-f","rawvideo","pipe:1",
        ],stdout=subprocess.PIPE)
        self.frames = []
        self.buffer_start = 0
        self.index = 0
        self.finished = False
        self.last = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        if self.source.poll() is None:
            self.source.kill()
        self.source.wait()
        self.source.stdout.close()

    def frame(self, index):
        while not self.finished and self.index <= index:
            pixels = self.source.stdout.read(self.frame_bytes)
            if not pixels:
                if self.source.wait() or self.last is None:
                    raise ValueError("Failed to decode the aligned pose reference")
                self.finished = True
                break
            if len(pixels) != self.frame_bytes:
                raise ValueError("The aligned pose reference contains a truncated frame")
            self.frames.append(pixels)
            self.last = pixels
            self.index += 1
        return self.last if index>=self.index else self.frames[index-self.buffer_start]

    def write(self, target, job, source_frame, *, track_geometry=False):
        first = source_frame(job.start)
        if self.frames:
            i=min(len(self.frames),first-self.buffer_start)
            del self.frames[:i]
            self.buffer_start+=i
        command=[
            "ffmpeg","-nostdin","-v","error","-y","-f","rawvideo","-pix_fmt","yuv420p",
            "-s",self.size,"-framerate","24","-i","pipe:0","-an","-c:v","libx264",
            "-crf","0","-threads","2","-pix_fmt","yuv420p",str(target),
        ]
        occupied = []
        with subprocess.Popen(command,stdin=subprocess.PIPE) as encoder:
            with encoder.stdin as stream:
                for i in range(job.start,job.stop):
                    pixels = self.frame(source_frame(i))
                    stream.write(pixels)
                    if track_geometry:
                        occupied.append(self.occupied_cells(pixels))
            if encoder.wait():
                raise RuntimeError("Failed to prepare the continuous control window")
        return occupied

    def occupied_cells(self, pixels):
        data = np.frombuffer(pixels,np.uint8)
        area = self.width*self.height
        luma = data[:area].reshape(self.height,self.width)
        chroma = data[area:].reshape(2,self.height//2,self.width//2)

        def differs(plane, block, tolerance):
            corners = (plane[0,0],plane[0,-1],plane[-1,0],plane[-1,-1])
            neutral = float(np.median(corners))
            cells = plane.reshape(self.height//32,block,self.width//32,block)
            return ((cells.max(axis=(1,3))>neutral+tolerance)
                    | (cells.min(axis=(1,3))<neutral-tolerance))

        return differs(luma,32,18) | differs(chroma[0],16,11) | differs(chroma[1],16,11)

def latent_background(occupied, count, *, hands=False, tabletop_center=False):
    cells = np.stack(occupied)
    covered = []
    for index in range(count):
        block, phase = divmod(index,LATENT_BLOCK)
        frame = min(len(cells)-1,block*FRAME_BLOCK+phase*4)
        covered.append(cells[max(0,frame-3):frame+7].any(axis=0))
    mask = torch.from_numpy(np.stack(covered)).float()[:,None]
    expanded = F.max_pool2d(mask,5,stride=1,padding=2)
    if hands:
        # Sleeves in a table shot can extend past the hand-only reference.
        height, width = expanded.shape[-2:]
        bottom = round(height*.70)
        if tabletop_center:
            # An overhead shot can leave the space between the entering
            # sleeves visible. Keep that strip anchored unless the guide
            # shows a hand or prop occupying it.
            left, right = round(width*.38), round(width*.62)
            expanded[:,:,bottom:,:left] = 1
            expanded[:,:,bottom:,right:] = 1
        else:
            expanded[:,:,bottom:] = 1
    return 1 - F.avg_pool2d(expanded,3,stride=1,padding=1,count_include_pad=False).permute(0,2,3,1)


def local_entry(args, context, reader, source_frame, prompt, record, job, folder, index, base, runtime, device, shared):
    refs = context
    occupied = []
    if reader is not None:
        drive = folder / f"control_{index:03d}.mp4"
        occupied = reader.write(drive, job, source_frame, track_geometry=args.pose_background_lock)
        refs = [Reference(ref.kind, drive) if ref.kind in ALIGNED else ref for ref in context]
    local = dict(record,frames=job.stop-job.start)
    if args.case == "t2v":
        entry, _ = text_entry(local, prompt, args.output.parent / "text_cache", base, runtime, torch)
    else:
        task = "ref-image" if args.case == "ti2v" and index else args.case
        entry, _ = prepare_entry(task, refs, prompt, local, base, runtime, device, shared=shared)
    if entry["latent_shape"][0] != job.latent_stop-job.latent_start:
        raise ValueError("The pose encoder and continuous codec clocks differ")
    if occupied:
        entry["pose_background_mask"] = latent_background(
            occupied,entry["latent_shape"][0],hands=args.case=="hand-pose",
            tabletop_center=args.pose_tabletop_center)
    for name in ("prompt", "clean_condition", "audio_condition"):
        if entry[name] is not None:
            entry[name] = entry[name].cpu()
    return entry


def timeline_noise(seed, rows, dimension, first_entry, audio_count, audio_channels, spatial):
    rng = torch.Generator(device="cpu").manual_seed(seed)
    # NativeTrajectory consumes reference noise before drawing target noise.
    first_condition = first_entry["clean_condition"]
    if first_condition is not None:
        torch.randn(first_condition.shape, generator=rng, device="cpu", dtype=torch.float32)
    first_rows = first_entry["latent_shape"][0] * spatial
    start = torch.randn((first_rows, dimension), generator=rng, dtype=torch.float32)
    if not audio_count:
        rest = torch.randn((rows - first_rows, dimension), generator=rng, dtype=torch.float32)
        return torch.cat((start, rest)), None
    first_audio = first_entry["num_audio"]
    audio = torch.randn((2, first_audio, audio_channels), generator=rng, dtype=torch.float32)
    rest = torch.randn((rows - first_rows, dimension), generator=rng, dtype=torch.float32)
    audio_rest = torch.randn((2, audio_count - first_audio, audio_channels), generator=rng, dtype=torch.float32)
    return torch.cat((start, rest)), torch.cat((audio, audio_rest), dim=1)


def sample_continuous(args, base, runtime, device, record, load_model, decode):
    from diffusers.modular_pipelines.minimax_h3.packing import align_num_frames, audio_latent_num_frames

    refs = request_references(args)
    sources = validate_media(args.case, refs)
    controls = [ref for ref in refs if ref.kind in ALIGNED]
    with_audio = args.case not in POSE_TASKS
    if args.case in POSE_TASKS and (len(controls) != 1 or any(ref.kind in {"video", "audio"} for ref in refs)):
        raise ValueError("Continuous pose needs one aligned drive and optional appearance images")
    if len(controls) > 1 or (args.pose_background_anchor and not controls):
        raise ValueError("Use one aligned control for continuous background guidance")
    if args.case == "ti2v" and len(refs) != 1:
        raise ValueError("Streaming TI2V requires one opening image")
    frames = args.frames if args.frames is not None else 120
    width = args.width if args.width is not None else 1344
    height = args.height if args.height is not None else 768
    if frames < 2 or min(width, height) < 32 or width % 32 or height % 32:
        raise ValueError("Use at least two frames and a canvas which is a multiple of 32")
    prompt = args.prompt_text
    windows = window_plan(frames, args.pose_window_frames, args.pose_overlap_frames)
    if with_audio and any(job.start % 3 for job in windows):
        raise ValueError("Audio streaming needs the window stride to be divisible by 3 video frames")
    captions = [prompt] * len(windows)
    if args.stream_prompts:
        raw = json.loads(args.stream_prompts.read_text())
        if not isinstance(raw, list) or len(raw) != len(windows) or not all(
            isinstance(value, str) and value.strip() for value in raw
        ):
            raise ValueError("--stream-prompts needs one nonempty string per window")
        captions = [
            rewrite(value.strip(), "ref-image" if args.case == "ti2v" and i else args.case,
                    refs, windows[i].stop - windows[i].start) if args.prompt_rewrite else value.strip()
            for i, value in enumerate(raw)
        ]
    start_delay = args.pose_start_delay_frames
    handoff = windows[1].start if len(windows) > 1 else max(0, frames - args.pose_overlap_frames)
    first_stop = windows[0].stop

    def source_frame(index):
        remaining = min(1.0, max(0.0, (first_stop - index) / (first_stop - handoff)))
        return max(0, index + args.pose_lead_frames - round(start_delay * remaining))

    background_policy = None
    preserve_detail = args.case != "hand-pose" or args.pose_background_detail or args.pose_background_lock
    if args.pose_background_anchor:
        background_policy = ("spatial_denoise_reference" if args.pose_background_per_phase
                             else "shared_exposure_residual")
        if preserve_detail:
            background_policy = "static_scene_denoise_reference"
        if args.pose_background_lock:
            background_policy = "static_scene_state_anchor"
    record.update(
        frames=frames, resolution=[width, height], fps="24", references=sources, with_audio=with_audio,
        output_method="continuous_latent_decode", pose_reference_lead_frames=args.pose_lead_frames,
        pose_reference_start_delay_frames=start_delay, pose_background_anchor=args.pose_background_anchor,
        pose_background_policy=background_policy, pose_background_detail=bool(
            args.pose_background_anchor and preserve_detail),
        control_clock="frame_indexed_yuv420" if controls else None, noise_policy="native_initial_seed",
        pose_seam_retries=0, sampling_passes_per_chunk=1,
        pose_prefix_policy="replayed_denoise_states", pose_tail_policy="next_window_lookahead",
        prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
        pose_windows=[
            dict(start=job.start, stop=job.stop, latent_start=job.latent_start, latent_stop=job.latent_stop,
                 committed_latent_stop=committed_stop(job, i == len(windows) - 1))
            for i, job in enumerate(windows)
        ],
    )
    if args.stream_prompts:
        record["stream_prompt_sha256"] = [hashlib.sha256(value.encode()).hexdigest() for value in captions]
    if args.pose_background_lock:
        record["pose_background_plate"] = ("sleeve_safe_table" if args.case=="hand-pose"
                                           else "visible_scene_observations")
        if args.pose_tabletop_center:
            record["pose_tabletop_center"] = True
        record["pose_background_start"] = "first_step" if args.pose_background_early else "late_steps"
    print(json.dumps(relative_record(record, args.output.parent), ensure_ascii=False), flush=True)
    if args.dry_run:
        return
    args.output.parent.mkdir(parents=True,exist_ok=True)
    shared = {} if len(windows) > 2 else None
    reader_context = AlignedControl(controls[0].path, width, height) if controls else nullcontext()
    with (TemporaryDirectory(dir=args.output.parent,prefix=".pose-control-") as name,
          reader_context as reader):
        folder = Path(name)
        entries = []
        for i, job in enumerate(windows):
            entries.append(local_entry(
                args, refs, reader, source_frame, captions[i], record, job, folder, i, base, runtime, device, shared
            ))
            runtime.emit("pose_conditioning", case=args.case, completed=i+1, total=len(windows))
    if shared is not None:
        shared.clear()
        runtime.release_memory()
    if args.prepare_only:
        print(json.dumps(dict(packed_tokens=[sample["sequence_length"] for sample in entries])),flush=True)
        return
    # Preserve the first native trajectory and reuse its noise clock across windows.
    spatial = (height//32)*(width//32)
    rows = latent_count(frames)*spatial
    audio_count = audio_latent_num_frames(align_num_frames(frames)) if with_audio else 0
    noise, audio_noise = timeline_noise(record["seed"], rows, runtime.VIDEO_PATCH_DIM, entries[0],
                                        audio_count, runtime.AUDIO_CHANNELS, spatial)
    result = torch.empty_like(noise)
    audio_result = torch.empty_like(audio_noise) if with_audio else None
    audio_covered = 0
    previous_audio_states = None
    covered = 0
    previous_states = None
    background = None
    model = load_model()
    for i,(job,entry) in enumerate(zip(windows,entries,strict=True)):
        begin,end = job.latent_start*spatial,job.latent_stop*spatial
        committed = record["pose_windows"][i]["committed_latent_stop"]*spatial
        if not begin <= covered < committed <= end:
            raise ValueError("Continuous pose windows need a valid, previously sampled overlap")
        entry["pose_noise"] = noise[begin:end]
        if covered > begin:
            entry["pose_prefix"] = result[begin:covered]
            entry["pose_prefix_states"] = previous_states
            entry["pose_background_anchor"] = background
            entry["pose_background_strength"] = args.pose_background_anchor
            entry["pose_background_early"] = args.pose_background_early
        if i+1 < len(windows):
            overlap_start = windows[i+1].latent_start*spatial-begin
            entry["pose_history_slice"] = slice(overlap_start,committed-begin)
            entry["pose_history"] = []
        if with_audio:
            audio_begin = audio_latent_num_frames(job.start)
            audio_end = audio_begin + entry["num_audio"]
            audio_commit = (audio_count if i+1 == len(windows) else audio_latent_num_frames(job.stop))
            if not audio_begin <= audio_covered < audio_commit <= audio_end <= audio_count:
                raise ValueError("Audio windows do not match the video clock")
            entry["stream_audio_noise"] = audio_noise[:, audio_begin:audio_end]
            if audio_covered > audio_begin:
                entry["stream_audio_prefix"] = audio_result[:, audio_begin:audio_covered]
                entry["stream_audio_states"] = previous_audio_states
            if i+1 < len(windows):
                next_begin = audio_latent_num_frames(windows[i+1].start)
                entry["stream_audio_slice"] = slice(next_begin-audio_begin, audio_commit-audio_begin)
                entry["stream_audio_history"] = []
        video, audio = run_euler(args.case,model,entry,record,device,runtime,torch)
        produced = video.detach().cpu()
        previous_states = entry.pop("pose_history",None)
        record["pose_windows"][i]["sampling_passes"] = 1
        if with_audio:
            sound = audio.detach().cpu().reshape(2, entry["num_audio"], runtime.AUDIO_CHANNELS)
            if not torch.equal(sound[:, :audio_covered-audio_begin], audio_result[:, audio_begin:audio_covered]):
                raise RuntimeError("Denoising modified a previously sampled audio overlap")
            audio_result[:, audio_covered:audio_commit].copy_(
                sound[:, audio_covered-audio_begin:audio_commit-audio_begin])
            record["pose_windows"][i]["conditioned_prefix_audio_latents"] = audio_covered-audio_begin
            audio_covered = audio_commit
            previous_audio_states = entry.pop("stream_audio_history",None)
            entry.pop("stream_audio_states",None)
            entry.pop("stream_audio_noise")
        entry.pop("pose_prefix_states",None)
        if covered>begin and not torch.equal(produced[:covered-begin],result[begin:covered]):
            raise RuntimeError("Denoising modified a previously sampled overlap")
        record["pose_windows"][i]["conditioned_prefix_latents"] = (covered-begin)//spatial
        result[covered:committed].copy_(produced[covered-begin:committed-begin])
        covered = committed
        if i==0 and len(windows)>1 and args.pose_background_anchor:
            from pose_background import BackgroundAnchor

            control_rows = entry["clean_condition"][-len(produced):][:covered]
            background = BackgroundAnchor(result[:covered], control_rows, height//32, width//32, LATENT_BLOCK,
                                          per_phase=args.pose_background_per_phase,
                                          preserve_detail=preserve_detail,
                                          protect_moving_features=args.case == "hand-pose",
                                          mask=(entry["pose_background_mask"][:covered//spatial]
                                                if args.pose_background_lock else None))
        runtime.emit("pose_window",case=args.case,completed=i+1,total=len(windows))
    del model,noise,entries,video,produced,entry
    gc.collect()
    torch.cuda.empty_cache()
    state = dict(latent_shape=(latent_count(frames),height//16,width//16),prefix_output_frames=0,
                 output_frames=frames,num_audio=audio_count,audio_prefix_output_frames=0)
    audio_rows = audio_result.flatten(0, 1).to(device) if with_audio else torch.empty(0)
    decode(result.to(device),audio_rows,state,(0,0,height,width),record)
