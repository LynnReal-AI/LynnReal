"""Build the fixed-caption condition for H3 low-level restoration."""
import argparse
from pathlib import Path
import re

# The retention sentence and defect anchors are from repair_balanced360.caption.
RETAIN = "Preserve identities, subject count, camera, timing, intended motion blur, colors and lighting."
SOFTNESS = "Resolve stable fine edges and natural textures while preserving deliberate soft focus."
DETAIL_PUMP = "Keep fine texture stable across frames, retaining natural detail and deliberate blur."
INSTRUCTIONS = {
    "denoise": DETAIL_PUMP + " Reduce visible random luminance grain and color speckle while retaining stable surface texture.",
    "deblur": SOFTNESS + " Recover contours blurred by accidental camera or focus softness.",
    "super-resolution": SOFTNESS + " Recover small edges and material detail at the output resolution.",
}
VISUAL = re.compile(r"(?ims)^\s*integrated_multimodal_description:\s*(.*?)(?=^\s*(?:overall_soundscape|non_diegetic_music):|\Z)")
MEDIA_TAG = re.compile(r"<(?:Picture|Video|Audio|Subject)\s+\d+>", re.I)


def format_caption(task, scene=""):
    instruction = INSTRUCTIONS[task]
    visual = VISUAL.search(scene)
    description = (visual.group(1) if visual else scene).strip()
    if MEDIA_TAG.search(description):
        raise ValueError("Use visible scene details in plain text for low-level restoration")
    # Accept an existing caption as scene input without duplicating the fixed text.
    for phrase in (*INSTRUCTIONS.values(), RETAIN):
        description = description.replace(phrase, "")
    description = " ".join(description.split())
    shot = re.match(r"\[Shot\s+\d+\]\s*", description, re.I)
    opening = "" if shot else "[Shot 1]"
    if re.fullmatch(r"\[Shot\s+\d+\]", description, re.I):
        opening, description = description, ""
    visual = " ".join(part for part in (opening, description, instruction, RETAIN) if part)
    return (f"integrated_multimodal_description: {visual}"
            "\n\noverall_soundscape: N/A\n\nnon_diegetic_music: N/A\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=INSTRUCTIONS)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--scene", default="")
    group.add_argument("--scene-file", type=Path)
    args = parser.parse_args()
    print(format_caption(args.task, args.scene_file.read_text() if args.scene_file else args.scene), end="")


if __name__ == "__main__":
    main()
