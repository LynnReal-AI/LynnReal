"""Render each scene in continuous audiovisual takes with authored editorial cuts."""

import hashlib
import os
from functools import partial
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from .alternate_coverage import video_signature
from .creation import (copy_cut_video, extract_last_frame, linked_opening, master_conditioning,
                       measure_geometry, media_hash, shot_caption)
from .master_sequence import cut_caption, scene_take_groups
from .production_workers import render_runs, worker_devices
from .scene_blocking import FRAME_EXIT, actions, intentional_hold
from .shot_quality import last_in_set_frame, review_sample
from .state import read, write


def scene_take_runs(plan, *, separate_wide_returns=False, separate_inserts=False, separate_cuts=False,
                    keep_prop_actions=False, prefer_action_boundaries=False):
    """Partition takes at cuts whose opening state is independently authored."""
    runs, previous = [], None
    groups = scene_take_groups(plan, separate_wide_returns=separate_wide_returns, separate_inserts=separate_inserts,
                               separate_cuts=separate_cuts, keep_prop_actions=keep_prop_actions,
                               prefer_action_boundaries=prefer_action_boundaries)
    for number, shots in enumerate(groups, 1):
        if not linked_opening(plan, shots[0], previous):
            runs.append([])
        runs[-1].append((number, shots, len(runs) - 1))
        previous = shots[-1]
    return runs


def take_references(plan, shots, scenes, cast, props, opening, *, geometry_only=False, opening_only=False):
    story = plan["story"]
    location = shots[0]["location"]
    references = []
    if opening is not None:
        references.append((opening, "is the opening frame, with the exact physical positions and object states"))
    set_role = ("sets the physical layout, material and fixed landmarks of the current location"
                if geometry_only else "sets the room landmarks, fixed surfaces and lighting for every viewpoint")
    references.append((scenes[location], set_role))
    actors = (shots[0].get("opening_cast", shots[0]["cast"]) if opening_only else
              dict.fromkeys(key for shot in shots for key in shot["cast"]))
    for key in actors:
        if key in cast:
            references.append((cast[key], f"sets the face and clothing of {story['cast'][key]['name']}"))
    for key in dict.fromkeys(key for shot in shots for key in shot.get("prop_states", shot.get("props", {}))):
        if key in props:
            references.append((props[key], f"sets the exact physical design of {story['props'][key]['name']}"))
    return references[:9]


def needs_new_view(shot, previous):
    return (shot["transition"] == "cut" and
            (shot["camera"] != previous["camera"] or set(shot["cast"]).isdisjoint(previous["cast"])))


def hold_speaking_view(shot, previous):
    """Keep an established face-and-hands view through the lines before a detail insert."""
    speakers = {line["speaker"] for line in shot.get("dialogue", ()) if not line.get("offscreen")}
    return (shot["camera"] == "detail" and previous["camera"] in {"wide", "reverse"}
            and bool(speakers) and speakers <= set(previous["cast"]))


def fixed_camera(shot):
    camera = shot.get("camera_move", "").strip().rstrip(".。")
    return re.fullmatch(r"(?:fixed(?: camera| frame| view)?|locked(?: camera| shot)?|固定(?:机位|镜头)?)"
                        r"(?:\s*[,，]\s*(?:no movement|无移动|无运动|无运镜))?", camera, re.I) is not None


def in_set_caption(caption, plan, shot, *, natural_performance=False):
    picture, separator, sound = caption.partition("\n\noverall_soundscape:")
    direction = (
        " Continue the single filmed action in the same physical location from opening to end. "
        "Keep the fixed surfaces, furniture and their colors consistent through any camera move. "
        "Keep exactly the established physical instance of each fixed furnishing and each tracked prop. "
        "Show every visible object in contact with its real environment and keep its full form intact "
        "through motion, perspective changes and natural occlusions."
    )
    state = shot.get("scene_blocking")
    if state:
        visible = set(shot.get("opening_cast", shot["cast"]))
        hidden = [f"{plan['story']['cast'][actor]['name']} at {where['station']}"
                  for actor, where in state["before"].items() if actor not in visible]
        if hidden:
            direction += (f" The residents outside the planned framing are {', '.join(hidden)}. "
                          "They stay in the set. Any view that shows one of those occupied stations shows its "
                          "resident there, unless the scripted action moves that person.")
        if natural_performance and visible:
            acted = " ".join(actions(shot)).casefold()
            moving = {event["actor"] for event in state["events"]}
            speaking = {line["speaker"] for line in (shot.get("dialogue") or ())}
            observers = [plan["story"]["cast"][actor]["name"] for actor in state["before"]
                         if actor in visible - moving - speaking
                         and plan["story"]["cast"][actor]["name"].casefold() not in acted]
            for index, name in enumerate(observers):
                start = shot["seconds"] * (.20 + .28 * index / max(1, len(observers) - 1))
                stop = min(shot["seconds"], start + .85)
                direction += (f" From {start:.2f} to {stop:.2f} seconds, {name} naturally breathes, briefly turns "
                              "their head to follow the action, and settles back at their established station. "
                              "Keep the gesture readable at ordinary speed.")
    return picture + direction + separator + sound


def master_coverage_shot(shot, previous):
    """Continue a rejected linked view in a verified view of the whole acting area."""
    prior = previous.get("scene_blocking") if previous is not None else None
    current = shot.get("scene_blocking")
    if not (prior and current and prior["full_view"] and current["fixed_set"]
            and prior["after"] == current["before"] and previous["camera"] == "wide"):
        return None
    residents = list(current["before"])
    # The actual close of the master contains every opening resident.
    if not set(residents) <= set(previous["cast"]):
        return None
    framing = "Keep the exact wide camera of the supplied opening and cover the complete acting area."
    visual = shot.get("sampling_visual")
    return {**shot, "camera": "wide", "framing": framing, "camera_move": "fixed camera",
            "opening_cast": residents, "cast": list(dict.fromkeys([*shot["cast"], *residents])),
            "scene_blocking": {**current, "full_view": True},
            **({"sampling_visual": {**visual, "framing": framing, "camera_move": "fixed camera"}} if visual else {})}


def alternate_action_view(shot, master):
    """Keep a readable action insert on the alternate camera when it shows the shared acting area."""
    framing = ("An oblique view of the same acting area from the translated camera guide. "
               "Give the acting hands and the story prop visual priority, with the residents at their stations.")
    view = {**master, "camera": "reverse", "framing": framing, "camera_move": "fixed camera"}
    if visual := shot.get("sampling_visual"):
        view["sampling_visual"] = {**visual, "framing": framing, "camera_move": "fixed camera"}
    return view


def registered_opening(decision, *, require_distinct=False):
    geometry = decision.get("camera_geometry", {})
    return (decision.get("approved") and geometry.get("landmarks") == "confirmed"
            and geometry.get("actor_stations") != "drift"
            and (not require_distinct or geometry.get("distinct_view") is True))


