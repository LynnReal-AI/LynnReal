"""Prepare the original racing and deep-sea workflow inputs."""

import filecmp
import shutil
from pathlib import Path

CORE = Path(__file__).resolve().parents[1] / "comfyui"
ASSETS = (
    CORE / "examples/input/race_first.png",
    CORE / "examples/input/race_whitebox.mp4",
    CORE / "prompts/race_4s.txt",
)
SUBDIR = "base8_lite_race"


FLASH_ASSETS = (
    CORE / "examples/input/deepsea_Picture1_platform_destroyed.png",
    CORE / "examples/input/deepsea_Picture2_aircraft.png",
    CORE / "prompts/deepsea.txt",
)
FLASH_DIR = "flash_lite_deepsea"


def prepare_race(media: Path):
    prepare_demo(media, "base8")


def prepare_demo(media, name):
    assets, subdir = (ASSETS, SUBDIR) if name == "base8" else (FLASH_ASSETS, FLASH_DIR)
    target = media / subdir
    target.mkdir(exist_ok=True)
    if target.is_symlink():
        raise ValueError(f"Use a regular directory for the demo: {target}")
    for src in assets:
        dest = target / src.name
        if dest.exists() or dest.is_symlink():
            if dest.is_symlink() or not dest.is_file() or not filecmp.cmp(src, dest, shallow=False):
                raise FileExistsError(
                    f"Demo input differs: {dest}. Choose another --input directory."
                )
        else:
            shutil.copyfile(src, dest)


def race_request(media: Path):
    return demo_request(media, "base8")


def demo_request(media, name):
    assets, subdir = (ASSETS, SUBDIR) if name == "base8" else (FLASH_ASSETS, FLASH_DIR)
    for src in assets:
        dest = media / subdir / src.name
        if not dest.is_file() or not filecmp.cmp(src, dest, shallow=False):
            raise ValueError(
                f"Check the demo asset at {dest}. Run install.py to add missing files."
            )
    if name != "base8":
        return {
            "prompt": assets[2].read_text(encoding="utf8"),
            "image_refs": [f"{subdir}/{p.name}" for p in assets[:2]],
            "width": 1792,
            "height": 768,
            "seconds": 5,
            "seed": 777,
            "rewrite": False,
        }
    return {
        "prompt": ASSETS[2].read_text(encoding="utf-8"),
        "whitebox": f"{SUBDIR}/race_whitebox.mp4",
        "first_frame": f"{SUBDIR}/race_first.png",
        "seconds": 4,
        "width": 1024,
        "height": 576,
        "seed": 20261209,
        "rewrite": False,
    }
