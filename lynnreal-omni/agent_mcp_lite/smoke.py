"""End-to-end check through a standard MCP client. Defaults to CPU validation."""

import argparse
import asyncio
import json
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from race import race_request


async def test(home, render):
    spec = json.loads((home / "mcp.json").read_text())["mcpServers"][
        "lynnreal-base8-lite"
    ]
    server = StdioServerParameters(**spec)
    async with (
        stdio_client(server) as (reader, writer),
        ClientSession(reader, writer) as session,
    ):
        await session.initialize()
        names = {t.name for t in (await session.list_tools()).tools}
        assert {
            "base8_lite_info",
            "base8_lite_submit",
            "base8_lite_status",
            "base8_lite_cancel",
            "base8_lite_jobs",
            "base8_lite_unload",
        } <= names

        async def call(name, **args):
            response = await session.call_tool(name, arguments=args)
            if response.isError:
                raise RuntimeError(response.content[0].text)
            return response.structuredContent or json.loads(response.content[0].text)

        info = await call("base8_lite_info")
        if info["missing"]:
            raise RuntimeError(str(info["missing"]))
        print("GPU", info["gpu"], flush=True)
        request = race_request(Path(info["input"]))
        job = await call("base8_lite_submit", **request, dry_run=not render)
        if (
            not job["generate_audio"]
            or job["task"] != "white-with-image"
            or job["frames"] != 96
            or job["steps"] != 8
        ):
            raise RuntimeError(f"Unexpected racing job: {job}")
        print("job_id", job["job_id"], flush=True)
        while job["state"] in ("queued", "running"):
            job = await call("base8_lite_status", job_id=job["job_id"], wait_seconds=20)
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
            job["completed_steps"] != 8
            or not job["audio"]
            or job["fps"] != 24
            or (job["width"], job["height"]) != (1024, 576)
        ):
            raise RuntimeError(f"Unexpected race output: {job}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--home", type=Path, default=Path.home() / ".lynnreal/base8-lite")
    cli.add_argument(
        "--render",
        action="store_true",
        help="Render the 4 s race from a first frame and whitebox on GPU",
    )
    options = cli.parse_args()
    asyncio.run(test(options.home.expanduser(), options.render))
