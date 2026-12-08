"""Prepare optional, independently verified camera inserts for assembly."""

import hashlib
import json
import os
from pathlib import Path
import subprocess

from .state import read, write


def insert_bounds(record, seconds, lines):
    frames = record.get("frames")
    if (not isinstance(frames, list) or len(frames) != 2 or
            any(type(value) is not int for value in frames)):
        return False
    start, end = frames
    if not 6 <= start < end <= seconds * 24 - 6 or not 18 <= end - start <= 90:
        return False
    return isinstance(lines, list) and not any(start < line["end"] * 24 + 6
                                               and end > line["start"] * 24 - 6 for line in lines)


def coverage_candidates(plan, completed):
    """Space verified camera inserts through longer scenes and keep the master between them."""
    next_cut = {}
    elapsed = 0.
    for index, (shot, row) in enumerate(zip(plan["shots"], completed, strict=True)):
        opening = elapsed
        elapsed += shot["seconds"]
        take = row.get("adopted_take") or {}
        cue = take.get("coverage")
        scene = (shot.get("scene"), shot.get("location"))
        if (shot["seconds"] >= 4 and shot.get("cast") and
                take.get("status") == "approved" and take.get("sha256") == row["sha256"] and
                cue and insert_bounds(cue, shot["seconds"], shot.get("dialogue") or []) and
                opening + cue["frames"][0] / 24 >= next_cut.get(scene, 0)):
            next_cut[scene] = opening + cue["frames"][1] / 24 + 15
            yield index, shot, row, cue


def video_signature(path, ffprobe):
    data = subprocess.check_output([ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries",
                                    "stream=width,height,nb_frames,r_frame_rate", "-of", "json", str(path)],
                                   timeout=30)
    video = json.loads(data)["streams"][0]
    return video["width"], video["height"], int(video["nb_frames"]), video["r_frame_rate"]


def audio_signature(path, ffmpeg):
    return subprocess.check_output([ffmpeg, "-nostdin", "-v", "error", "-i", str(path), "-map", "0:a:0?",
                                    "-c:a", "copy", "-f", "hash", "-"], timeout=45)


def accepted_insert(ticket, result, original, folder, media):
    from .creation import media_hash

    movie = folder / "video.mp4"
    if (result.get("status") != "approved" or result.get("source_sha256") != ticket["source_sha256"] or
            not insert_bounds(result, ticket["seconds"], ticket["dialogue"]) or not movie.is_file() or
            result.get("sha256") != media_hash(movie)):
        return None
    measured = result.get("measurement") or {}
    if (measured.get("static_landmarks") != "confirmed" or measured.get("actor_positions") != "confirmed"
            or measured.get("distinct_view") is not True or result.get("visually_approved") is not True):
        return None
    expected = video_signature(original, media["ffprobe"])
    if (expected[2:] != (ticket["seconds"] * 24, "24/1") or video_signature(movie, media["ffprobe"]) != expected
            or audio_signature(movie, media["ffmpeg"]) != audio_signature(original, media["ffmpeg"])):
        return None
    return movie, {key: result[key] for key in
                   ("sha256", "source_sha256", "frames", "measurement", "reason", "camera_yaw_degrees",
                    "camera_method") if key in result}


def prepare_angles(cfg_path, settings, root, plan, completed):
    from .creation import media_hash

    model = settings.get("harness", {}).get("alternate_coverage")
    if not model or not model.get("program") or not plan.get("continuous_coverage"):
        return {}
    provider = Path(model["program"])
    if not provider.is_file():
        return {}
    version = media_hash(provider)
    alternate = {}
    media = settings["media"]
    for index, shot, row, cue in coverage_candidates(plan, completed):
        directory = root / f"shot{shot['number']:02d}"
        original = directory / "video.mp4"
        catalog = plan.get("story", {}).get("cast", {})
        ticket = {"source": str(original), "source_sha256": row["sha256"], "seconds": shot["seconds"],
                  "cast_count": len(shot["cast"]), "dialogue": shot.get("dialogue") or [],
                  "cast_cards": [catalog[key] for key in shot["cast"] if key in catalog],
                  "cue": cue, "action": shot["action"], "profile": model["precision_profile"],
                  "hold_opening": model.get("hold_opening", False),
                  "native_guide": model.get("native_guide", False),
                  "provider_sha256": version}
        if model.get("prefer_projected"):
            ticket["prefer_projected"] = True
        if media_hash(original) != row["sha256"]:
            raise ValueError("The approved master take changed before alternate coverage")
        digest = hashlib.sha256(json.dumps(ticket, sort_keys=True).encode()).hexdigest()[:24]
        folder = directory / "alternate-coverage" / digest
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = folder / "request.json"
        receipt = folder / "result.json"
        if not receipt.is_file():
            if (folder / "fallback.json").is_file():
                continue
            write(path, ticket)
            command = [settings["video"]["python"], str(provider), str(cfg_path), str(path), str(folder)]
            app = Path(__file__).resolve().parents[1]
            path_env = os.pathsep.join(filter(None, (str(app), os.environ.get("PYTHONPATH"))))
            try:
                with (folder / "worker.log").open("ab") as log:
                    subprocess.run(command, check=True, stdout=log, stderr=log, timeout=600, cwd=app,
                                   env={**os.environ, "PYTHONPATH": path_env})
            except (OSError, subprocess.SubprocessError) as error:
                write(folder / "fallback.json", {"status": "master", "detail": type(error).__name__})
                continue
        try:
            inserted = accepted_insert(ticket, read(receipt), original, folder, media)
        except (KeyError, OSError, ValueError, IndexError, subprocess.SubprocessError):
            inserted = None
        if inserted:
            alternate[index] = inserted
    return alternate
