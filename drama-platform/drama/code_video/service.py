"""Job entry points for authoring, staging and rendering a mesh-guided film."""

import argparse
from pathlib import Path
import shutil
from types import SimpleNamespace

from ..state import DISTILL_MODEL, config, read, write
from .scene_program import FPS


OPERATION = "code-to-video-dit-render"
WIDTH, HEIGHT = 1024, 576
PHASES = (
    "mesh_layout", "mesh_motion", "mesh_direction", "mesh_reference", "mesh_guides", "mesh_appearance",
    "mesh_encode", "mesh_load", "mesh_sample", "mesh_assembly", "mesh_exposure",
)


def runtime(settings):
    from ..distill_release import binding

    options = settings.get("code_video", {})
    if options.get("enabled") is False:
        return None
    video = settings.get("video", {})
    release = options.get("release") or video.get("distill", {}).get("release")
    blender = options.get("blender") or settings.get("harness", {}).get("blender") or "blender"
    if video.get("backend") == "omni2" and not release:
        package = video.get("packages", {}).get(DISTILL_MODEL)
        code = Path(video.get("runtime_code") or ".")
        if package and (code / "pipeline.py").is_file() and shutil.which(blender):
            return Path(package["path"]), blender
        return None
    if not release or not shutil.which(blender):
        return None
    try:
        package, _, _, _, _ = binding({"release": release})
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not (package.parent / "model/pipeline.py").is_file():
        return None
    return package, blender


def reporter(folder):
    path = folder / "progress.json"
    high_water = read(path).get("milestone", 0) if path.is_file() else 0

    def report(phase, completed=0, total=0):
        nonlocal high_water
        high_water = max(high_water, PHASES.index(phase) * 32 + completed)
        write(path, {"phase": phase, "step": completed, "steps": total, "milestone": high_water})

    return report


def authored_film(folder, request, complete):
    from .detailed_author import author, render_direction
    from .shot_references import locate_assets

    profile = {"seconds": request["seconds"], "coverage": True}
    write(folder / "production.json", profile)
    report = reporter(folder)
    brief = request["prompt"]
    if request["style"] == "custom":
        brief += "\nVisual style: " + request["custom_style"]
    world = author(complete, folder, brief, profile, report)
    render_direction(complete, folder, world, brief, report)
    image = folder / "appearance.jpg"
    catalog = folder / "entity-boxes.json"
    if image.is_file() and not catalog.is_file():
        report("mesh_reference")
        locate_assets(complete, world, image, catalog)
    plan = {"title": world["title"], "duration": world["seconds"], "style": request["style"],
            "shots": [{"id": shot["id"], "start": shot["start"] / FPS, "seconds": shot["frames"] / FPS,
                       "action": shot["action"]} for shot in world["shots"]]}
    metrics = read(folder / "qwen-metrics.json")
    return plan, metrics


def render(settings, folder, request):
    from .detailed_film import digest, sample
    from .detailed_structure import controls
    from .exposure_finish import finish
    from ..media import LIGHT_CHANGE

    binding = runtime(settings)
    if binding is None:
        raise ValueError("No Blender and verified native DiT release configured for mesh rendering")
    package, blender = binding
    media = settings["media"]
    ffmpeg, ffprobe = media["ffmpeg"], media["ffprobe"]
    report = reporter(folder)
    controls(blender, ffmpeg, folder, report)

    output = folder / "renders" / request["style"]
    source, proof = output / "final.mp4", output / "verification.json"
    if not (source.is_file() and proof.is_file() and read(proof)["sha256"] == digest(source)):
        import torch

        device_gib = torch.cuda.get_device_properties(0).total_memory // 2**30
        default = min(50, max(0, (device_gib - 22) * 2 // 3))
        residents = settings.get("code_video", {}).get("resident_blocks", default)
        image = folder / "appearance.jpg"
        video = settings.get("video", {})
        native = video.get("packages", {}).get(DISTILL_MODEL)
        code = Path(video["runtime_code"]) if native else package.parent / "model"
        base = Path(native["base"]) if native else None
        arguments = SimpleNamespace(release=package.parent, model=package.name, run=folder, code=code, base=base,
                                    style=request["style"], width=WIDTH, height=HEIGHT,
                                    brief=request["prompt"],
                                    custom_style=request.get("custom_style", ""),
                                    reference=image if image.is_file() else None, seed=request["seed"],
                                    resident_blocks=int(residents))
        source = sample(arguments, ffmpeg, ffprobe, report)
    report("mesh_exposure")
    finished = folder / "video.mp4"
    captions = [request["prompt"], *(shot["action"] for shot in read(folder / "plan.json")["shots"])]
    finish(source, finished, read(proof), ffmpeg, ffprobe,
           planned_light_change=any(LIGHT_CHANGE.search(text) for text in captions))


def appearance_path(folder, request):
    uploaded = folder / "appearance.jpg"
    return uploaded if uploaded.is_file() else folder / "appearance" / request["style"] / "master.png"


def shot_path(folder, style, name, asset):
    if asset == "take":
        take = folder / "renders" / style / name
        return take / "video.mp4" if (take / "take.json").is_file() else None
    return folder / "structure" / name / ("opening.png" if asset == "opening" else "guide.mp4")


def main():
    from ..models import discover

    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    render(discover(config(args.config)), args.file.parent, read(args.file))


if __name__ == "__main__":
    main()
