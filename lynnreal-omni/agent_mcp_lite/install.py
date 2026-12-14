"""Install an isolated, local, headless Omni 2 Lite MCP server."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import venv
import zipfile
from pathlib import Path

from race import prepare_demo
from runner import DEFAULT_IDLE_SECONDS, HERE, active, check, gate, read, write
from variants import DEFAULT, STEPS, home_for, weights

REV = "f42b24efbeee194513fff465d84ad6913a2698d5"
ARCHIVE_SHA = "3c095a52c55f6dceef139a1925eac33a6015e402156ffd1713130d16c9c127d2"


def run(*cmd, **kwargs):
    subprocess.run([str(x) for x in cmd], check=True, **kwargs)


def python_at(path):
    # Resolving a venv symlink would silently select the base Python instead.
    path = path.expanduser().absolute()
    if not path.is_file() or not os.access(path, os.X_OK):
        raise SystemExit(f"Python not found: {path}")
    return path


def isolate(folder):
    py = folder / "bin/python"
    if not py.exists():
        venv.EnvBuilder(with_pip=True).create(folder)
    return python_at(py)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch_core(home):
    target = home / ("engine-" + REV[:10])
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=home) as tmp:
            z = Path(tmp) / "core.zip"
            urllib.request.urlretrieve(
                f"https://codeload.github.com/Comfy-Org/ComfyUI/zip/{REV}", z
            )
            if sha(z) != ARCHIVE_SHA:
                raise SystemExit("Engine archive checksum mismatch")
            with zipfile.ZipFile(z) as data:
                data.extractall(tmp)
            (Path(tmp) / ("ComfyUI-" + REV)).rename(target)
    return target


def prepare(home):
    if sys.version_info[:2] != (3, 12) or sys.platform != "linux":
        raise SystemExit(
            "Use Python 3.12 on Linux/WSL2, or --engine-python for an existing installation"
        )
    py = isolate(home / "runtime")
    track = home / "runtime" / "base8_lite.sha256"
    spec = HERE / "runtime.txt"
    if not track.exists() or track.read_text() != sha(spec):
        run(
            py,
            "-m",
            "pip",
            "install",
            "--index-url",
            "https://download.pytorch.org/whl/cu126",
            "torch==2.7.1",
            "torchvision==0.22.1",
            "torchaudio==2.7.1",
        )
        run(py, "-m", "pip", "install", "-r", spec)
        track.write_text(sha(spec))
    return py


def inventory(root, model_name, download, verify):
    root.mkdir(parents=True, exist_ok=True)
    files = weights(model_name)
    needed = sum(v["size"] for k, v in files.items() if not (root / k).is_file())
    if download and shutil.disk_usage(root).free < needed:
        raise SystemExit(f"Downloads need {needed / 2**30:.2f} GiB of free space")
    for name, meta in files.items():
        path = root / name
        fetched = False
        if not path.is_file() and download:
            from huggingface_hub import hf_hub_download

            path.parent.mkdir(parents=True, exist_ok=True)
            print("Downloading", name, flush=True)
            # Stage under the final filesystem, avoiding a second 42 GiB cache copy.
            src = Path(
                hf_hub_download(
                    repo_id=meta["repo"],
                    filename=meta["src"],
                    revision=meta["revision"],
                    local_dir=root / ".downloads",
                )
            )
            if src.stat().st_size != meta["size"] or sha(src) != meta["sha256"]:
                raise SystemExit(f"Download checksum mismatch: {src}")
            src.replace(path)
            fetched = True
        if not path.is_file():
            raise SystemExit(f"Missing {path}. Pass --download or --models /path/to/models")
        if path.stat().st_size != meta["size"] or (
            verify and not fetched and sha(path) != meta["sha256"]
        ):
            raise SystemExit(f"Check the existing file at {path}. It was left unchanged.")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--variant",
        choices=[
            n
            for n in STEPS
            if f"diffusion_models/omni2_{n}_lite.safetensors" in read(HERE / "weights.json")
        ],
        default=DEFAULT,
    )
    ap.add_argument("--home", type=Path)
    ap.add_argument("--engine", type=Path, help="Existing compatible engine source directory")
    ap.add_argument("--engine-python", type=Path, help="Existing compatible inference Python")
    ap.add_argument("--mcp-python", type=Path, help="Reuse an MCP SDK v1 Python")
    ap.add_argument(
        "--models", type=Path, help="Directory containing diffusion_models, text_encoders and vae"
    )
    ap.add_argument("--input", type=Path)
    ap.add_argument("--gpu", default=None, help="Physical GPU index. Default: first visible GPU")
    ap.add_argument(
        "--download", action="store_true", help="Fetch missing weights for this variant"
    )
    ap.add_argument("--enhancement", choices=("none", "refiner", "second"), default="none",
                    help="Optional weights with --download. Second includes Refiner and requires Base 8.")
    ap.add_argument("--verify", action="store_true", help="Also SHA-256 check existing weights")
    # Older install commands used this flag. Whitebox now needs the audio VAE too.
    ap.add_argument("--whitebox-only", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument(
        "--idle-seconds",
        type=int,
        default=DEFAULT_IDLE_SECONDS,
        help="Idle timeout in seconds. -1 keeps the worker resident until manual unload (default), 0 exits when the queue drains.",
    )
    ap.add_argument("--codex", action="store_true")
    args = ap.parse_args()
    if args.enhancement != "none" and not args.download:
        ap.error("Use --download to fetch optional enhancement weights")
    if args.enhancement == "second" and args.variant != "base8":
        ap.error("Second pass requires Base 8")
    if os.name != "posix":
        ap.error("Use Linux/WSL2 on your GPU machine")
    if args.idle_seconds < -1:
        ap.error("Use -1 for unlimited residency, 0 for immediate release or a positive timeout")
    gpu = (
        args.gpu
        if args.gpu is not None
        else os.environ.get("CUDA_VISIBLE_DEVICES", "0").split(",")[0]
    )
    if not gpu.isdecimal() and not gpu.startswith(("GPU-", "MIG-")):
        ap.error("Select one visible NVIDIA GPU")
    for exe in ["ffmpeg", "ffprobe"] + (["codex"] if args.codex else []):
        if not shutil.which(exe):
            ap.error(f"Install {exe} in this environment first")
    if not args.engine_python and (sys.platform != "linux" or sys.version_info[:2] != (3, 12)):
        ap.error("Use Python 3.12 on Linux/WSL2 or provide --engine-python")
    if "libx264" not in subprocess.check_output(["ffmpeg", "-hide_banner", "-encoders"], text=True):
        ap.error("Install FFmpeg with libx264 support")
    name = args.variant
    server = f"lynnreal-{name}-lite"
    home = (args.home or home_for(name)).expanduser().resolve()
    if (home / "config.json").exists() and read(home / "config.json").get(
        "variant", "base8"
    ) != name:
        ap.error("Choose a separate --home for each Lite variant")
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    if active({"home": home}):
        ap.error(f"Call {name}_lite_unload and wait for the worker to exit before reconfiguring")
    core = args.engine.expanduser().resolve(strict=True) if args.engine else fetch_core(home)
    default_models = home / "models" if name == "base8" or args.home else home.parent / "models"
    models = (
        (args.models or (core / "models" if args.engine else default_models)).expanduser().resolve()
    )
    media = (args.input or home / "input").expanduser().resolve()
    if not args.download and not (models / next(iter(weights(name)))).is_file():
        ap.error("Pass --download for new weights or --models for a local Lite installation")
    py = python_at(args.engine_python) if args.engine_python else prepare(home)
    cfg = {
        "variant": name,
        "python": str(py),
        "engine": str(core),
        "input": str(media),
        "weights": str(models),
        "home": str(home),
        "gpu": gpu,
        "jobs": str(home / "jobs"),
        "idle_seconds": args.idle_seconds,
    }
    for folder in (media, home / "jobs"):
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    env = {
        k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV")
    }
    env["CUDA_VISIBLE_DEVICES"] = gpu
    run(
        py,
        "-c",
        """import json,sys
