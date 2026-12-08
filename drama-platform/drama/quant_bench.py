"""Independent paired runs and reference-video comparisons."""
import argparse
import hashlib
import json
import math
import os
import re
import statistics
from array import array
from fractions import Fraction
import subprocess
from pathlib import Path

from .state import config, read, write


CALIBRATION = (
    "A ceramic teapot on a sunny kitchen table, a slow push in, steam and quiet room tone.",
    "A fox crosses fresh snow under a blue dusk sky. Fixed long shot, soft wind and footsteps.",
    "俯拍城市雨夜，一把黄色雨伞缓慢穿过斑马线，镜头跟随行人，背景有细碎的雨声。",
    "A wooden toy train takes a gentle curve. Camera pans smoothly, with mechanical clicks and silence after it stops.",
)
EXTRA = (
    "A red paper boat rocks in a rain puddle with warm window reflections, steady close-up, gentle drops.",
    "A cyclist rounds a corner in a misty forest. Slow side tracking, with tire noise and distant birds.",
)


VIDEO_SIGNATURE = ("width", "height", "nb_frames", "avg_frame_rate")


def media_timing(probe, video):
    command = [probe, "-v", "error", "-show_entries",
               "stream=index,codec_type,time_base,start_pts,width,height,nb_frames,avg_frame_rate:"
               "packet=stream_index,pts,duration",
               "-of", "json", str(video)]
    metadata = json.loads(subprocess.check_output(command, timeout=90))
    streams = {kind: next(stream for stream in metadata["streams"] if stream["codec_type"] == kind)
               for kind in ("video", "audio")}
    clocks = {stream["index"]: Fraction(stream["time_base"]) for stream in streams.values()}
    packets = {index: [] for index in clocks}
    times_complete = dict.fromkeys(clocks, True)
    for packet in metadata["packets"]:
        index = packet["stream_index"]
        if index in clocks:
            if "pts" in packet and "duration" in packet:
                base = clocks[index]
                packets[index].append((packet["pts"] * base, packet["duration"] * base))
            else:
                times_complete[index] = False
    timing = {}
    for kind, stream in streams.items():
        index = stream["index"]
        start = stream.get("start_pts")
        timing[kind] = {
            "start": start * clocks[index] if start is not None else None,
            "packets": sorted(packets[index]) if times_complete[index] and packets[index] else None,
        }
    return tuple(streams["video"].get(name) for name in VIDEO_SIGNATURE), timing


def timing_metrics(reference, candidate):
    result = {}
    for kind in ("video", "audio"):
        a, b = reference[kind], candidate[kind]
        first, second = a["packets"], b["packets"]
        exact = None
        if first is not None and second is not None and a["start"] is not None and b["start"] is not None:
            exact = a == b
        result[f"{kind}_timestamps_exact"] = exact
        if first is not None and second is not None and len(first) == len(second):
            delta = max(abs(left[0] - right[0]) for left, right in zip(first, second, strict=True))
            result[f"{kind}_max_timestamp_delta_ms"] = float(delta * 1000)
    starts = tuple(timing[kind]["start"] for timing in (reference, candidate) for kind in ("video", "audio"))
    if all(start is not None for start in starts):
        ref_video, ref_audio, out_video, out_audio = starts
        result["av_start_offset_delta_ms"] = float(((out_audio - out_video) - (ref_audio - ref_video)) * 1000)
    return result


def waveform_metrics(reference, candidate):
    count = len(reference)
    dot = math.fsum(a * b for a, b in zip(reference, candidate, strict=True))
    ref_energy = math.fsum(x * x for x in reference)
    out_energy = math.fsum(x * x for x in candidate)
    rms = math.sqrt(max(0., ref_energy + out_energy - 2 * dot) / count)
    # Fixed 20 ms windows in the original time coordinate, with no lag search.
    window = 2 * 640
    envelopes = [
        [math.sqrt(math.fsum(x*x for x in values[start:start+window]) / window)
         for start in range(0, count-window+1, window)]
        for values in (reference, candidate)
    ]
    means = [statistics.fmean(values) if values else 0. for values in envelopes]
    centered = [[x - mean for x in values] for values, mean in zip(envelopes, means, strict=True)]
    envelope_norm = math.sqrt(math.fsum(x*x for x in centered[0]) *
                              math.fsum(x*x for x in centered[1]))
    envelope_dot = math.fsum(a*b for a, b in zip(*centered, strict=True))
    return dict(audio_samples_per_channel=count//2, audio_rmse=rms,
                audio_relative_rmse=rms / max(math.sqrt(ref_energy/count), 1e-8),
                audio_waveform_correlation=dot / math.sqrt(ref_energy*out_energy) if ref_energy*out_energy else None,
                audio_envelope_correlation=envelope_dot / envelope_norm if envelope_norm else None)


