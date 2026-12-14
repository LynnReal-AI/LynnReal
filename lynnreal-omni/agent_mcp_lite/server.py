"""Local stdio tools. Keep protocol stdout separate from sampler output."""

import argparse
import asyncio
import subprocess
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

import runner
from variants import STEPS, variant


def lite_info() -> dict[str, Any]:
    """Check the Lite installation, media root and selected GPU without loading weights.
    idle_seconds=-1 keeps the worker until unloaded, 0 releases it after the queue drains.
    """
    cfg = runner.read(config)
    try:
        gpu = subprocess.check_output(
            [
                "nvidia-smi",
                "-i",
                cfg["gpu"],
                "--query-gpu=name,memory.total,memory.free",
                "--format=csv,noheader",
            ],
            text=True,
            stderr=subprocess.STDOUT,
            timeout=8,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        gpu = "Not detected"
    with runner.gate(cfg):
        resident = runner.active(cfg)
    missing = runner.check(cfg)
    audio_missing = any("audio_vae" in name for name in missing)
    modes = ["t2v", "ti2v", "ref-image", "white-with-image", "white-without-image"]
    name = variant(cfg)
    if name != "base8":
        modes = modes[:3]
    return {
        "missing_1080p": runner.missing_enhancement(cfg),
        **({
            "missing_second_pass": runner.missing_enhancement(cfg, second=True),
        } if name == "base8" else {}),
        "variant": name,
        "gpu": gpu,
        "input": cfg["input"],
        "jobs": cfg["jobs"],
        "resident": resident,
        "idle_seconds": cfg.get("idle_seconds", runner.DEFAULT_IDLE_SECONDS),
        "missing": missing,
        "modes": modes,
        "audio_available": not audio_missing,
        "audio_default": True,
        "seconds": [1, 15],
        "fps": 24,
        "steps": STEPS[name],
    }


def lite_submit(
    prompt: str,
    seconds: int = 4,
    width: int = 1024,
    height: int = 576,
    seed: int = 0,
    first_frame: str = "",
    whitebox: str = "",
    image_refs: list[str] | None = None,
    dry_run: bool = False,
    rewrite: bool = False,
    generate_audio: bool = True,
    enable_1080p: bool = False,
    enable_second_pass: bool = False,
) -> dict[str, Any]:
    """Queue an 8-step video and return job_id. Call base8_lite_status to get the result.
    Use text alone, first_frame, image_refs, or a purpose-built whitebox with optional
    first_frame. Paths are in the configured input folder. Whitebox is VAE-only.
    All modes generate stereo by default. Set generate_audio=false for silent video.
    Use text for camera moves. Use 1-15 s, multiples of 32 up to 1344x768 pixels.
    enable_1080p adds one 1920x1080 reconstruction step to a 16:9 draft.
    enable_second_pass adds 3 more steps with enable_1080p for whitebox or text only.
    dry_run validates assets and model inventory without rendering. Preserve prompts by default.
    """
    req = runner.plan(
        runner.read(config),
        prompt,
        seconds,
        width,
        height,
        seed,
        first_frame,
        whitebox,
        image_refs or [],
        dry_run,
        rewrite,
        generate_audio,
        enable_1080p,
        enable_second_pass,
    )
    return runner.submit(config, prompt, req)


async def lite_status(job_id: str, wait_seconds: int = 0) -> dict[str, Any]:
    """Get state, progress and verified output paths. Optionally wait for up to 30 seconds."""
    return await asyncio.to_thread(runner.status, runner.read(config), job_id, wait_seconds)


def lite_cancel(job_id: str) -> dict[str, Any]:
    """Request cancellation of one queued or running job. Check lite_status for confirmation."""
    return runner.cancel(runner.read(config), job_id)


def lite_jobs() -> list[dict[str, Any]]:
    """Recover up to 10 recent job IDs, including jobs submitted before a reconnect."""
    cfg = runner.read(config)
    jobs = sorted(
        Path(cfg["jobs"]).glob("*/status.json"), key=lambda p: p.stat().st_mtime, reverse=True
    )
    return [runner.status(cfg, p.parent.name) for p in jobs[:10]]


def lite_unload() -> dict[str, Any]:
    """Release the resident engine after all queued jobs finish. Does not cancel jobs."""
    return runner.release(runner.read(config))


def flash_submit(
    prompt: str,
    seconds: int = 5,
    width: int = 1792,
    height: int = 768,
    seed: int = 777,
    first_frame: str = "",
    image_refs: list[str] | None = None,
    dry_run: bool = False,
    rewrite: bool = False,
    generate_audio: bool = True,
    enable_1080p: bool = False,
) -> dict[str, Any]:
    """Queue a Flash video and return job_id. Use text, first_frame, or 1-9 ordered image_refs
    under the input folder. Use 1-15 seconds, multiples of 32 and up to 1792x768 pixels.
    Set enable_1080p=true for one extra reconstruction step. 16:9 outputs 1920x1080,
    21:9 outputs 2520x1080. Default stereo and original prompt. Set dry_run=true to validate without rendering.
    """
    return lite_submit(
        prompt,
        seconds,
        width,
        height,
        seed,
        first_frame,
        "",
        image_refs,
        dry_run,
        rewrite,
        generate_audio,
        enable_1080p,
    )


def make_server(name):
    mcp = FastMCP(f"lynnreal-{name}-lite")
    for func in (lite_info, lite_status, lite_cancel, lite_jobs, lite_unload):
        mcp.add_tool(func, name=f"{name}_{func.__name__}")
    submit = lite_submit if name == "base8" else flash_submit
    mcp.add_tool(
        submit, name=f"{name}_lite_submit", description=f"{STEPS[name]} steps. {submit.__doc__}"
    )
    return mcp


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--config", type=Path, required=True)
    config = cli.parse_args().config.resolve(strict=True)
    mcp = make_server(variant(runner.read(config)))
    mcp.run(transport="stdio")
