"""Local stdio tools. Keep protocol stdout separate from sampler output."""

import argparse
import asyncio
import subprocess
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

import runner

mcp = FastMCP("lynnreal-base8-lite")


@mcp.tool()
def base8_lite_info() -> dict[str, Any]:
    """Check the Base 8 Lite installation, media root and selected GPU without loading weights.
    idle_seconds=-1 keeps the worker until base8_lite_unload, 0 releases it after the queue drains.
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
    return {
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
        "steps": 8,
    }


@mcp.tool()
def base8_lite_submit(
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
) -> dict[str, Any]:
    """Queue an 8-step video and return job_id. Call base8_lite_status to get the result.
    Use text alone, first_frame, image_refs, or a purpose-built whitebox with optional
    first_frame. Paths are in the configured input folder. Whitebox is VAE-only.
    All modes generate stereo by default. Set generate_audio=false for silent video.
    Use text for camera moves. Use 1-15 s, multiples of 32 up to 1344x768 pixels.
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
    )
    return runner.submit(config, prompt, req)


@mcp.tool()
async def base8_lite_status(job_id: str, wait_seconds: int = 0) -> dict[str, Any]:
    """Get state, progress and verified output paths. Optionally wait for up to 30 seconds."""
    return await asyncio.to_thread(runner.status, runner.read(config), job_id, wait_seconds)


@mcp.tool()
def base8_lite_cancel(job_id: str) -> dict[str, Any]:
    """Request cancellation of one queued or running job. Check base8_lite_status for confirmation."""
    return runner.cancel(runner.read(config), job_id)


@mcp.tool()
def base8_lite_jobs() -> list[dict[str, Any]]:
    """Recover up to 10 recent job IDs, including jobs submitted before a reconnect."""
    cfg = runner.read(config)
    jobs = sorted(
        Path(cfg["jobs"]).glob("*/status.json"), key=lambda p: p.stat().st_mtime, reverse=True
    )
    return [runner.status(cfg, p.parent.name) for p in jobs[:10]]


@mcp.tool()
def base8_lite_unload() -> dict[str, Any]:
    """Release the resident engine after all queued jobs finish. Does not cancel jobs."""
    return runner.release(runner.read(config))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--config", type=Path, required=True)
    config = cli.parse_args().config.resolve(strict=True)
    mcp.run(transport="stdio")
