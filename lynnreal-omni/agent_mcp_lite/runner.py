"""Filesystem queue for one resident Lite engine per installation."""

import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

from variants import STEPS, variant, weights

HERE = Path(__file__).resolve().parent
DEFAULT_IDLE_SECONDS = -1
DONE = {"validated", "completed", "cancelled", "failed", "interrupted"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def check(cfg, silent=False):
    missing = []
    for name, item in weights(variant(cfg)).items():
        if silent and "audio_vae" in name:
            continue
        p = Path(cfg["weights"]) / name
        if not p.is_file() or p.stat().st_size != item["size"]:
            missing.append(name)
    for p in (
        Path(cfg["engine"]) / "comfy_extras/nodes_minimax_h3.py",
        Path(cfg["python"]),
    ):
        if not p.is_file():
            missing.append(str(p))
    for exe in ("ffprobe", "ffmpeg"):
        if not shutil.which(exe):
            missing.append(exe)
    return missing


def asset(folder, name, kind):
    root = Path(folder).resolve(strict=True)
    p = (root / name).resolve(strict=True)
    valid = (".png", ".jpg", ".jpeg", ".webp") if kind == "image" else (".mov", ".mp4", ".mkv")
    if not p.is_relative_to(root) or not p.is_file() or p.suffix.lower() not in valid:
        raise ValueError(f"Expected {kind} inside {root}")
    data = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "json",
            str(p),
        ],
        timeout=30,
    )
    if not json.loads(data).get("streams"):
        raise ValueError(f"No video stream in {name}")
    return str(p)


def plan(
    cfg,
    prompt,
    seconds,
    width,
    height,
    seed,
    first_frame,
    whitebox,
    image_refs,
    dry_run,
    rewrite,
    generate_audio=True,
):
    if not prompt.strip() or len(prompt) > 32000:
        raise ValueError("Provide a non-empty prompt up to 32000 characters")
    if not 1 <= seconds <= 15 or not 0 <= seed < 2**63:
        raise ValueError("Use 1–15 seconds and a nonnegative 63-bit seed")
    name = variant(cfg)
    limit = 1344 * 768 if name == "base8" else 1792 * 768
    if name != "base8" and whitebox:
        raise ValueError("Choose Base 8 Lite for whitebox input")
    if min(width, height) < 32 or width % 32 or height % 32 or width * height > limit:
        raise ValueError(f"Use multiples of 32 and at most {limit} pixels")
    if len(image_refs) > 9 or (image_refs and (whitebox or first_frame)):
        raise ValueError("Use up to nine images separately from first frame and whitebox")
    first = asset(cfg["input"], first_frame, "image") if first_frame else ""
    structure = asset(cfg["input"], whitebox, "video") if whitebox else ""
    images = [asset(cfg["input"], p, "image") for p in image_refs]
    if structure:
        task = "white-with-image" if first else "white-without-image"
    else:
        task = "ti2v" if first else ("ref-image" if images else "t2v")
    return {
        "task": task,
        "frames": seconds * 24,
        "width": width,
        "height": height,
        "seed": seed,
        "first_frame": first,
        "whitebox": structure,
        "image_refs": images,
        "dry_run": dry_run,
        "rewrite": rewrite,
        "generate_audio": generate_audio,
    }


def effective(prompt, req):
    if not req["rewrite"]:
        return prompt
    sys.path.insert(0, str(HERE.parent / "model"))
    try:
        from prompt_rewrite import rewrite
    finally:
        sys.path.pop(0)
    refs = [
        SimpleNamespace(kind="image", media="image")
        for _ in req["image_refs"] + ([1] if req["first_frame"] else [])
    ]
    if req["whitebox"]:
        refs.append(SimpleNamespace(kind="structure", media="video"))
    return rewrite(prompt, req["task"], refs, req["frames"], whitebox_audio=req["generate_audio"])


def job_folder(cfg, job_id):
    if not re.fullmatch("[0-9a-f]{32}", job_id):
        raise ValueError("Invalid job ID")
    return Path(cfg["jobs"]) / job_id


@contextmanager
def gate(cfg):
    with (Path(cfg["home"]) / "queue.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def active(cfg):
    with (Path(cfg["home"]) / "engine.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        return False


def start(cfg, config):
    home = Path(cfg["home"])
    with (
        (home / "engine.lock").open("a") as lock,
        (home / "engine.log").open("ab") as log,
    ):
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        env = os.environ.copy()
        for key in ("PYTHONPATH", "VIRTUAL_ENV", "PYTHONHOME"):
            env.pop(key, None)
        env.update(
            CUDA_VISIBLE_DEVICES=cfg["gpu"],
            HF_HUB_OFFLINE="1",
            TRANSFORMERS_OFFLINE="1",
            OMP_NUM_THREADS="5",
            PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True",
            TOKENIZERS_PARALLELISM="false",
            PYTHONDONTWRITEBYTECODE="1",
        )
        subprocess.Popen(
            [
                cfg["python"],
                "-u",
                str(HERE / "worker.py"),
                str(config),
                str(lock.fileno()),
            ],
            start_new_session=True,
            cwd=home,
            env=env,
            pass_fds=(lock.fileno(),),
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
        )


def submit(config, prompt, req):
    cfg = read(config)
    missing = check(cfg, silent=not req["generate_audio"])
    if missing:
        raise FileNotFoundError("Missing or incomplete: " + ", ".join(missing))
    text = effective(prompt, req)
    folder = job_folder(cfg, uuid.uuid4().hex)
    folder.mkdir(mode=0o700, parents=True)
    (folder / "prompt.txt").write_text(prompt, encoding="utf8")
    (folder / "effective.txt").write_text(text, encoding="utf8")
    write(folder / "request.json", req)
    state = {
        "job_id": folder.name,
        "task": req["task"],
        "state": "validated" if req["dry_run"] else "queued",
        "frames": req["frames"],
        "variant": variant(cfg),
        "steps": STEPS[variant(cfg)],
        "generate_audio": req["generate_audio"],
        "dry_run": req["dry_run"],
        "submitted": time.time(),
    }
    with gate(cfg):
        write(folder / "status.json", state)
        if not req["dry_run"]:
            try:
                (Path(cfg["home"]) / "queue.ready").touch()
                start(cfg, config)
            except OSError as exc:
                state.update(state="failed", error=str(exc))
                write(folder / "status.json", state)
    return state


def status(cfg, job_id, wait=0):
    p = job_folder(cfg, job_id) / "status.json"
    end = time.monotonic() + min(30, max(0, wait))
    while True:
        s = read(p)
        if s["state"] in DONE:
            return s
        with gate(cfg):
            if not active(cfg):
                s = read(p)
                if s["state"] not in DONE:
                    s.update(state="interrupted", error="Worker exited. Check engine.log.")
                    write(p, s)
                return s
        if time.monotonic() >= end:
            now = time.time()
            s.update(
                queue_s=round(s.get("started", now) - s["submitted"], 2),
                elapsed_s=round(now - s.get("started", now), 2),
            )
            return s
        time.sleep(0.25)


def release(cfg):
    with gate(cfg):
        running = active(cfg)
        if running:
            (Path(cfg["home"]) / "unload").touch()
    return {"status": "release_after_queue" if running else "already_unloaded"}


def cancel(cfg, job_id):
    folder = job_folder(cfg, job_id)
    with gate(cfg):
        path = folder / "status.json"
        state = read(path)
        if state["state"] == "queued":
            state.update(state="cancelled")
            write(path, state)
        elif state["state"] == "running":
            (folder / "cancel").touch()
            state["cancel_requested"] = True
        return state
