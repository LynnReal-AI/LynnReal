"""Serve the release sampler from the existing video job queue."""

import argparse
import os
from pathlib import Path
import subprocess
import sys

from .models import discover
from .state import MODEL, config, read, write
from .video_worker import frame_sizes


def arguments(path, request, package, output):
    width, height = frame_sizes(request["height"], request.get("aspect_ratio", "16:9"))[1]
    refs = [(row["kind"], path.parent / row["name"]) for row in request["references"]]
    mode = request["mode"]
    task = {"i2v": "ti2v", "fl2v": "ti2v", "edit": "video-edit"}.get(mode, mode)
    if mode == "white":
        refs = sorted((("structure" if kind == "video" else kind, file) for kind, file in refs),
                      key=lambda ref: ref[0] != "image")
        task = "white-with-image" if len(refs) == 2 else "white-without-image"
    elif mode == "edit":
        refs = [("aligned-video" if kind == "video" else kind, file) for kind, file in refs]
    flags = ["--task", task, "--weights", package["path"], "--output", str(output),
             "--prompt-file", str(path.with_name("prompt.txt")), "--frames", str(round(request["seconds"] * 24)),
             "--width", str(width), "--height", str(height), "--seed", str(request["seed"])]
    if task == "ti2v":
        for key, (_, file) in zip(("--first-image", "--last-image"), refs, strict=False):
            flags.extend((key, str(file)))
    else:
        for kind, file in refs:
            flags.extend(("--ref", f"{kind}:{file}"))
    return flags


def run(settings, path, *, dry_run=False):
    request = read(path)
    video = settings["video"]
    packages = video["packages"]
    if not packages:
        raise ValueError("No complete Omni 2 model is installed")
    profile = request.get("_precision_profile", {})
    model = profile.get("model", MODEL)
    if model == MODEL and model not in packages:
        model = next(iter(packages))
    package = packages[model]
    code = Path(video["runtime_code"])
    sys.path.insert(0, str(code))
    import pipeline

    if package.get("base"):
        pipeline.RELEASE = Path(package["base"]).parent
    output = path.with_name("native.mp4")
    path.with_name("prompt.txt").write_text(request["prompt"], encoding="utf-8")
    flags = arguments(path, request, package, output)
    if dry_run:
        flags.append("--dry-run")
    else:
        import torch

        free, _ = torch.cuda.mem_get_info(0)
        default = int(max(0, (free / 2**30 - 16) * 0.65))
        flags.extend(("--resident-blocks", str(min(50, max(0, int(video.get("resident_blocks", default)))))))
    sys.argv[1:] = flags
    pipeline.main()
    if dry_run:
        return
    (width, height), (native_width, native_height) = frame_sizes(request["height"], request.get("aspect_ratio", "16:9"))
    final = path.with_name("video.mp4")
    if (width, height) == (native_width, native_height):
        output.replace(final)
    else:
        crop = f"crop={width}:{height}:{(native_width-width)//2}:{(native_height-height)//2}:exact=1"
        subprocess.run([settings["media"]["ffmpeg"], "-loglevel", "error", "-y", "-i", str(output),
                        "-vf", crop, "-c:v", "libx264", "-crf", "16", "-preset", "fast",
                        "-c:a", "copy", "-movflags", "+faststart", str(final)], check=True)
        output.unlink()
    receipt = read(output.with_suffix(".sampling.json"))
    metrics = {key: receipt[key] for key in ("seed", "prompt_sha256", "frames", "fps", "forwards") if key in receipt}
    write(path.with_name("metrics.json"), {**metrics, "resolution": [width, height],
          "model": model, "dit": package["precision"], "encoder": "bf16"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    run(discover(config(args.config)), args.input.resolve(), dry_run=args.dry_run)


if __name__ == "__main__":
    main()
