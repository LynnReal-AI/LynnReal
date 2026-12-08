"""Check generated views before they become the reference for the next take."""

import argparse
from collections import Counter
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .creation import media_hash
from .state import read, write


CORRECTIONS = {
    "vacant_station": "Keep each resident at the established station whenever that station is in view. "
                      "A tighter framing may keep an unattended part of the set outside the frame.",
    "set_motion": "Keep the established architecture rigid and preserve the intended camera motion and focal length.",
    "surface_exposure": "Keep exposure and color consistent on the visible static surfaces throughout the shot.",
    "isolated_insert": "Keep the action and every visible object in the physical location through the final frame. "
                       "Use only the planned camera view throughout the shot.",
    "internal_cut": "Film the entire shot from the specified camera in one continuous view. "
                    "Start in that composition immediately and keep it through the last frame.",
    "opening_unverified": "Restage the opening with the established layout and the incoming positions and prop states.",
    "camera_unverified": "Start in the supplied new camera view. Hold that angle and its foreground and background "
                         "perspective through the opening action.",
    "frozen_performer": "Keep the actors at their established stations. Give the visibly frozen performer one small "
                        "reaction to the main action, with natural breathing and a relaxed change of gaze or posture.",
}
CONTINUITY_FAULTS = {"internal_cut", "opening_unverified", "camera_unverified", "vacant_station",
                     "isolated_insert", "set_motion"}
CONTINUITY_ISSUES = {"cast_count", "identity", "landmark", "prop", "cut", "handoff"}


def sampled_frames(frames, cuts):
    return sorted({0, 6, 16, 30, 36, 48, 72, frames // 2, round(frames * .76), frames - 4, frames - 1,
                   *(frame for cut in cuts for frame in (cut - 4, cut + 4, cut + 16))} & set(range(frames)))