def compare(media, anchor, video):
    ref_signature, ref_timing = media_timing(media["ffprobe"], anchor)
    out_signature, out_timing = media_timing(media["ffprobe"], video)
    if ref_signature != out_signature:
        raise ValueError("Decoded comparison requires matching video geometry, frame count and clock")
    result = timing_metrics(ref_timing, out_timing)
    for metric, expression in (("psnr", r"average:([^ ]+)"), ("ssim", r"All:([^ ]+)")):
        operation = f"[0:v]setpts=PTS-STARTPTS[a];[1:v]setpts=PTS-STARTPTS[b];[a][b]{metric}"
        log = subprocess.run([media["ffmpeg"], "-nostdin", "-hide_banner", "-i", str(anchor),
                              "-i", str(video), "-lavfi", operation, "-an", "-f", "null", "-"],
                             capture_output=True, text=True, check=True, timeout=240).stderr
        candidates = re.findall(expression, log)
        if not candidates:
            raise ValueError(f"FFmpeg did not report {metric}")
        value = float(candidates[-1])
        result[metric] = value if math.isfinite(value) else "inf"
    def audio(source):
        output = subprocess.check_output(
            [media["ffmpeg"], "-nostdin", "-v", "error", "-i", str(source), "-map", "0:a:0",
             "-ac", "2", "-ar", "32000", "-f", "f32le", "pipe:1"], timeout=90,
        )
        return array("f", output)

    a, b = audio(anchor), audio(video)
    if len(a) == len(b) and len(a):
        result["audio_pcm_exact"] = a.tobytes() == b.tobytes()
        result.update(waveform_metrics(a, b))
    else:
        result.update(audio_reference_samples=len(a)//2, audio_candidate_samples=len(b)//2)
    return result


def run_case(config_path, settings, work, profile, *, prompt=None, fixture=None, calibration=None):
    work.mkdir(exist_ok=True, parents=True)
    request = dict(mode="t2v", height=540, seconds=4, seed=42, prompt=prompt or "", references=[])
    manifest = dict(profile=profile, fixture=fixture, calibration=(
        hashlib.sha256(calibration.read_bytes()).hexdigest() if calibration else None
    ))
    identity = work / "input.json"
    if (work / "metrics.json").is_file():
        if (read(identity) != request or read(work / "profile.json") != profile
                or (work / "manifest.json").exists() and read(work / "manifest.json") != manifest):
            raise ValueError("Existing benchmark run differs from requested inputs")
        return True
    write(identity, request)
    write(work / "profile.json", profile)
    write(work / "manifest.json", manifest)
    video = settings["video"]
    args = [video["python"], "-u", "-m", "drama.video_worker", "--config", str(config_path),
            str(work / "input.json"), "--profile", str(work / "profile.json")]
    if fixture:
        args.extend(("--fixture", fixture))
    if calibration:
        args.extend(("--calibration", str(calibration)))
    env = dict(os.environ, **video.get("env", {}))
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1",
               TOKENIZERS_PARALLELISM="false", CUDA_MODULE_LOADING="LAZY",
               PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True", OMP_NUM_THREADS="4")
    try:
        with (work / "worker.log").open("ab") as log:
            subprocess.run(args, env=env, check=True, stdout=log, stderr=log, timeout=5400)
        (work / "failure.json").unlink(missing_ok=True)
        return True
    except (subprocess.SubprocessError, OSError) as exc:
        write(work / "failure.json", {"error": type(exc).__name__,
                                     "status": getattr(exc, "returncode", None)})
        print(f"{work.parent.name}/{work.name}: {type(exc).__name__}", flush=True)
        return False


def calibration(config_path, settings, root, encoder):
    output = root / f"{encoder}-output-affine.pt"
    if output.is_file():
        return output
    pairs = []
    for index, prompt in enumerate(CALIBRATION):
        case = root / f"calibration-{index}"
        a, b = case / "bf16", case / encoder
        if not run_case(config_path, settings, a, {"embeddings_only": True}, prompt=prompt):
            return None
        if not run_case(config_path, settings, b, {"encoder": encoder, "embeddings_only": True}, prompt=prompt):
            return None
        pairs.extend((a / "embeddings.pt", b / "embeddings.pt"))
    result = subprocess.run([settings["video"]["python"], "-m", "drama.quant_fit", encoder, str(output),
                             *(str(path) for path in pairs)], check=True, capture_output=True, text=True)
    print(result.stdout, flush=True)
    return output


def run_matrix(config_path, settings, root, family, slot, fixture_override=None, profile_override=None):
    # The held-out fixtures never enter calibration.
    fixtures = [{"t2v": ["bf16", "fp8", "int8"], "extra-0": ["bf16", "fp8", "int8"]},
                {"white-with-image": ["bf16", "fp8", "int8"], "mixed": ["bf16", "fp8", "int8"]}]
    if family == "rtx4090":
        profiles = ["bf16", "int8", "fp8", "fp8-ff"]
        fixtures = [{"extra-0": profiles}, {"extra-1": profiles}]
    if family == "blackwell":
        fixtures[0]["t2v"] += ["nvfp4", "nvfp4-aligned"]
        fixtures[1]["mixed"] += ["nvfp4", "nvfp4-aligned"]
        fixtures[1]["white-with-image"] += ["nvfp4", "nvfp4-aligned"]
    if fixture_override:
        cases = {fixture_override: profile_override or ["bf16"]}
    else:
        cases = fixtures[slot]
    settings_ref = settings.get("references", {})
    for case, variants in cases.items():
        prompt = EXTRA[int(case[-1])] if case.startswith("extra-") else None
        fixture = None if prompt else case
        result = {}
        directory = root / case
        for variant in variants:
            profile = {"save_embeddings": True}
            correction = None
            if variant in {"fp8", "int8", "fp8-ff"}:
                profile["dit"] = variant.removesuffix("-ff")
                if variant == "fp8-ff":
                    profile["preserve_attention"] = True
            elif variant != "bf16":
                profile["encoder"] = variant.removesuffix("-aligned")
                if variant.endswith("-aligned"):
                    correction = calibration(config_path, settings, root, profile["encoder"])
                    if correction is None:
                        result[variant] = {"failed": "calibration"}
                        continue
            work = directory / variant
            if not run_case(config_path, settings, work, profile, prompt=prompt, fixture=fixture,
                            calibration=correction):
                result[variant] = {"failed": "sampling"}
                continue
            result[variant] = read(work / "metrics.json")
            pairs = {"bf16": directory / "bf16" / "video.mp4"}
            if case in settings_ref:
                pairs["archived"] = Path(settings_ref[case])
            for label, anchor in pairs.items():
                if anchor.is_file() and anchor != work / "video.mp4":
                    try:
                        pair = compare(settings["media"], anchor, work / "video.mp4")
                        pair["reference_sha256"] = hashlib.sha256(anchor.read_bytes()).hexdigest()
                        result[variant][label] = pair
                    except (ValueError, OSError, subprocess.SubprocessError) as exc:
                        result[variant][label] = {"error": type(exc).__name__}
            if variant.endswith("-aligned"):
                plain = result.get(variant.removesuffix("-aligned"), {}).get("bf16", {})
                corrected = result[variant].get("bf16", {})
                if all(isinstance(row.get(metric), (float, int))
                       for row in (plain, corrected) for metric in ("psnr", "ssim")):
                    result[variant]["video_alignment_improved"] = (
                        corrected["psnr"] > plain["psnr"] and corrected["ssim"] > plain["ssim"]
                    )
            write(directory / "results.json", result)
        if result:
            write(directory / "results.json", result)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--family", choices=("h200", "rtx4090", "blackwell"), required=True)
    parser.add_argument("--slot", type=int, choices=(0, 1), default=0)
    parser.add_argument("--case", choices=("t2v", "mixed", "white-with-image", "extra-0", "extra-1"))
    parser.add_argument("--profile", nargs="+", choices=("bf16", "fp8", "fp8-ff", "int8", "nvfp4", "nvfp4-aligned",
                                                        "nvfp4-emulated", "nvfp4-emulated-aligned"))
    args = parser.parse_args()
    settings = config(args.config)
    root = Path(settings["state"]) / "quantization" / f"{args.family}-{args.slot}"
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    run_matrix(args.config, settings, root, args.family, args.slot, args.case, args.profile)


if __name__ == "__main__":
    main()