def master_crop(media, folder, clip, quality):
    """Reframe a reviewed performance without changing its action, timing or sound."""
    if not quality.get("approved") or not (coverage := quality.get("coverage")):
        return clip
    width, height, frames, _ = video_signature(clip, media["ffprobe"])
    if coverage["frames"] != [0, frames]:
        return clip
    fraction, x, y = coverage["crop"]
    crop = f"crop=trunc(iw*{fraction}/2)*2:trunc(ih*{fraction}/2)*2:trunc(iw*{x}/2)*2:trunc(ih*{y}/2)*2"
    output = folder / "coverage.mp4"
    if not output.is_file():
        with TemporaryDirectory(dir=folder, prefix=".coverage-") as temp:
            target = Path(temp) / output.name
            subprocess.run([
                media["ffmpeg"], "-nostdin", "-v", "error", "-threads", "1", "-i", str(clip),
                "-map", "0:v:0", "-map", "0:a:0", "-filter_threads", "1",
                "-vf", f"{crop},scale={width}:{height}:flags=bicubic,setsar=1", "-c:v", "libx264",
                "-preset", "veryfast", "-crf", "15", "-threads", "2", "-c:a", "copy", str(target),
            ], check=True, timeout=90, capture_output=True)
            if video_signature(target, media["ffprobe"]) != (width, height, frames, "24/1"):
                raise ValueError("The crop changed the timeline")
            target.replace(output)
    return output


def fixed_prop_changes(shot):
    """Use two keyframes when a stationary, silent shot changes a visible prop."""
    if shot.get("dialogue") or not fixed_camera(shot):
        return {}
    return {key: states for key, states in shot.get("prop_states", {}).items()
            if states["start"] != states["end"]}


def preceding_wide_view(plan, shot, root, *, require_common_cast=False):
    current = shot
    actors = set(shot.get("opening_cast", shot["cast"]))
    for prior in reversed(plan["shots"][:shot["number"] - 1]):
        if not linked_opening(plan, current, prior):
            break
        if prior.get("camera") == "wide":
            reference = root / f"shot{prior['number']:02d}" / "storyboard.png"
            people = prior.get("opening_cast", prior["cast"])
            if reference.is_file() and (not require_common_cast or not actors or actors.intersection(people)):
                return reference, prior
        current = prior
    return None


def carried_prop_changes(previous, first):
    incoming = first.get("prop_states", {})
    return {key: incoming[key] for key, pair in previous.get("prop_states", {}).items()
            if pair["start"] != pair["end"] and incoming.get(key, {}).get("start") == pair["end"]}


def insert_prop_reference(plan, previous, first, closing, target):
    """Carry the result of a prop insert separately from the new wide composition."""
    from PIL import Image

    carried = carried_prop_changes(previous, first)
    if previous["camera"] != "detail" or len(carried) != 1:
        return None
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not target.is_file():
        with TemporaryDirectory(dir=target.parent, prefix=".prop-state-") as temp, Image.open(closing) as image:
            width, height = image.size
            # A detail shot frames the intended object near the center.
            crop = image.crop((round(width * .22), round(height * .10), round(width * .78), round(height * .90)))
            pending = Path(temp) / target.name
            crop.save(pending)
            pending.replace(target)
    key, = carried
    name = plan["story"]["props"][key]["name"]
    return target, (f"shows the current physical state of {name} at the end of the detail shot. "
                    "Transfer that condition into the new wide view at the established scale and position")


def native_cut_times(ffmpeg, source):
    """Locate hard cuts on the native frame grid, independently of the caption."""
    output = subprocess.check_output([
        ffmpeg, "-nostdin", "-v", "error", "-threads", "1", "-i", str(source), "-an",
        "-filter_threads", "1", "-vf", "scale=320:180,scdet=t=8,metadata=mode=print:key=lavfi.scd.time:file=-",
        "-f", "null", "-",
    ], text=True, timeout=45)
    return [round(float(line.split("=", 1)[1]) * 24) for line in output.splitlines()
            if line.startswith("lavfi.scd.time=")]


def review_windows(shots, take):
    """Locate review panels in the actual camera shot when cuts are measurable."""
    expected = take["planned_cut_frames"]
    actual = take["measured_cut_frames"]
    if len(shots) == 1 and not expected and not actual:
        shot, = shots
        return {shot["number"]: (0, shot["seconds"] * 24)}
    spans = {}
    if not expected or len(expected) != len(actual) or any(
            abs(a - b) > 36 for a, b in zip(expected, actual, strict=True)):
        return spans
    end = sum(shot["seconds"] * 24 for shot in shots)
    anchors = [(0, 0), *zip(expected, actual, strict=True), (end, end)]
    boundaries = {a: b for a, b in anchors}
    offset = 0
    for shot in shots:
        following = offset + shot["seconds"] * 24
        if offset in boundaries and following in boundaries:
            start, stop = boundaries[offset], boundaries[following]
            if stop - start >= 48:
                spans[shot["number"]] = (start, stop)
        offset = following
    return spans


def grouped_review_scope(shots):
    elapsed = 0
    beats = []
    for shot in shots:
        stop = elapsed + shot["seconds"]
        beats.append({
            **{key: shot[key] for key in ("number", "camera", "framing", "cast", "transition", "action",
                                         "start_state", "end_state", "prop_states") if key in shot},
            "start": elapsed, "end": stop,
            "motion": [{**step, "start": elapsed + step["start"], "end": elapsed + step["end"]}
                       for step in shot["motion"]],
        })
        elapsed = stop
    return {**shots[0], "seconds": elapsed, "end_state": shots[-1]["end_state"],
            "cast": list(dict.fromkeys(key for shot in shots for key in shot["cast"])),
            "motion": [step for beat in beats for step in beat["motion"]], "window_beats": beats}


def fixed_exposure_views(shots):
    from .seam_exposure import color_change

    views, offset = [], 0
    for shot in shots:
        stop = offset + shot["seconds"] * 24
        steady = fixed_camera(shot) and not color_change(shot, shot)
        if views and shot["transition"] != "cut":
            views[-1]["end"] = stop
            views[-1]["steady"] &= steady
        else:
            views.append({"start": offset, "end": stop, "steady": steady})
        offset = stop
    return views


def wide_exit_frame(ffmpeg, plan, directory, rows, shot_number, output):
    """Recover the last frame of the actual wide view before an insert."""
    take = next((row["take"] for row in reversed(rows) if shot_number in row["take"]["shots"]), None)
    if take is None:
        return None
    shots = [plan["shots"][number - 1] for number in take["shots"]]
    window = review_windows(shots, take).get(shot_number)
    if window is None:
        return None
    if not output.is_file():
        clip = directory / f"shot{take['number']:02d}" / "video.mp4"
        try:
            extract_last_frame(ffmpeg, clip, output, window[1] / 24)
        except (OSError, ValueError, subprocess.SubprocessError):
            return None
    return output


def station_witness(ffmpeg, plan, first, root, takes, rows, target):
    """Find an earlier visible checkpoint with the same people at the same stations."""
    required = first["scene_blocking"]["before"]
    cast = set(first["opening_cast"])
    if not cast or not cast <= required.keys() or first["camera"] == "detail":
        return None
    expected = {key: required[key] for key in cast}
    later = first
    for previous in reversed(plan["shots"][:first["number"] - 1]):
        if not linked_opening(plan, later, previous):
            break
        later = previous
        state = previous.get("scene_blocking")
        if not state or previous["camera"] == "detail" or set(previous["cast"]) != cast:
            continue
        if {key: state["after"].get(key) for key in cast} == expected:
            if witness := wide_exit_frame(ffmpeg, plan, takes, rows, previous["number"], target):
                return witness
        if (set(previous["opening_cast"]) == cast
                and {key: state["before"].get(key) for key in cast} == expected):
            witness = root / f"shot{previous['number']:02d}" / "storyboard.png"
            if witness.is_file():
                return witness
    return None


