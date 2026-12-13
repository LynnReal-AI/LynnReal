"""Prepare a local H3 caption from a natural-language sampling request."""

from collections import Counter
import re


H3_FIELD = re.compile(r"(?im)^\s*(?:integrated_multimodal_description|subject_definitions|"
                      r"detailed_description|retention_analysis|overall_soundscape|non_diegetic_music)\s*:")
SHOT = re.compile(r"\[Shot\s+(\d+)\]", re.I)
LABELS = {"image": "Picture", "video": "Video", "audio": "Audio"}


def rewrite(prompt, task, refs, frames, *, whitebox_audio=False):
    """Keep authored H3 captions and preserve the wording of the user's scene."""
    if H3_FIELD.search(prompt):
        return prompt

    if task in {"t2v", "ti2v"}:
        anchors = ""
        if task == "ti2v":
            anchors = ("For the target video, at 0.00 seconds into the target video, "
                       "<Picture 1> (from [Shot 1]) is fully referenced.\n")
            if len(refs) == 2:
                shots = SHOT.findall(prompt)
                last_shot = shots[-1] if shots else 1
                anchors += (f"For the target video, at {(frames-1)/24:.3f} seconds into the target video, "
                            f"<Picture 2> (from [Shot {last_shot}]) is fully referenced.\n")
        scene = prompt if SHOT.search(prompt) else f"[Shot 1] {prompt}"
        return (f"{anchors}integrated_multimodal_description:\n{scene}\n\n"
                "overall_soundscape:\nFollow the scene's specified dialogue and sounds.\n\n"
                "non_diegetic_music:\nFollow the scene's music direction, if specified.")

    counts = Counter()
    definitions, retention = [], []
    for ref in refs:
        counts[ref.media] += 1
        label = f"<{LABELS[ref.media]} {counts[ref.media]}>"
        if ref.kind in {"aligned-video", "structure"}:
            definitions.append(f"{label} gives the frame-aligned geometry and motion.")
            retention.append(f"{label}: preserve the supplied motion, framing, timing and contacts "
                             "within the requested change.")
        elif ref.kind == "audio":
            definitions.append(f"{label} supplies the referenced sound or voice.")
            retention.append(f"{label}: preserve the requested sound characteristics.")
        else:
            counts["subject"] += 1
            subject = f"<Subject {counts['subject']}>"
            role = "appearance reference" if ref.kind == "image" else "video reference"
            definitions.append(f"{subject} is the subject or scene from {label}, the {role}.")
            retention.append(f"{subject}: preserve the features specified in the request.")
    scene = prompt if SHOT.search(prompt) else f"[Shot 1] {prompt}"
    sound = "Use the audio references and the sound directions in the scene." if counts["audio"] else (
        "Follow the scene's specified dialogue and sounds.")
    music = "Follow the scene's music direction, if specified."
    if task.startswith("white-") and not whitebox_audio:
        sound = music = "N/A"
    return ("subject_definitions:\n" + "\n".join(definitions) + "\n\n"
            "summary:\nApply the requested scene and motion using the references.\n\n"
            "retention_analysis:\n" + "\n".join(retention) + "\n\n"
            f"detailed_description:\n{scene}\n\n"
            f"overall_soundscape:\n{sound}\n\nnon_diegetic_music:\n{music}")
