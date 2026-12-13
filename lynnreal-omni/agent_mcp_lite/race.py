"""Use the same dedicated whitebox assets as the public 4 s race workflow."""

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


def prepare_race(media: Path):
    target = media / SUBDIR
    target.mkdir(exist_ok=True)
    if target.is_symlink():
        raise ValueError(f"Use a regular directory for the demo: {target}")
    for src in ASSETS:
        dest = target / src.name
        if dest.exists() or dest.is_symlink():
            if dest.is_symlink() or not dest.is_file() or not filecmp.cmp(src, dest, shallow=False):
                raise FileExistsError(
                    f"Demo input differs: {dest}. Choose another --input directory."
                )
        else:
            shutil.copyfile(src, dest)


def race_request(media: Path):
    for src in ASSETS:
        dest = media / SUBDIR / src.name
        if not dest.is_file() or not filecmp.cmp(src, dest, shallow=False):
            raise ValueError(
                f"Check the race demo asset at {dest}. Run install.py to add missing files."
            )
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
