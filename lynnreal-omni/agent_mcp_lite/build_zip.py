"""Build a self-contained source starter from the repository checkout."""

import hashlib
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
NAME = "LynnReal-Base8-Lite-MCP"
OUT = HERE / "release"
NODES = "comfyui/custom_nodes/ComfyUI-LynnReal-Omni2-Native"
FILES = [
    "LICENSE",
    "NOTICE",
    "model/LICENSE-LBH",
    "model/prompt_rewrite.py",
    "comfyui/examples/input/race_first.png",
    "comfyui/examples/input/race_whitebox.mp4",
    "comfyui/prompts/race_4s.txt",
    "comfyui/workflows/api/omni2_base8_race_4s.json",
]
FILES += [f"{NODES}/{name}.py" for name in ("__init__", "flash", "lite", "streaming", "whitebox")]
FILES += [
    f"agent_mcp_lite/{name}"
    for name in (
        "README.md",
        "README_zh-CN.md",
        "AGENTS.md",
        "race.py",
        "engine.py",
        "install.py",
        "runner.py",
        "server.py",
        "smoke.py",
        "worker.py",
        "test_lite.py",
        "requirements.txt",
        "runtime.txt",
        "weights.json",
    )
]


def build():
    OUT.mkdir(exist_ok=True)
    output = OUT / f"{NAME}.zip"
    with ZipFile(output, "w") as archive:

        def add(rel, data):
            entry = ZipInfo(f"{NAME}/{rel}", (2026, 12, 13, 0, 0, 0))
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED)

        for rel in FILES:
            data = (ROOT / rel).read_bytes()
            if rel.startswith("agent_mcp_lite/README"):
                # Links to the downloadable archive belong on the repository page.
                text = re.sub(r" · \[[^\]]+\]\(release/[^\n]+", "", data.decode())
                text = re.sub(r"\?raw=true\)", ")", text)
                data = text.encode()
                add(Path(rel).name, data.replace(b"../comfyui/", b"comfyui/"))
            if rel == "agent_mcp_lite/AGENTS.md":
                add("AGENTS.md", data)
            add(rel, data)
    with ZipFile(output) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("ZIP validation failed")
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    output.with_suffix(".zip.sha256").write_text(f"{digest}  {output.name}\n")
    print(output, output.stat().st_size, digest)


if __name__ == "__main__":
    build()
