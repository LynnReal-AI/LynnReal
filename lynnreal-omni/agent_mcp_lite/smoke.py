"""End-to-end check through a standard MCP client. Defaults to CPU validation."""

import argparse
import asyncio
import json
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from race import demo_request
from variants import DEFAULT, STEPS, home_for


async def test(home, render, seconds=None, size=None, silent=False, upscale=False, second=False):
    name = json.loads((home / "config.json").read_text()).get("variant", "base8")
    prefix = name + "_lite_"
    spec = json.loads((home / "mcp.json").read_text())["mcpServers"][f"lynnreal-{name}-lite"]
    server = StdioServerParameters(**spec)
    async with (
        stdio_client(server) as (reader, writer),
        ClientSession(reader, writer) as session,
    ):
        await session.initialize()
        names = {t.name for t in (await session.list_tools()).tools}
        assert {
            prefix + "info",
            prefix + "submit",
            prefix + "status",
            prefix + "cancel",
            prefix + "jobs",
            prefix + "unload",
        } <= names

        async def call(name, **args):
            response = await session.call_tool(name, arguments=args)
            if response.isError:
                raise RuntimeError(response.content[0].text)
            return response.structuredContent or json.loads(response.content[0].text)

        info = await call(prefix + "info")
        if info["missing"]:
            raise RuntimeError(str(info["missing"]))
        print("GPU", info["gpu"], flush=True)
        request = demo_request(Path(info["input"]), name)
        if seconds is not None:
            request["seconds"] = seconds
        if size is not None:
            request["width"], request["height"] = size
        if upscale or second:
            request["enable_1080p"] = True
            if second:
                if name != "base8":
                    raise ValueError("Second pass requires Base 8")
                request["enable_second_pass"] = True
        expected_steps = STEPS[name] + int(upscale or second) + 3 * int(second)
        from runner import output_size
        expected_size = output_size(request)
        if silent:
            request["generate_audio"] = False
        assert info["variant"] == name and info["steps"] == STEPS[name] and info["audio_default"]
        task = "white-with-image" if name == "base8" else "ref-image"
        job = await call(prefix + "submit", **request, dry_run=not render)
        if (
            job["generate_audio"] == silent
            or job["task"] != task
            or job["frames"] != request["seconds"] * 24
            or job["steps"] != expected_steps
        ):
            raise RuntimeError(f"Unexpected demo job: {job}")
        print("job_id", job["job_id"], flush=True)
        while job["state"] in ("queued", "running"):
            job = await call(prefix + "status", job_id=job["job_id"], wait_seconds=20)
            print(
                job["state"],
                job.get("stage"),
                job.get("completed_steps"),
                job.get("elapsed_s"),
                flush=True,
            )
        print(json.dumps(job, ensure_ascii=False, indent=2))
        if job["state"] != ("completed" if render else "validated"):
            raise SystemExit(1)
        if render and (
            job["completed_steps"] != expected_steps
            or job["audio"] == silent
            or job["fps"] != 24
            or (job["width"], job["height"]) != expected_size
        ):
            raise RuntimeError(f"Unexpected demo output: {job}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--variant", choices=STEPS, default=DEFAULT)
    cli.add_argument("--home", type=Path)
    cli.add_argument("--seconds", type=int)
    cli.add_argument("--size", type=int, nargs=2, metavar=("WIDTH", "HEIGHT"))
    cli.add_argument("--enable-1080p", action="store_true")
    cli.add_argument("--enable-second-pass", action="store_true", help="Includes 1080p")
    cli.add_argument("--silent", action="store_true")
    cli.add_argument(
        "--render",
        action="store_true",
        help="Render the included example on GPU",
    )
    options = cli.parse_args()
    asyncio.run(
        test(
            (options.home or home_for(options.variant)).expanduser(),
            options.render,
            options.seconds,
            options.size,
            options.silent,
            options.enable_1080p,
            options.enable_second_pass,
        )
    )