def resident_witness(plan, first, root):
    """Use a previous established wide view when all resident stations still agree."""
    current = first["scene_blocking"]["before"]
    right = first
    for earlier in reversed(plan["shots"][:first["number"] - 1]):
        if not linked_opening(plan, right, earlier):
            break
        right = earlier
        state = earlier.get("scene_blocking")
        if (state and state["full_view"] and set(earlier["opening_cast"]) == current.keys()
                and {key: value["station"] for key, value in state["before"].items()}
                == {key: value["station"] for key, value in current.items()}):
            image = root / f"shot{earlier['number']:02d}" / "storyboard.png"
            if image.is_file():
                return image
    return None


def wide_return_evidence(ffmpeg, root, plan, takes, checkpoint):
    """Use registered wide frames to detect an established station becoming empty."""
    from .geometry_review import decoded_frames, registered_occupancy
    from .person_geometry import person_boxes, person_detector

    views = {}
    for take in takes:
        shots = [plan["shots"][number - 1] for number in take["shots"]]
        for number, span in review_windows(shots, take).items():
            views[number] = take["number"], span

    results = {}
    detector = None
    shots = plan["shots"]
    for earlier, insert, returned in zip(shots, shots[1:], shots[2:]):
        if earlier["camera"] != "wide" or insert["camera"] not in {"detail", "reaction"} or returned["camera"] != "wide":
            continue
        if not (linked_opening(plan, insert, earlier) and linked_opening(plan, returned, insert)
                and earlier["number"] in views and returned["number"] in views):
            continue
        before_take, (wide_start, stop) = views[earlier["number"]]
        return_take, (start, _) = views[returned["number"]]
        initial_wide = wide_start + 6
        last_wide = stop - 3
        checks = [start + 6, start + 18]
        before_source = root / f"shot{before_take:02d}" / "video.mp4"
        return_source = root / f"shot{return_take:02d}" / "video.mp4"
        if before_take == return_take:
            frames = decoded_frames(ffmpeg, return_source, [initial_wide, last_wide, *checks])
            before_frames = frames
        else:
            before_frames = decoded_frames(ffmpeg, before_source, [initial_wide, last_wide])
            frames = decoded_frames(ffmpeg, return_source, checks)
        if detector is None:
            detector = person_detector(checkpoint)
        initial_boxes, last_boxes, *after_boxes = person_boxes(
            [before_frames[initial_wide], before_frames[last_wide], *(frames[index] for index in checks)],
            checkpoint, detector=detector)
        measurements, initial_view_measurements = [], []
        for index, boxes in zip(checks, after_boxes, strict=True):
            ending = registered_occupancy(before_frames[last_wide], frames[index], last_boxes, boxes)
            measurements.append({"frame": index, **ending})
            beginning = registered_occupancy(before_frames[initial_wide], frames[index], initial_boxes, boxes)
            initial_view_measurements.append({"frame": index, **beginning})
        results[str(returned["number"])] = {"reference_frame": last_wide, "reference_take": before_take, "take": return_take,
                                             "return_frames": measurements, "initial_wide_frame": initial_wide,
                                             "return_to_initial_view": initial_view_measurements}
    return results


def take_slices(media, root, source, shots, source_sha):
    """Keep frame-exact editorial views for review and individual-shot retakes."""
    start = 0
    result = []
    for shot in shots:
        directory = root / f"shot{shot['number']:02d}"
        directory.mkdir(mode=0o700, exist_ok=True)
        video = directory / "video.mp4"
        first_frame = directory / "storyboard.png"
        duration = shot["seconds"]
        receipt = directory / "native-source.json"
        requested = {"source_sha256": source_sha, "start": start, "seconds": duration}
        if receipt.is_file():
            saved = read(receipt)
            if (not video.is_file() or not first_frame.is_file()
                    or any(saved.get(key) != value for key, value in requested.items())
                    or media_hash(video) != saved["sha256"] or media_hash(first_frame) != saved["opening_sha256"]):
                raise ValueError("The scene take review slice differs from its receipt")
        else:
            with TemporaryDirectory(dir=directory, prefix=".slice-") as temp:
                candidate, opening = Path(temp) / "video.mp4", Path(temp) / "storyboard.png"
                subprocess.run([
                    media["ffmpeg"], "-nostdin", "-v", "error", "-threads", "1", "-ss", str(start),
                    "-i", str(source), "-t", str(duration), "-map", "0:v:0", "-map", "0:a:0",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "15", "-threads", "2",
                    "-c:a", "aac", "-b:a", "192k", str(candidate),
                ], check=True, timeout=90, capture_output=True)
                subprocess.run([
                    media["ffmpeg"], "-nostdin", "-v", "error", "-threads", "1",
                    "-i", str(candidate), "-frames:v", "1", "-threads", "1", str(opening),
                ], check=True, timeout=35, capture_output=True)
                saved = {**requested, "sha256": media_hash(candidate), "opening_sha256": media_hash(opening)}
                candidate.replace(video)
                opening.replace(first_frame)
                write(receipt, saved)
        result.append({"number": shot["number"], "sha256": saved["sha256"], "opening_source": "native_take"})
        start += duration
    return result


