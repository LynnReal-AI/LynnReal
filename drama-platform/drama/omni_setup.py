"""Prepare a local Omni 2 runtime from the sibling release and public dependencies."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from .deploy import PROJECT, environment, retry, run
from .state import config

DIFFUSERS = "abc5e9bf71fd38f53cd471bc3acaa84bc5ecbfdc"
SOLARWM = "2fe1ea9aca072f787bbba07ee9380b0e1ea7563b"


def isolate_code(source, destination):
    guard = 'if attention["implementation"] != "upstream_fa3_autograd":'
    replacement = 'if attention["implementation"] not in {"upstream_fa3_autograd", "flash", "_native_flash"}:'
    with TemporaryDirectory(prefix=".omni-code-", dir=destination.parent) as folder:
        stage = Path(folder) / "model"
        shutil.copytree(source / "model", stage, ignore=shutil.ignore_patterns(
            "__pycache__", "*.pyc", ".ipynb_checkpoints"))
        pipeline = stage / "pipeline.py"
        text = pipeline.read_text(encoding="utf-8")
        if guard in text:
            pipeline.write_text(text.replace(guard, replacement, 1), encoding="utf-8")
        if destination.exists():
            shutil.rmtree(destination)
        stage.rename(destination)


def setup(settings, driver):
    video = settings["video"]
    source = Path(video.get("release_source", PROJECT.parent / "lynnreal-omni"))
    requirements = source / "requirements.txt"
    patch = source / "script/runtime/diffusers-h3.patch"
    destination = Path(video["runtime_code"])
    if not (source / "model/pipeline.py").is_file() or not requirements.is_file() or not patch.is_file():
        raise FileNotFoundError("Place the Omni 2 release source next to the application or set video.release_source")
    root = destination.parent
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    env = {key: value for key, value in os.environ.items() if not key.startswith(("PIP_", "HF_TOKEN"))}
    env.update(PIP_CONFIG_FILE=os.devnull, PYTHONDONTWRITEBYTECODE="1")
    python = environment(Path(video["python"]).parent.parent)
    if driver < 560:
        raise RuntimeError("A CUDA 12.6-compatible NVIDIA driver is needed")
    if driver >= 570:
        cuda, torch, vision = "cu128", "2.9.1", "0.24.1"
    else:
        cuda, torch, vision = "cu126", "2.7.1", "0.22.1"
    stamp = root / "installed.sha256"
    files = sorted((source / "model").glob("*.py"))
    digest = hashlib.sha256(b"".join(file.read_bytes() for file in (*files, requirements, patch, Path(__file__)))
                            + f"{cuda}:{torch}:{DIFFUSERS}:{SOLARWM}".encode()).hexdigest()

    def pip(*args):
        retry(lambda: run(python, "-m", "pip", "install", "--timeout", "45", "--retries", "3", *args,
                          env=env, cwd=PROJECT, timeout=3600))

    check = ("import sys, torch; sys.path.insert(0, sys.argv[1]); import pipeline; "
             "assert torch.cuda.is_available() and torch.cuda.is_bf16_supported(including_emulation=False)")
    if stamp.is_file() and stamp.read_text() == digest and (destination / "pipeline.py").is_file():
        if subprocess.run([python, "-c", check, destination], env=env, timeout=120).returncode == 0:
            return
    pip("--index-url", f"https://download.pytorch.org/whl/{cuda}", f"torch=={torch}",
        f"torchvision=={vision}", f"torchaudio=={torch}")
    pip("-r", requirements, "ninja", "packaging")
    with TemporaryDirectory(prefix=".omni-dependencies-", dir=root) as folder:
        diffusers = Path(folder) / "diffusers"
        run("git", "init", "-q", diffusers)
        retry(lambda: run("git", "-C", diffusers, "fetch", "--depth=1",
                          "https://github.com/huggingface/diffusers.git", DIFFUSERS, timeout=300))
        run("git", "-C", diffusers, "checkout", "--detach", "FETCH_HEAD")
        run("git", "-C", diffusers, "apply", patch.resolve())
        pip(diffusers, f"git+https://github.com/Junchao-cs/SolarWM.git@{SOLARWM}")
    isolate_code(source, destination)
    run(python, "-c", check, destination, env=env, timeout=120)
    stamp.write_text(digest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--driver", type=int, required=True)
    args = parser.parse_args()
    setup(config(args.config), args.driver)


if __name__ == "__main__":
    main()
