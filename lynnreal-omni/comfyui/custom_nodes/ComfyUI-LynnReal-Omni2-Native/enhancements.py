"""Plan optional downloads without network access. Fetch only an explicit selection."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil

REPO = "stdstu123/LynnReal-Omni-2-1080p-Refiner"
REVISION = "6b9f51adad58c32fddea771a593b190df56f8c9b"
FOLDER = Path("diffusion_models/omni2_1080p")
SECOND = "omni2_second.safetensors"
FILES = {
    "omni2_refiner.safetensors": (40157801256, "5d06de1d1f1d91f72854669704658a0af73a54f6e61333fae7ea3640b717efd0"),
    "minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors": (690592992, "4f57821f5837f32f7142b67d815606dbd7550f194e5c769f7d6c3f83b146a5e6"),
    "provenance.json": (329, "1fc4dc08ef4b6959bd8e873b664302e96d65df51244ceeafd14fb87a2cdac774"),
    SECOND: (78732328, "03e4f6b4bc6ad5e4ce9f1ec01b8fc365e87a7dd4eab28385f90a2346f45a1af3"),
}


def verify(path, name):
    size, digest = FILES[name]
    if path.stat().st_size == size:
        h = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(8 << 20), b""):
                h.update(block)
        if h.hexdigest() == digest:
            return
    raise SystemExit(f"Checksum mismatch. File left unchanged at {path}")


def plan(root, variant, selection=None):
    choices = {"none": [], "refiner": [n for n in FILES if n != SECOND]}
    if variant == "base8":
        choices["second"] = list(FILES)
    if selection is not None:
        if selection not in choices:
            raise SystemExit("Second pass requires Base 8")
        choices = {selection: choices[selection]}
    missing = {}
    for name in dict.fromkeys(n for files in choices.values() for n in files):
        path = root / FOLDER / name
        if path.is_file():
            verify(path, name)
        elif path.exists() or path.is_symlink():
            raise SystemExit(f"Check existing path {path}")
        else:
            missing[name] = FILES[name][0]
    result = {}
    for mode, names in choices.items():
        files = {n: missing[n] for n in names if n in missing}
        size = sum(files.values())
        result[mode] = dict(bytes=size, GB=round(size / 1e9, 3), MB=round(size / 1e6, 2), files=files)
    return result


def fetch(root, report):
    if not report["files"]:
        return
    root.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(root).free < report["bytes"]:
        raise SystemExit(f"Need {report['bytes']} more bytes for the selected weights")
    from huggingface_hub import hf_hub_download

    for name in report["files"]:
        dst = root / FOLDER / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        src = Path(hf_hub_download(repo_id=REPO, revision=REVISION, filename=(FOLDER / name).as_posix(),
                                   local_dir=root / ".downloads"))
        verify(src, name)
        if dst.exists() or dst.is_symlink():
            raise SystemExit(f"Check existing file {dst}")
        src.replace(dst)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", type=Path, required=True, help="Shared models directory")
    parser.add_argument("--variant", choices=("flash3", "flash30", "base8"), required=True)
    parser.add_argument("--download", choices=("refiner", "second"),
                        help="Fetch this option, including all its prerequisites")
    args = parser.parse_args()
    models = args.models.expanduser().resolve()
    report = plan(models, args.variant, args.download)
    print(json.dumps(report, indent=2), flush=True)
    if args.download:
        fetch(models, report[args.download])