def assemble_takes(media, folder, takes, output, *, exposure_grades=None):
    from .seam_exposure import exposure_filter

    conform_color = exposure_grades is not None
    with TemporaryDirectory(dir=folder, prefix=".assembly-") as temp:
        pending = Path(temp) / "video.mp4"
        if conform_color or not copy_cut_video(media, folder, takes, pending):
            command = [media["ffmpeg"], "-nostdin", "-v", "error", "-filter_complex_threads", "1"]
            filters, order = [], []
            for index, shot in enumerate(takes):
                command.extend(("-threads", "1", "-i", str(folder / f"shot{shot['number']:02d}" /
                                                          shot.get("edited_file", "video.mp4"))))
                if conform_color:
                    filters.append(f"[{index}:v]setpts=PTS-STARTPTS,"
                                   f"scale=in_color_matrix=auto:out_color_matrix=bt709:out_range=tv,"
                                   f"format=yuv420p[normalized{index}]")
                    filters.extend(exposure_filter(exposure_grades.get(shot["number"], {}), 24 * shot["seconds"],
                                                   f"[normalized{index}]", f"[v{index}]"))
                else:
                    filters.append(f"[{index}:v]setpts=PTS-STARTPTS[v{index}]")
                filters.append(f"[{index}:a]apad,atrim=duration={shot['seconds']},asetpts=N/SR/TB[a{index}]")
                order.append(f"[v{index}][a{index}]")
            filters.append("".join(order) + f"concat=n={len(takes)}:v=1:a=1[film][audio]")
            color_tags = (["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                           "-color_range", "tv"] if conform_color else [])
            subprocess.run([
                *command, "-filter_complex", ";".join(filters), "-map", "[film]", "-map", "[audio]",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-threads", "4",
                "-r", "24", "-fps_mode", "cfr", "-c:a", "aac", "-b:a", "192k",
                *color_tags, "-movflags", "+faststart", str(pending),
            ], check=True, timeout=180, capture_output=True)
        pending.replace(output)


def carry_scene_take(take_folder, source_job, index, shots, linked):
    donor = source_job / "native-takes" / take_folder.name
    receipt = read(donor / "take.json")
    if (receipt["number"] != index or receipt["shots"] != [shot["number"] for shot in shots]
            or receipt["linked_to_previous"] != linked or media_hash(donor / "video.mp4") != receipt["sha256"]):
        raise ValueError("The preserved scene take differs from the requested editorial block")
    payload = read(donor / "input.json")
    take_folder.mkdir(mode=0o700, exist_ok=True)
    names = ["video.mp4", "metrics.json", "input.json", "take.json", "closing.png"]
    names.extend(row["name"] for row in payload["references"])
    for name in names:
        original = donor / name
        target = take_folder / name
        if not target.exists():
            os.link(original, target)
        elif not os.path.samefile(original, target):
            raise ValueError("The resumed scene take has a different frozen input")
    return take_folder / "video.mp4"


def prepare_static_set(folder, reference, opening, detector, python, actors, device):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    report_path = folder / "set-plate.json"
    plate = folder / "set-plate.png"
    mask = folder / "set-mask.png"
    stamp = {"set_sha256": media_hash(reference), "opening_sha256": media_hash(opening), "cast": actors,
             "detector": str(detector)}
    if report_path.is_file():
        receipt = read(report_path)
        if receipt["input"] != stamp:
            raise ValueError("The fixed set reference changed during this take")
        if receipt["status"] == "confirmed":
            return {"plate": plate.name, "mask": mask.name, "strength": .7}
        return None
    with TemporaryDirectory(dir=folder, prefix=".set-plate-") as temp:
        stage = Path(temp)
        path, matte, evidence = stage / plate.name, stage / mask.name, stage / "result.json"
        env = None if device is None else {**os.environ, "CUDA_VISIBLE_DEVICES": device}
        try:
            subprocess.run([python, "-m", "drama.set_texture", str(reference), str(opening), str(path),
                            str(evidence), str(detector), str(actors), "--static-mask", str(matte)],
                           cwd=Path(__file__).resolve().parents[1], env=env, timeout=60,
                           check=True, capture_output=True)
            result = read(evidence)
        except (OSError, subprocess.SubprocessError) as error:
            result = {"status": "unverified", "reason": type(error).__name__}
        if result["status"] == "confirmed":
            path.replace(plate)
            matte.replace(mask)
        write(report_path, {"input": stamp, **result})
    return {"plate": plate.name, "mask": mask.name, "strength": .7} if result["status"] == "confirmed" else None


def sample_checked_wide(sample, folder, seconds, caption, seed, *, ffmpeg, detector, python, actor_count,
                        **options):
    """Allow one bounded retake for repeatable drift across multiple sampled frames."""
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    verdict = folder / "motion-continuity.json"
    output = folder / "video.mp4"
    if verdict.is_file() and output.is_file() and media_hash(output) == read(verdict)["sha256"]:
        return output

    def candidate(label, text, candidate_seed):
        work = folder / label
        work.mkdir(mode=0o700, exist_ok=True)
        for name in ("plate", "mask"):
            if anchor := options.get("set_anchor"):
                source = folder / anchor[name]
                target = work / source.name
                if not target.exists():
                    os.link(source, target)
        clip = sample(work, seconds, text, candidate_seed, **options)
        evidence = work / "stations.json"
        if not evidence.is_file():
            device = options.get("device")
            env = None if device is None else {**os.environ, "CUDA_VISIBLE_DEVICES": device}
            try:
                subprocess.run([python, "-m", "drama.native_continuity", ffmpeg, str(clip), str(detector),
                                str(seconds * 24), str(actor_count), str(evidence)],
                               cwd=Path(__file__).resolve().parents[1], env=env, timeout=75,
                               check=True, capture_output=True)
            except (OSError, subprocess.SubprocessError) as error:
                write(evidence, {"status": "unverified", "reason": type(error).__name__})
        return work, read(evidence)

    source, first = candidate("first-take", caption, seed)
    observations = {"first": first}
    if first["status"] == "drift":
        cue = (" Keep the fixed camera and the established architecture throughout. Keep every performer "
               "at the same physical station and visible in the wide composition during the entire take. "
               "Only the specific scripted body gestures and prop interactions move.")
        text, separator, sound = caption.partition("\n\noverall_soundscape:")
        correction = text + cue + separator + sound
        try:
            revised, second = candidate("continuity-retake", correction, (seed + 19471) % 2**32)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            observations["retake"] = {"status": "unverified", "reason": type(error).__name__}
        else:
            observations["retake"] = second
            if second["status"] == "confirmed":
                source = revised

    # The take and its exact inputs can be reused after a restart or a later edit.
    run_input = read(source / "input.json")
    names = ["input.json", "video.mp4", "metrics.json", *(row["name"] for row in run_input["references"])]
    with TemporaryDirectory(dir=folder, prefix=".approved-take-") as stage:
        for name in names:
            target = folder / name
            path = Path(stage) / name
            os.link(source / name, path)
            path.replace(target)
    write(verdict, {"sha256": media_hash(output), "selected": source.name, **observations})
    return output


def render_native_production(settings, root, request, plan, assets, scene_images, cast_images, prop_images,
                             sample, report, prepare_opening, *, prepare_ending=None, prepare_speech=None, carryovers=None,
                             allow_parallel=False, review_take=None):
    media = settings["media"]
    harness = settings.get("harness", {})
    reference_edge = harness.get("native_reference_edge")
    version = request.get("production_version", 0)
    scoped = version >= 6
    framed_openings = version >= 7
    freeze_opening_state = version == 22
    review_detector = harness.get("alternate_coverage", {}).get("person_detector")
    surface_detector = harness.get("set_person_detector")
    if scoped and surface_detector is None:
        surface_detector = review_detector
    checked_openings = harness.get("native_checked_openings", reference_edge is not None or framed_openings)
    directory = root / "native-takes"
    directory.mkdir(mode=0o700, exist_ok=True)
    directed_cuts = version >= 12
    qualified_motion = version >= 31
    witnessed_cuts = version >= 32
    authored_cameras = version >= 33
    runs = scene_take_runs(plan, separate_wide_returns=version == 8 or version >= 27,
                           separate_inserts=9 <= version < 12,
                           separate_cuts=directed_cuts, keep_prop_actions=version >= 20,
                           prefer_action_boundaries=version >= 21)
    devices = (worker_devices(settings["video"], harness, len(runs))
               if allow_parallel and harness.get("native_parallel_scenes") and not carryovers else [])
    if len(devices) > 1:
        runs.sort(key=lambda run: -sum(shot["seconds"] for _, shots, _ in run for shot in shots))

    def render_run(run, device):
        rows = []
        first_views = {}
        registered_views = []
        previous, opening, previous_view = None, None, None
        previous_distinct = False
        for index, shots, scope in run:
            first = shots[0]
            camera = first["camera"]
            opening_cast = first.get("opening_cast", first["cast"])
            blocking = first.get("scene_blocking")
            later_arrivals = bool(set(first["cast"]) - set(opening_cast))
            if blocking:
                # Entering a close-up is different from entering the room, but may still need a likeness card.
                later_arrivals = any(event["change"] == "enter" for event in blocking["events"]) or (
                    later_arrivals and first["camera"] == "detail" and not opening_cast)
            empty_cutaway = version >= 29 and all(not shot["cast"] for shot in shots)
            leads_from_prior = linked_opening(plan, first, previous)
            changed_props = carried_prop_changes(previous, first) if leads_from_prior else {}
            if not leads_from_prior:
                first_views.clear()
                registered_views.clear()
            alternate_views = ()
            if version >= 25:
                views = first_views.values() if version >= 27 else registered_views
                alternate_views = (*views, (scene_images[first["location"]], 0))
            start = opening if leads_from_prior and not empty_cutaway else None
            scoped_caption = scoped and not any(shot.get("dialogue") for shot in shots)
            view_handoff = (not empty_cutaway and scoped_caption and leads_from_prior and first["transition"] == "cut"
                            and set(previous["cast"]).isdisjoint(first["cast"]))
            expected_cut = authored_cameras and leads_from_prior and first["transition"] == "cut"
            speaking_view = version >= 11 and leads_from_prior and not expected_cut and hold_speaking_view(first, previous)
            reframe = (framed_openings and leads_from_prior and not speaking_view and not empty_cutaway
                       and (needs_new_view(first, previous) or (directed_cuts and first["transition"] == "cut")))
            if reframe and not checked_openings:
                view_handoff = scoped_caption
                if not view_handoff:
                    start = None
            seconds = sum(shot["seconds"] for shot in shots)
            joint_action = version >= 20 and len(shots) > 1
            final = shots[-1]
            closing_camera_move = (version >= 23 and final["number"] == plan["shots"][-1]["number"]
                                   and final["transition"] == "match" and bool(final.get("camera_move")))
            take_folder = directory / f"shot{index:02d}"
            ending = speech = dialogue_window = None
            preceding = opening
            motion_shot, coverage, opening_unverified = first, None, False
            camera_cut, camera_opening, camera_yaw, camera_verified = False, None, None, False
            decision = {}
            if carryovers:
                report("motion", first.get("scene"))
                clip = carry_scene_take(take_folder, carryovers[bool(scope)], index, shots, leads_from_prior)
            else:
                seed = (request["seed"] + first["number"] - 1) % 2**32
                inherited_master = (master_coverage_shot(first, previous_view)
                                    if witnessed_cuts and reframe and len(shots) == 1 else None)
                same_master = bool(inherited_master and camera == "wide" and first.get("reuse_wide_camera")
                                   and previous["camera"] != "wide")
                if same_master and not expected_cut:
                    # The editorial crop never advanced a different physical take.
                    reframe, view_handoff = False, False
                    motion_shot = inherited_master
                leaving_insert = (version >= 10 and reframe and previous["camera"] in {"detail", "reaction"}
                                  and first["camera"] in {"wide", "reverse"})
                wide_reference, wide_cast_count = None, None
                wide_role = ("sets the actual wide camera, fixed landmark positions, surface materials "
                             "and lighting on returning from the insert")
                if start is not None and not reframe and not same_master and surface_detector and not changed_props:
                    take_folder.mkdir(mode=0o700, exist_ok=True)
                    texture_view, texture_cast = first_views.get(previous["camera"], (None, None))
                    start = master_conditioning(plan["shots"], first, root, opening, take_folder / "conditioning-opening",
                                                surface_detector, settings["video"]["python"], len(previous["cast"]),
                                                device=device, anchor=texture_view, anchor_cast=texture_cast,
                                                alternate_views=alternate_views)
                opening_authored = checked_openings and (not leads_from_prior or reframe or empty_cutaway)
                retained_references = None
                if opening_authored:
                    angle_shot = first
                    angle_reference = start if reframe else None
                    station_count = None
                    object_insert = (version >= 14 and first["camera"] == "detail" and
                                     first.get("props") and not first.get("dialogue"))
                    people_cards = {} if object_insert and leads_from_prior else cast_images
                    context = take_references(plan, [first], scene_images, people_cards, prop_images, None,
                                              geometry_only=framed_openings,
                                              opening_only=freeze_opening_state or version >= 28 and later_arrivals)
                    if changed_props and previous["camera"] == "detail":
                        obsolete_designs = {prop_images[key] for key in changed_props if key in prop_images}
                        context = [(path, role) for path, role in context if path not in obsolete_designs]
                    if reframe:
                        match_wide = (version >= 9 and first["camera"] == "wide" and previous["camera"] in {"detail", "reaction"}
                                      and first.get("reuse_wide_camera", version < 14))
                        earlier_wide = preceding_wide_view(plan, first, root) if version == 8 or match_wide else None
                        if earlier_wide is not None:
                            wide_reference, earlier_shot = earlier_wide
                            wide_cast_count = len(earlier_shot.get("opening_cast", earlier_shot["cast"]))
                            if version >= 10 and not wide_cast_count and not first.get("reuse_wide_camera"):
                                wide_reference = None
                        if wide_reference is not None and version == 8:
                            context.insert(1, (wide_reference, "match the earlier wide view's single physical set, "
                                                    "landmark count, layout and lighting from the new camera"))
                        elif wide_reference is not None and not changed_props:
                            if blocking:
                                context = [*context, (wide_reference, wide_role + ". Use its camera and architecture only")]
                            else:
                                context[0] = (wide_reference, wide_role)
                        elif directed_cuts and leaving_insert and wide_reference is None:
                            previous_wide = preceding_wide_view(plan, first, root, require_common_cast=version >= 14)
                            if previous_wide is not None:
                                wide_opening, wide_shot = previous_wide
                                angle_reference = wide_opening
                                world_view = (wide_opening, "shows the same set and the established stations of its "
                                              "people from the earlier angle. View that layout from the planned camera")
                                if not changed_props:
                                    if blocking:
                                        context = [*context, world_view]
                                    else:
                                        context[0] = world_view
                                if (version >= 17 and previous["camera"] == "detail" and previous.get("prop_states")
                                        and opening_cast and set(opening_cast) == set(wide_shot["cast"])):
                                    take_folder.mkdir(mode=0o700, exist_ok=True)
                                    checkpoint = take_folder / "before-prop-insert.png"
                                    if not checkpoint.is_file():
                                        extract_last_frame(media["ffmpeg"], wide_opening.with_name("video.mp4"),
                                                           checkpoint, wide_shot["seconds"])
                                    angle_reference = checkpoint
                                    station_count = len(opening_cast)
                        if not leaving_insert and (not blocking or previous["camera"] != "detail"):
                            prior_state = ("shows only the latest physical state of the actors and story object after the insert"
                                           if wide_reference is not None and version >= 9 else
                                           "sets the preceding physical state and positions for the new view")
                            context = [*context[:8], (start, prior_state)]
                        elif version >= 15:
                            prop_reference = insert_prop_reference(plan, previous, first, start,
                                                                   take_folder / "prop-at-cut.png")
                            if prop_reference is not None:
                                context = [*context[:8], prop_reference]
                    opening_folder = take_folder / "opening"
                    registered_view = wide_reference if version >= 10 else None
                    opening_options = ({"angle_reference": angle_reference}
                                       if version >= 13 and registered_view is None and angle_reference is not None else {})
                    if (version >= 27 and registered_view is not None and opening_cast
                            and set(opening_cast) == set(earlier_shot["cast"])
                            and set(previous["cast"]) <= set(opening_cast)):
                        take_folder.mkdir(mode=0o700, exist_ok=True)
                        checkpoint = wide_exit_frame(media["ffmpeg"], plan, directory, rows, earlier_shot["number"],
                                                     take_folder / "before-prop-insert.png")
                        if checkpoint is not None:
                            opening_options["angle_reference"] = checkpoint
                            station_count = len(opening_cast)
                    if (version >= 17 and opening_options and angle_reference == opening and opening_cast
                            and camera != "detail" and set(opening_cast) == set(previous["cast"])):
                        station_count = len(opening_cast)
                    if blocking and reframe and registered_view is None and previous.get("scene_blocking"):
                        previous_state = previous["scene_blocking"]["after"]
                        keep = set(opening_cast) == set(previous["cast"]) and set(opening_cast) <= previous_state.keys()
                        if keep and camera != "detail" and previous["camera"] != "detail":
                            opening_options.update(angle_reference=opening, stationary_cast_count=len(opening_cast))
                    if opening_options and station_count is not None:
                        opening_options["stationary_cast_count"] = station_count
                    if blocking and reframe and registered_view is None and "stationary_cast_count" not in opening_options:
                        take_folder.mkdir(mode=0o700, exist_ok=True)
                        witness = station_witness(media["ffmpeg"], plan, first, root, directory, rows,
                                                  take_folder / "station-witness.png")
                        if witness is not None:
                            opening_options.update(angle_reference=witness, stationary_cast_count=len(opening_cast))
                    if joint_action:
                        opening_options["joint_action"] = True
                    distinct_required = expected_cut and reframe and registered_view is None
                    if distinct_required:
                        from .camera_guide import prepare_camera_guide

                        action_view = (alternate_action_view(first, inherited_master)
                                       if inherited_master is not None and camera == "detail" else first)
                        guide_framing = {**first, "camera": action_view["camera"]} if version >= 34 else first
                        guide = prepare_camera_guide(take_folder / "camera-guide", opening,
                                                     harness.get("alternate_coverage", {}),
                                                     settings["video"].get("python"), device, guide_framing)
                        opening_options.update(require_distinct=True, angle_reference=opening)
                        if guide is not None:
                            opening_options["camera_guide"] = guide
                            context.insert(0, (guide, "shows the translated camera and the projected positions "
                                               "of the same people and set"))
                            if action_view is not first:
                                angle_shot = action_view
                                appearance = take_references(plan, [angle_shot], scene_images, cast_images,
                                                             prop_images, None, geometry_only=True, opening_only=True)[1:]
                                context = [context[0], *appearance, *context[1:]]
                    if blocking:
                        context = list(dict.fromkeys(context))[:9]
                    approved = prepare_opening(opening_folder, angle_shot, context, seed, device,
                                               registered_view=registered_view, **opening_options)
                    verdict = opening_folder / "opening-review.json"
                    decision = read(verdict) if verdict.is_file() else {}
                    verified = (registered_opening(decision, require_distinct=distinct_required) if witnessed_cuts and reframe
                                else decision.get("approved", not decision))
                    if witnessed_cuts and reframe and not verified and inherited_master:
                        motion_shot = inherited_master
                        if not authored_cameras and camera in {"detail", "reaction"}:
                            coverage = {key: first[key] for key in ("camera", "framing", "cut_reason") if key in first}
                        start, view_handoff, opening_authored, reframe = opening, False, False, False
                    elif framed_openings and not verified:
                        opening_unverified = witnessed_cuts
                        view_handoff = reframe and scoped_caption and not leaving_insert
                        start = opening if view_handoff else None
                        if version >= 16 and leaving_insert:
                            retained_references = context
                        if version >= 17 and decision.get("geometry_failed") and not leaving_insert:
                            start, view_handoff, opening_authored = opening, False, False
                            if version >= 19:
                                reframe = False
                        if version >= 29 and decision.get("physical_state_visible") is False:
                            start, view_handoff, retained_references = None, False, None
                    else:
                        start = approved
                        motion_shot = angle_shot
                        view_handoff = False
                        camera_cut = bool(expected_cut and reframe and verified and
                                          (distinct_required or previous_distinct and registered_view is not None))
                        camera_verified = bool(distinct_required and verified)
                        if camera_cut:
                            camera_opening = approved
                            camera_yaw = decision.get("camera_geometry", {}).get("angle_degrees")
                        texture_view, texture_cast = (wide_reference, wide_cast_count)
                        if version >= 17:
                            texture_view, texture_cast = first_views.setdefault(
                                camera, (wide_reference, wide_cast_count) if wide_reference is not None
                                else (approved, len(opening_cast)))
                        if (version >= 9 and surface_detector and not changed_props and
                                ((texture_view is not None and texture_view != start) or alternate_views)):
                            start = master_conditioning(plan["shots"], first, root, start,
                                                        take_folder / "conditioning-opening", surface_detector,
                                                        settings["video"]["python"], len(opening_cast), device=device,
                                                        anchor=texture_view, anchor_cast=texture_cast,
                                                        alternate_views=alternate_views)
                        if 25 <= version < 27:
                            registered_views.append((approved, len(opening_cast)))
                report("motion", first.get("scene"))
                pin_start = start is not None and not view_handoff
                needs_cast_references = (freeze_opening_state or version >= 28) and later_arrivals
                sample_options = {}
                if (not qualified_motion and blocking and blocking["fixed_set"] and not blocking["events"] and surface_detector
                        and pin_start and len(shots) == 1 and first["camera"] == "wide" and fixed_camera(first)):
                    plate = prepare_static_set(take_folder, scene_images[first["location"]], start, surface_detector,
                                               settings["video"]["python"], len(opening_cast), device)
                    if plate is not None:
                        sample_options["set_anchor"] = plate
                if version >= 29 and prepare_speech is not None:
                    speech, dialogue_window = prepare_speech(take_folder, shots)
                motion_sample = sample
                natural_performance = witnessed_cuts and not intentional_hold(motion_shot)
                if qualified_motion and len(shots) == 1:
                    blocking = motion_shot.get("scene_blocking")
                    events = blocking["events"] if blocking else ()
                    stable_stations = blocking and all(event["change"] == "pose" for event in events)
                    resident_count = len(blocking["before"]) if blocking else 0
                    witness = resident_witness(plan, first, root) if stable_stations and resident_count else None
                    cast_in_view = (blocking and blocking["full_view"]
                                    and not any(event["change"] in {"enter", "leave"} for event in events)
                                    and not any(FRAME_EXIT.search(line) for line in actions(motion_shot)))
                    full_cast = len(motion_shot.get("opening_cast", motion_shot["cast"])) if cast_in_view else 0
                    policy = {"witness": str(witness) if witness else None, "resident_count": resident_count,
                              "wide_cast": full_cast, "fixed_camera": fixed_camera(motion_shot),
                              "fixed_set": bool(blocking and blocking["fixed_set"]),
                              "one_view": witnessed_cuts, "opening_unverified": opening_unverified,
                              **({"camera_opening": str(camera_opening)} if camera_opening is not None else {}),
                              "natural_performance": bool(natural_performance and blocking and blocking["full_view"])}
                    review_shot = ({**motion_shot, "editorial_framing": {**coverage, "whole_take": True}}
                                   if coverage is not None else motion_shot)
                    review = (partial(review_take, review_shot, scene_images[first["location"]], start, preceding, witness)
                              if review_take is not None else None)
                    motion_sample = partial(review_sample, sample, ffmpeg=media["ffmpeg"], detector=surface_detector,
                                            python=settings["video"]["python"], policy=policy, review=review)
                    # Once the opening is staged, tell the native sampler to continue from that scene.
                    # A hand entering the crop does not need a fresh character or product photo.
                    needs_cast_references = bool(blocking and any(event["change"] == "enter" for event in events))
                elif (version >= 35 and len(shots) > 1 and review_take is not None
                      and (not (take_folder / "video.mp4").is_file() or (take_folder / "quality.json").is_file())):
                    review = partial(review_take, grouped_review_scope(shots),
                                     scene_images[first["location"]], start, preceding, None)
                    motion_sample = partial(review_sample, sample, ffmpeg=media["ffmpeg"], detector=surface_detector,
                                            python=settings["video"]["python"], review=review,
                                            policy={"timed_beats": True, "fixed_camera": False, "fixed_set": False,
                                                    "fixed_exposure_views": fixed_exposure_views(shots),
                                                    "opening_unverified": opening_unverified})
                elif (blocking and blocking["fixed_set"] and blocking["full_view"] and not blocking["events"]
                        and surface_detector and pin_start and len(shots) == 1 and opening_cast
                        and first["camera"] == "wide" and fixed_camera(first) and not first.get("dialogue")):
                    motion_sample = partial(sample_checked_wide, sample, ffmpeg=media["ffmpeg"],
                                            detector=surface_detector, python=settings["video"]["python"],
                                            actor_count=len(opening_cast))
                if pin_start and len(shots) == 1 and not needs_cast_references:
                    caption = shot_caption(plan, motion_shot, production_direction=True,
                                           authored_opening=(directed_cuts and opening_authored) or (version >= 9 and reframe),
                                           focus_speakers=speaking_view, keep_camera_move=closing_camera_move,
                                           single_dialogue_cue=version >= 24)
                    picture, sound = caption.split("\n\n", 1)
                    opening_cue = (
                        "For the target video, at 0.00 seconds into the target video, <Picture 1> "
                        "(from [Shot 1]) is fully referenced." if version >= 10 else
                        "For the target video, <Picture 1> (from [Shot 1]) is fully referenced as the first frame."
                    )
                    changes = fixed_prop_changes(first) if prepare_ending is not None else {}
                    if changes and (not opening_authored or start == approved):
                        references = take_references(plan, [first], scene_images, cast_images, prop_images, start,
                                                     geometry_only=True)
                        ending = prepare_ending(take_folder / "ending", first, references, start,
                                                (seed + 37861) % 2**32, device, changes=changes)
                        if ending is not None:
                            opening_cue += (f" At {(seconds * 24 - 1) / 24:.4f} seconds into the target video, "
                                            "<Picture 2> (from [Shot 1]) is fully referenced.")
                    caption = (
                        f"{opening_cue}\n\n{picture} Show this action in one uninterrupted camera take "
                        "in the opening location. "
                        f"Keep the established set visible throughout the action.\n\n{sound}"
                    )
                    if qualified_motion:
                        caption = in_set_caption(caption, plan, motion_shot, natural_performance=natural_performance)
                    if version < 29 and prepare_speech is not None and first.get("dialogue"):
                        speech = prepare_speech(take_folder, first)
                    if speech is not None:
                        from .voice_reference import dialogue_reference_caption

                        guided = dialogue_reference_caption(f"{picture}\n\n{sound}")
                        if qualified_motion:
                            guided = in_set_caption(guided, plan, motion_shot, natural_performance=natural_performance)
                        clip = motion_sample(
                            take_folder, seconds, guided, seed, device=device, pin_opening=True,
                            preserve_opening_pixels=True, anchors=[(start, "sets the opening camera and cast")],
                            voices=[(speech, "contains the validated spoken dialogue")],
                            **({"dialogue_window": dialogue_window} if dialogue_window is not None else {}),
                            **sample_options,
                        )
                    else:
                        clip = motion_sample(take_folder, seconds, caption, seed, image=start,
                                             preserve_opening_pixels=True, ending=ending, device=device, **sample_options)
                else:
                    references = retained_references
                    if references is None:
                        references = take_references(plan, [motion_shot] if len(shots) == 1 else shots,
                                                     scene_images, cast_images, prop_images, start,
                                                     geometry_only=framed_openings)
                        if wide_reference is not None and version >= 10 and not changed_props:
                            if blocking:
                                references = [*references[:8], (wide_reference, wide_role + ". Use its architecture only")]
                            else:
                                references[int(start is not None)] = (wide_reference, wide_role)
                    if qualified_motion:
                        references = [(path, role) for path, role in references if not role.startswith("sets the exact physical design")]
                    if version >= 35 and joint_action and pin_start and not opening_unverified:
                        visible_portraits = {cast_images[key] for key in opening_cast if key in cast_images}
                        references = [(path, role) for path, role in references if path not in visible_portraits]
                    motion_support = version >= 26 and joint_action and all(
                        shot.get("sampling_visual", {}).get("support") for shot in shots)
                    if (version < 29 and needs_cast_references and pin_start and len(shots) == 1
                            and prepare_speech and first.get("dialogue")):
                        speech = prepare_speech(take_folder, first)
                    caption = cut_caption(plan, [motion_shot] if len(shots) == 1 else shots, references, inherited_opening=pin_start,
                                          previous_view=view_handoff, scoped_references=scoped_caption,
                                          timed_actions=version >= 35 or motion_support or (version >= 10 and not joint_action),
                                          keep_closing_camera_move=closing_camera_move, single_dialogue_cue=version >= 24,
                                          physical_support=motion_support, dialogue_audio=speech is not None,
                                          dialogue_start=dialogue_window["start_frame"] / 24 if dialogue_window else 0.)
                    if qualified_motion and len(shots) == 1:
                        caption = in_set_caption(caption, plan, motion_shot, natural_performance=natural_performance)
                    clip = motion_sample(
                        take_folder, seconds, caption, seed, anchors=references, pin_opening=pin_start,
                        preserve_opening_pixels=pin_start, preview_reference_edge=reference_edge,
                        device=device, voices=[(speech, "contains the validated spoken dialogue")] if speech else (),
                        **({"dialogue_window": dialogue_window} if dialogue_window is not None else {}),
                        **sample_options,
                    )
            frames = read(take_folder / "metrics.json")["frames"]
            if frames != seconds * 24:
                raise ValueError("The scene take differs from the storyboard length")
            sha = media_hash(clip)
            quality_file = take_folder / "quality.json"
            quality = read(quality_file) if quality_file.is_file() else {}
            edited = master_crop(media, take_folder, clip, quality) if coverage is not None else clip
            details = take_folder / "take.json"
            if details.is_file():
                receipt = read(details)
                if receipt["sha256"] != sha:
                    raise ValueError("The sampled scene take changed")
                if "edited_sha256" in receipt and media_hash(edited) != receipt["edited_sha256"]:
                    raise ValueError("The edited framing differs from the reviewed take")
            else:
                expected_cuts, offset = [], 0
                for shot in shots:
                    if offset and shot["transition"] == "cut":
                        expected_cuts.append(offset * 24)
                    offset += shot["seconds"]
                receipt = {"number": index, "seconds": seconds, "sha256": sha, "shots": [shot["number"] for shot in shots],
                           "planned_cut_frames": expected_cuts, "measured_cut_frames": native_cut_times(media["ffmpeg"], clip),
                           "linked_to_previous": leads_from_prior}
                if (motion_review := take_folder / "motion-continuity.json").is_file():
                    check = read(motion_review)
                    key = "retake" if check["selected"] == "continuity-retake" else "first"
                    receipt["motion_continuity"] = check[key]
                if quality:
                    receipt["shot_quality"] = {key: quality[key] for key in ("faults", "issues", "approved") if key in quality}
                if expected_cut:
                    faults = quality.get("faults", ())
                    if empty_cutaway and decision.get("approved") and not faults:
                        camera_cut = True
                    if version >= 34 and camera_opening is not None:
                        sampled = quality.get(quality.get("selected", ""), {}).get("geometry", {}).get("camera_samples", [])
                        camera_cut = camera_cut and sum(row["status"] == "confirmed" for row in sampled) >= 2
                    receipt["authored_camera_cut"] = {
                        "shot": first["number"],
                        "status": "verified" if camera_cut and "camera_unverified" not in faults else "unverified",
                        **({"angle_degrees": camera_yaw} if camera_yaw is not None else {}),
                    }
                if motion_shot is not first:
                    if camera_verified:
                        receipt["coverage"] = "translated_view"
                    else:
                        receipt["coverage"] = "master_crop" if edited != clip else "inherited_master"
                if edited != clip:
                    receipt.update(edited_file=edited.name, edited_sha256=media_hash(edited))
                if ending is not None:
                    receipt["closing_reference_sha256"] = media_hash(ending)
                if speech is not None:
                    receipt["dialogue_reference_sha256"] = media_hash(speech)
                if leads_from_prior and not view_handoff and not reframe:
                    previous_clip = directory / f"shot{index - 1:02d}" / "video.mp4"
                    try:
                        receipt["set_registration"] = measure_geometry(
                            "cut", media["ffmpeg"], previous_clip, rows[-1]["take"]["seconds"] * 24,
                            clip, frames, python=settings["video"].get("python"))
                    except (ImportError, OSError, ValueError, subprocess.SubprocessError):
                        receipt["set_registration"] = {"status": "unverified"}
                write(details, receipt)
            transition = ({"cut": previous["number"], "same_location": True, "set_registration": receipt["set_registration"]}
                          if leads_from_prior and "set_registration" in receipt else None)
            opening = take_folder / "closing.png"
            if not opening.is_file():
                with TemporaryDirectory(dir=take_folder, prefix=".closing-") as temp:
                    target = Path(temp) / opening.name
                    evidence = take_folder / "quality.json"
                    good_frame = last_in_set_frame(read(evidence)) if evidence.is_file() else None
                    if good_frame is None:
                        extract_last_frame(media["ffmpeg"], clip, target, seconds)
                    else:
                        subprocess.run([media["ffmpeg"], "-nostdin", "-v", "error", "-threads", "1", "-i", str(clip),
                                        "-vf", f"select=eq(n\\,{good_frame})", "-frames:v", "1", "-threads", "1",
                                        str(target)], check=True, timeout=30, capture_output=True)
                    target.replace(opening)
            previous = shots[-1]
            previous_view = motion_shot if len(shots) == 1 else previous
            previous_distinct = camera_verified
            views = [{**row, "native_take": index} for row in
                     take_slices(media, root, edited, shots, receipt.get("edited_sha256", sha))]
            opening_review = take_folder / "opening" / "opening-review.json"
            if scoped and opening_review.is_file():
                verdict = read(opening_review)
                views[0]["opening_review"] = {key: verdict[key] for key in ("approved", "evidence", "camera_geometry")
                                              if key in verdict}
            rows.append({"number": index, "take": receipt, "views": views, "transition": transition})
            for _ in views:
                report("motion", first.get("scene"), finished=True)
        return rows

    rows = render_runs(runs, devices, render_run)
    completed = [row["take"] for row in rows]
    slices = [view for row in rows for view in row["views"]]
    boundaries = [row["transition"] for row in rows if row["transition"] is not None]

    source_signature = "".join(row.get("edited_sha256", row["sha256"]) for row in completed)
    signature = hashlib.sha256((f"bt709-seams-v4:{source_signature}" if authored_cameras else source_signature)
                               .encode()).hexdigest()[:24]
    cut = root / "cuts" / signature
    cut.mkdir(mode=0o700, parents=True, exist_ok=True)
    source = cut / "short.mp4"
    seam_report = cut / "exposure.json"
    grades, color_samples = None, []
    if authored_cameras:
        from .seam_exposure import measurements

        if seam_report.is_file():
            saved = read(seam_report)
            grades = {int(key): value for key, value in saved["grades"].items()}
            color_samples = saved["boundaries"]
        else:
            grades, color_samples = measurements(media["ffmpeg"], directory, completed, plan)
            write(seam_report, {"grades": grades, "boundaries": color_samples})
    if not source.is_file():
        assemble_takes(media, directory, completed, source, exposure_grades=grades)
    if video_signature(source, media["ffprobe"])[2:] != (plan["duration"] * 24, "24/1"):
        raise ValueError("The assembled scene takes differ from the storyboard timeline")
    output = root / "video.mp4"
    if not output.is_file() or not os.path.samefile(source, output):
        with TemporaryDirectory(dir=root, prefix=".cut-") as temp:
            link = Path(temp) / output.name
            os.link(source, link)
            link.replace(output)
    detector = surface_detector or review_detector
    occupancy_path = directory / "wide-return.json"
    if occupancy_path.is_file():
        occupancy = read(occupancy_path)
    elif detector:
        try:
            occupancy = wide_return_evidence(media["ffmpeg"], directory, plan, completed, detector)
        except (ImportError, OSError, RuntimeError, ValueError, subprocess.SubprocessError):
            occupancy = {}
        write(occupancy_path, occupancy)
    else:
        occupancy = {}
    write(root / "production.json", {
        "plan_id": request["plan_id"], "shots": slices, "reference_mode": request["reference_mode"],
        "native_takes": completed, "assets": assets, "continuity": boundaries, "wide_return": occupancy,
        **({"color_continuity": color_samples, "detected_cut_frames": native_cut_times(media["ffmpeg"], output)}
           if authored_cameras else {}),
        **({"physical_blocking": True} if version >= 30 else {}),
        **({"scene_workers": len(devices)} if len(devices) > 1 else {}),
        **({"source_scene_jobs": [source.name for source in carryovers]} if carryovers else {}),
    })
