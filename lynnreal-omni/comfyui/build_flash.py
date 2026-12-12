"""Rebuild Flash downloads from the two tested native reference graphs."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo
from build_native import build, ROOT

PACK = "ComfyUI-LynnReal-Omni2-Native"
VARIANTS = ("flash3", "flash30")


def archive(name, files):
    with ZipFile(ROOT / "release" / name, "w") as z:
        for src, dst in files:
            info = ZipInfo(dst)
            info.external_attr = 0o100644 << 16
            z.writestr(info, src.read_bytes(), compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    package = []
    for variant in VARIANTS:
        build(variant, lite=True)
        f = ROOT / "workflows" / f"omni2_{variant}_lite_reference.json"
        archive(f"Omni2_{variant}_lite_workflow.zip", [(f, f.name)])
        package.append((f, "user/default/workflows/" + f.name))
    for f in sorted((ROOT / "examples/input").glob("deepsea_*.png")):
        package.append((f, "input/" + f.name))
    for f in sorted((ROOT / "custom_nodes" / PACK).glob("*.py")):
        package.append((f, f.relative_to(ROOT).as_posix()))
    archive("Omni2_Flash_ComfyUI.zip", package)