from engine import LiteEngine
engine=LiteEngine(json.loads(sys.argv[1]))
import torch
from comfy_extras.nodes_minimax_h3 import MiniMaxH3ImageToVideo, MiniMaxH3ReferenceToVideo
from comfy_extras.nodes_video import InputImpl
from comfy_extras.nodes_audio import VAEDecodeAudio
from comfy_extras.nodes_custom_sampler import SamplerCustomAdvanced
if not torch.cuda.is_available(): raise RuntimeError("CUDA unavailable")
print(torch.cuda.get_device_name(0), "free/total GiB", [round(v/2**30,2) for v in torch.cuda.mem_get_info()])
""",
        json.dumps(cfg),
        env=env,
        cwd=HERE,
    )
    mcp = python_at(args.mcp_python) if args.mcp_python else isolate(home / "mcp")
    if not args.mcp_python:
        run(mcp, "-m", "pip", "install", "-r", HERE / "requirements.txt")
    run(mcp, "-c", "from mcp.server.fastmcp import FastMCP")
    run(
        py,
        "-c",
        "import sys; from pathlib import Path; from install import inventory; inventory(Path(sys.argv[1]), sys.argv[2], *[s=='True' for s in sys.argv[3:]])",
        models,
        name,
        args.download,
        args.verify,
        env=env,
        cwd=HERE,
    )
    if args.enhancement != "none":
        helper = HERE.parent / "comfyui/custom_nodes/ComfyUI-LynnReal-Omni2-Native/enhancements.py"
        run(py, helper, "--models", models, "--variant", name, "--download", args.enhancement, env=env)
    missing = check(cfg)
    if missing:
        raise SystemExit("Missing: " + ", ".join(missing))
    prepare_demo(media, name)
    config = home / "config.json"
    cmd = [str(mcp), str(HERE / "server.py"), "--config", str(config)]
    with gate(cfg):
        if active(cfg):
            ap.error("Worker started during installation. Unload before reconfiguring.")
        write(config, cfg)
        write(home / "mcp.json", {"mcpServers": {server: {"command": cmd[0], "args": cmd[1:]}}})
    if args.codex:
        run("codex", "mcp", "add", server, "--", *cmd)
    if args.idle_seconds == -1:
        print(
            f"Idle timeout disabled. Call {name}_lite_unload to release the GPU after the queue drains."
        )
    print("MCP config:", home / "mcp.json", "\nInput:", media, "\nOutput:", home / "jobs")


if __name__ == "__main__":
    main()