def isolated_backdrop(frame):
    """Detect a continuous bright neutral surround, including the frame perimeter."""
    import numpy as np

    h, w = frame.shape[:2]
    bright = (frame.min(axis=2) >= 186) & (np.ptp(frame, axis=2) <= 30)
    edges = (bright[:h // 8], bright[-h // 8:], bright[:, :w // 8], bright[:, -w // 8:])
    return bright.mean() >= .40 and sum(edge.mean() >= .70 for edge in edges) >= 3


def exposure_tiles(reference, current, before, after, registration):
    """Compare luminance and saturation only on corresponding textured surfaces."""
    import numpy as np
    from .geometry_review import background_mask, cv2
    from .set_texture import luma

    h, w = current.shape[:2]
    matrix = np.asarray(registration["observed_transform"], dtype=np.float64)
    source = cv2.warpAffine(reference, matrix, (w, h))
    visible = cv2.warpAffine(background_mask(reference, before), matrix, (w, h), flags=cv2.INTER_NEAREST)
    visible &= background_mask(current, after)
    a, b = (cv2.GaussianBlur(luma(frame), (0, 0), 2.) for frame in (source, current))
    if np.count_nonzero(visible) < .3 * h * w:
        return []
    shift = np.median((b - a)[visible != 0])
    saturation = [np.ptp(frame.astype(np.float32), axis=2) for frame in (source, current)]
    tiles = []
    size = max(32, h // 8)
    for top in range(0, h - size + 1, size):
        for left in range(0, w - size + 1, size):
            tile = np.s_[top:top+size, left:left+size]
            mask = visible[tile] != 0
            if mask.mean() < .9:
                continue
            before_level, after_level = a[tile][mask], b[tile][mask]
            spread = before_level.std() * after_level.std()
            if spread < 64 or np.mean((before_level - before_level.mean()) *
                                      (after_level - after_level.mean())) < .85 * spread:
                continue
            gain = float(np.median(after_level - before_level) - shift)
            desaturation = float(np.median((saturation[0][tile] - saturation[1][tile])[mask]))
            if abs(gain) >= 15 or (gain >= 8 and desaturation >= 13):
                tiles.append((left // size, top // size))
    return tiles


def exposure_views(cuts, planned):
    """Locate times within the original camera on each side of a detected cut."""
    if not planned or len(cuts) != len(planned) - 1:
        return []
    if any(abs(cut - view["start"]) > 36 for cut, view in zip(cuts, planned[1:], strict=True)):
        return []
    boundaries = [0, *cuts, planned[-1]["end"]]
    return [[start + 2, (start + stop) // 2, stop - 16, stop - 5]
            for view, start, stop in zip(planned, boundaries[:-1], boundaries[1:], strict=True)
            if view["steady"] and stop - start >= 48]


def deforming_tiles(correspondences, registration, shape):
    """Find local coherent motion of static matches left out by the camera fit."""
    import numpy as np
    from .geometry_review import cv2

    initial, current = correspondences
    if "observed_transform" not in registration:
        return []
    height, width = shape
    matrix = np.asarray(registration["observed_transform"], dtype=np.float64)
    expected = cv2.transform(initial[None], matrix)[0]
    residual = current - expected
    outside = np.linalg.norm(residual, axis=1) >= .021 * height
    regions = np.floor(initial[outside] / [width / 5, height / 4]).astype(int)
    offsets = residual[outside]
    changed = []
    for x, y in set(map(tuple, regions)):
        cluster = offsets[(regions == (x, y)).all(axis=1)]
        if len(cluster) >= 4:
            shift = np.median(cluster, axis=0)
            agreement = np.linalg.norm(cluster - shift, axis=1) <= .016 * height
            if np.linalg.norm(shift) >= .028 * height and agreement.sum() >= max(4, .65 * len(cluster)):
                changed.append((int(x), int(y)))
    return changed


def missing_station(samples):
    if sum(bool(row.get("vacant_station")) for row in samples) >= 2:
        return True
    # Counts without a registered station can corroborate an unresolved ending.
    # A brief detection gap can be caused by intervening furniture or another performer.
    return bool(samples and samples[-1].get("wide_count_drop")
                and sum(bool(row.get("wide_count_drop")) for row in samples) >= 2)


def performer_motion(aligned, cast):
    """Measure upper-body movement in a fixed view, separately for each visible actor."""
    import numpy as np
    from .geometry_review import cv2

    if len(aligned) < 4 or not cast:
        return []
    start = min(aligned)
    stop = max(aligned)
    if stop - start < 48:
        return []
    first = aligned[start]
    h, w = first.shape
    observations = []
    for index, (left, top, right, bottom) in enumerate(cast):
        x, y = right - left, bottom - top
        if x < .045 * w or y < .12 * h:
            continue
        mask = np.zeros((h, w), np.uint8)
        mask[max(0, round(top + .08 * y)):round(top + .56 * y),
             max(0, round(left + .18 * x)):min(w, round(right - .18 * x))] = 255
        for peer, (a, b, c, d) in enumerate(cast):
            if peer != index:
                mask[max(0, round(b)):min(h, round(d)), max(0, round(a)):min(w, round(c))] = 0
        features = cv2.goodFeaturesToTrack(first, 50, .012, 5, mask=mask)
        if features is None or len(features) < 9:
            continue
        head = features[:, 0, 1] < top + .32 * y
        readings = []
        for frame, image in aligned.items():
            if frame == start:
                continue
            tracked, valid, _ = cv2.calcOpticalFlowPyrLK(first, image, features, None)
            if tracked is None:
                continue
            reverse, found, _ = cv2.calcOpticalFlowPyrLK(image, first, tracked, None)
            if reverse is None:
                continue
            agreement = np.linalg.norm((reverse - features)[:, 0], axis=1) <= 1.5
            useful = valid.ravel().astype(bool) & found.ravel().astype(bool) & agreement
            if useful.sum() >= max(7, .70 * len(features)):
                shifts = np.linalg.norm((tracked - features)[:, 0], axis=1)
                movement = np.quantile(shifts[useful], .75)
                head_tracks = useful & head
                if head_tracks.sum() >= 5:
                    movement = max(movement, np.quantile(shifts[head_tracks], .75))
                readings.append((frame, float(movement / y)))
        if len(readings) >= 3 and readings[-1][0] - start >= 48:
            peak = max(delta for _, delta in readings)
            observations.append({"actor_index": index, "station": round((left + right) / (2 * w), 3),
                                 "interval": [start, readings[-1][0]], "measurements": len(readings),
                                 "peak_body_fraction": round(peak, 5), "near_static": peak <= .016})
    return observations


def inspect(ffmpeg, clip, detector, frames, policy):
    import numpy as np

    from .geometry_review import cv2, decoded_frames, registered_occupancy, shared_view, static_matches
    from .native_production import native_cut_times
    from .person_geometry import person_boxes

    cv2.setNumThreads(2)
    cuts = native_cut_times(ffmpeg, clip)
    views = exposure_views(cuts, policy.get("fixed_exposure_views"))
    samples = decoded_frames(ffmpeg, clip, sorted(set(sampled_frames(frames, cuts)).union(*views)))
    first = samples[0]
    witness = cv2.imread(policy["witness"]) if policy.get("witness") else None
    if witness is not None and witness.shape != first.shape:
        witness = None
    camera = cv2.imread(policy["camera_opening"]) if policy.get("camera_opening") else None
    if camera is not None and camera.shape != first.shape:
        camera = None
    people = []
    if detector:
        people = person_boxes([*samples.values(), *[image for image in (witness, camera) if image is not None]], detector)
    camera_people = [{"box": box} for box in people.pop()] if people and camera is not None else []
    witness_boxes = people.pop() if people and witness is not None else []
    boxes = dict(zip(samples, people, strict=True)) if people else dict.fromkeys(samples, ())
    if len(witness_boxes) != policy.get("resident_count"):
        witness = None
    before = [{"box": box} for box in boxes[0]]
    check_set = policy["fixed_set"] and policy["fixed_camera"]
    checked, exposure, deformation = [], Counter(), Counter()
    first_backdrop = isolated_backdrop(first)
    measure_motion = policy.get("natural_performance") and boxes[0]
    aligned = {0: cv2.cvtColor(first, cv2.COLOR_BGR2GRAY)} if measure_motion else {}
    for frame, image in list(samples.items())[1:]:
        row = {"frame": frame, "people": len(boxes[frame])}
        if not first_backdrop and isolated_backdrop(image):
            row["isolated_insert"] = True
        if check_set:
            after = [{"box": box} for box in boxes[frame]]
            matches = static_matches(first, image, before, after)
            registration = shared_view(first, image, correspondences=matches)
            row["set"] = registration["status"]
            deformation.update(deforming_tiles(matches, registration, image.shape[:2]))
            if registration["status"] == "confirmed":
                exposure.update(exposure_tiles(first, image, before, after, registration))
                if measure_motion and frame >= 12:
                    transform = registration["observed_transform"]
                    aligned[frame] = cv2.warpAffine(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY),
                                                   np.asarray(transform), first.shape[1::-1],
                                                   flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
        if witness is not None and witness_boxes:
            occupancy = registered_occupancy(witness, image, witness_boxes, boxes[frame], allow_reframe=True)
            if occupancy["status"] == "measured":
                row["vacant_station"] = any(item["status"] == "vacant" for item in occupancy["positions"])
        elif policy.get("wide_cast") and len(boxes[0]) == policy["wide_cast"] and row.get("set") == "confirmed":
            row["wide_count_drop"] = row["people"] < policy["wide_cast"]
        checked.append(row)
    faults = ["vacant_station"] if missing_station(checked) else []
    if sum(bool(row.get("isolated_insert")) for row in checked) >= 2:
        faults.append("isolated_insert")
    if sum(row.get("set") == "drift" for row in checked) >= 2 or any(n >= 2 for n in deformation.values()):
        faults.append("set_motion")
    view_exposure = []
    for key, *following in views:
        changed = Counter()
        before_people = [{"box": box} for box in boxes[key]]
        for at in following:
            after_people = [{"box": box} for box in boxes[at]]
            matches = static_matches(samples[key], samples[at], before_people, after_people)
            registration = shared_view(samples[key], samples[at], correspondences=matches)
            if registration["status"] == "confirmed":
                changed.update(exposure_tiles(samples[key], samples[at], before_people, after_people, registration))
        view_exposure.extend([key, *tile] for tile, count in changed.items() if count >= 2)
    if sum(count >= 2 for count in exposure.values()) >= 3 or len(view_exposure) >= 3:
        faults.append("surface_exposure")
    if policy.get("one_view") and any(2 <= frame < frames - 1 for frame in cuts):
        faults.append("internal_cut")
    camera_samples = []
    if camera is not None:
        for frame in (0, 6, 16):
            if frame in samples:
                measurement = shared_view(camera, samples[frame], before_people=camera_people,
                                          after_people=[{"box": box} for box in boxes[frame]])
                camera_samples.append({"frame": frame, "status": measurement["status"]})
    if policy.get("camera_opening") and sum(row["status"] == "confirmed" for row in camera_samples) < 2:
        faults.append("camera_unverified")
    motion = performer_motion(aligned, boxes[0]) if aligned and not cuts else []
    # A long unchanged actor against a stable camera calls for a reaction retake.
    if any(item["near_static"] and item["interval"][1] >= .72 * (frames - 1) for item in motion):
        faults.append("frozen_performer")
    return {"status": "measured", "faults": faults, "cuts": cuts, "samples": checked, "performer_motion": motion,
            **({"camera_samples": camera_samples} if policy.get("camera_opening") else {}),
            **({"view_exposure_tiles": view_exposure} if views else {}),
            "exposure_tiles": [list(tile) for tile, count in exposure.items() if count >= 2],
            "deformed_tiles": [list(tile) for tile, count in deformation.items() if count >= 2]}


def accepted_candidate(first, revised):
    """Retain the less defective take only when it has comparable review evidence."""
    if not revised or revised["geometry"]["status"] == "unverified" and first["geometry"]["faults"]:
        return first
    if first["reviewed"] and not revised["reviewed"]:
        return first
    def score(row):
        geometry = row["geometry"]
        faults = set(geometry["faults"])
        issues = {issue["kind"] for issue in row["issues"]}
        discontinuities = len(faults & CONTINUITY_FAULTS) + len(issues & CONTINUITY_ISSUES)
        movement = min((item["peak_body_fraction"] for item in geometry.get("performer_motion", ())), default=0.)
        hard = {"internal_cut", "opening_unverified", "camera_unverified"}
        return len(faults & hard), discontinuities, len(faults) + len(issues), -movement

    return min((first, revised), key=score)


def last_in_set_frame(receipt):
    selected = receipt[receipt["selected"]]
    samples = selected["geometry"].get("samples", ())
    if samples and samples[-1].get("isolated_insert"):
        return next((row["frame"] for row in reversed(samples) if not row.get("isolated_insert")), 0)
    return None


def corroborate_cast(geometry, issues):
    """A missing detection can require a closer look without invalidating the take."""
    if ("vacant_station" in geometry["faults"]
            and not any(row["kind"] in {"cast_count", "identity", "handoff"} for row in issues)):
        return {**geometry, "suspected_vacancy": True,
                "faults": [fault for fault in geometry["faults"] if fault != "vacant_station"]}
    return geometry


def performance_correction(geometry):
    """Give the still performer a specific reaction the generator can act out."""
    sides = ("far left", "left of center", "right of center", "far right")
    held = list(dict.fromkeys(sides[min(3, int(actor["station"] * 4))] for actor in
                              geometry.get("performer_motion", ()) if actor["near_static"]))
    if not held:
        return CORRECTIONS["frozen_performer"]
    return ("Give the visible performer at " + " and ".join(held)
            + " a readable head turn toward the action and a relaxed, small posture adjustment during "
              "the middle of the take. Keep each actor in place and keep the scripted action in real time.")


def review_sample(sample, folder, seconds, caption, seed, *, ffmpeg, detector, python, policy, review, **options):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    receipt = folder / "quality.json"
    output = folder / "video.mp4"
    if receipt.is_file() and output.is_file() and read(receipt)["sha256"] == media_hash(output):
        return output
    scope = folder / "quality-scope.json"
    write(scope, policy)

    def candidate(label, prompt, candidate_seed):
        work = folder / label
        clip = sample(work, seconds, prompt, candidate_seed, **options)
        evidence = work / "visual-evidence.json"
        if not evidence.is_file():
            env = {**os.environ, "CUDA_VISIBLE_DEVICES": options["device"]} if options.get("device") else None
            try:
                subprocess.run([python, "-m", "drama.shot_quality", ffmpeg, str(clip), str(detector or ""),
                                str(seconds * 24), str(scope), str(evidence)], cwd=Path(__file__).resolve().parents[1],
                               env=env, timeout=100, check=True, capture_output=True)
            except (OSError, subprocess.SubprocessError) as error:
                write(evidence, {"status": "unverified", "faults": [], "reason": type(error).__name__})
        decision = review(work, clip) if review is not None else None
        issues = [issue for issue in (decision or {}).get("issues", ()) if issue["kind"] in {
            "cast_count", "identity", "unassigned_limb", "prop", "cut", "landmark", "image", "handoff",
        } or ((policy.get("one_view") or policy.get("timed_beats")) and issue["kind"] in {"action", "pace"})]
        geometry = corroborate_cast(read(evidence), issues)
        if policy.get("opening_unverified"):
            geometry["faults"].append("opening_unverified")
        return {"name": label, "geometry": geometry, "coverage": (decision or {}).get("coverage"),
                "reviewed": decision is not None, "issues": issues}

    first = candidate("initial", caption, seed)
    retry = None
    performance = None
    directions = list(dict.fromkeys([*(performance_correction(first["geometry"]) if fault == "frozen_performer"
                                       else CORRECTIONS[fault] for fault in first["geometry"]["faults"]
                                       if fault != "opening_unverified"),
                                     *(issue["correction"] for issue in first["issues"])]))
    if directions:
        picture, separator, sound = caption.partition("\n\noverall_soundscape:")
        revised = f"{picture} {' '.join(directions[:4])}{separator}{sound}"
        try:
            retry = candidate("revised", revised, (seed + 19471) % 2**32)
        except (OSError, ValueError, subprocess.SubprocessError):
            # A failed take can never replace the usable candidate already on disk.
            pass
    chosen = accepted_candidate(first, retry)
    if (policy.get("one_view") and retry is not None and set(chosen["geometry"]["faults"]) == {"frozen_performer"}
            and not {issue["kind"] for issue in chosen["issues"]}.intersection(CONTINUITY_ISSUES)):
        picture, separator, sound = caption.partition("\n\noverall_soundscape:")
        direction = performance_correction(chosen["geometry"])
        try:
            performance = candidate("performance", f"{picture} {direction}{separator}{sound}", (seed + 38053) % 2**32)
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        chosen = accepted_candidate(chosen, performance)
    source = folder / chosen["name"]
    request = read(source / "input.json")
    files = ["video.mp4", "input.json", "metrics.json", *(item["name"] for item in request["references"])]
    with TemporaryDirectory(dir=folder, prefix=".selected-take-") as temp:
        for name in files:
            pending = Path(temp) / name
            os.link(source / name, pending)
            pending.replace(folder / name)
    write(receipt, {"sha256": media_hash(output), "selected": chosen["name"], "initial": first, "revised": retry,
                    "performance": performance,
                    "faults": chosen["geometry"]["faults"], "issues": chosen["issues"],
                    "approved": chosen["reviewed"] and not chosen["geometry"]["faults"] and not chosen["issues"],
                    "coverage": chosen["coverage"]})
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ffmpeg")
    parser.add_argument("clip", type=Path)
    parser.add_argument("detector")
    parser.add_argument("frames", type=int)
    parser.add_argument("policy", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    write(args.output, inspect(args.ffmpeg, args.clip, args.detector, args.frames, read(args.policy)))
