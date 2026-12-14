"""Build the two standalone Lite MCP starters from the shared implementation."""

import hashlib
import json
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from variants import weights

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "release"
NODES = "comfyui/custom_nodes/ComfyUI-LynnReal-Omni2-Native"
COMMON = [
    "LICENSE",
    "NOTICE",
    "model/LICENSE-LBH",
    "model/lbh_backbone.py",
    "model/upscale_core.py",
    f"{NODES}/refiner.py",
    f"{NODES}/prefetch.py",
    f"{NODES}/enhancements.py",
    "model/prompt_rewrite.py",
    *[f"{NODES}/{name}.py" for name in ("__init__", "flash", "lite", "streaming", "whitebox")],
    *[
        f"agent_mcp_lite/{name}"
        for name in (
            "race.py",
            "engine.py",
            "install.py",
            "runner.py",
            "server.py",
            "smoke.py",
            "worker.py",
            "variants.py",
            "requirements.txt",
            "runtime.txt",
        )
    ],
]
BASE = [
    "comfyui/examples/input/race_first.png",
    "comfyui/examples/input/race_whitebox.mp4",
    "comfyui/prompts/race_4s.txt",
    "comfyui/workflows/api/omni2_base8_race_4s.json",
    "agent_mcp_lite/test_lite.py",
]
FLASH = [
    "comfyui/examples/input/deepsea_Picture1_platform_destroyed.png",
    "comfyui/examples/input/deepsea_Picture2_aircraft.png",
    "comfyui/prompts/deepsea.txt",
    "comfyui/workflows/api/omni2_flash3_lite_reference.json",
    "comfyui/workflows/api/omni2_flash30_lite_reference.json",
    "agent_mcp_lite/test_flash.py",
]


def build(flash=False):
    OUT.mkdir(exist_ok=True)
    name = "LynnReal-Flash-Lite-MCP" if flash else "LynnReal-Base8-Lite-MCP"
    variants = ["flash3", "flash30"] if flash else ["base8"]
    manifest = {k: v for variant in variants for k, v in weights(variant).items()}
    output = OUT / f"{name}.zip"
    with ZipFile(output, "w") as archive:

        def add(rel, data):
            entry = ZipInfo(f"{name}/{rel}", (2026, 12, 13, 0, 0, 0))
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED)

        for rel in COMMON + (FLASH if flash else BASE):
            add(rel, (ROOT / rel).read_bytes())
        add("agent_mcp_lite/default_variant.txt", (variants[0] + "\n").encode())
        add("agent_mcp_lite/weights.json", (json.dumps(manifest, indent=2) + "\n").encode())
        for dest in ("README.md", "README_zh-CN.md", "AGENTS.md"):
            src = dest
            if flash:
                src = dest.replace("README", "FLASH").replace("AGENTS", "FLASH_AGENTS")
            text = (HERE / src).read_text(encoding="utf8")
            text = re.sub(r" · \[[^\]]+\]\(release/[^\n]+", "", text)
            text = text.replace("?raw=true)", ")").replace("](FLASH", "](README")
            text = text.replace(
                "](../README",
                "](https://github.com/LynnReal-AI/LynnReal/blob/main/lynnreal-omni/README",
            )
            text = text.replace(
                "](release/deepsea_flash3_mcp_5s.mp4)",
                "](https://raw.githubusercontent.com/LynnReal-AI/LynnReal/main/lynnreal-omni/agent_mcp_lite/release/deepsea_flash3_mcp_5s.mp4)",
            )
            add("agent_mcp_lite/" + dest, text.encode())
            add(dest, text.replace("../comfyui/", "comfyui/").encode())
    with ZipFile(output) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("ZIP validation failed")
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    output.with_suffix(".zip.sha256").write_text(f"{digest}  {output.name}\n")
    print(output.name, output.stat().st_size, digest)


if __name__ == "__main__":
    build()
    build(flash=True)
