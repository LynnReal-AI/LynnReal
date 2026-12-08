"""Measure cut continuity in image coordinates or in a calibrated scene."""

from itertools import permutations
from math import ceil, floor
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path

import cv2
import numpy as np


def decoded_frames(ffmpeg, clip, indices):
    """Read the requested native frames in one sequential decode."""
    frames = sorted(set(indices))
    if not frames or frames[0] < 0:
        raise ValueError("Frame indices must be non-negative")
    select = "+".join(f"eq(n\\,{index})" for index in frames)
    with TemporaryDirectory(prefix="cut-frames-") as temp:
        subprocess.run(
            [ffmpeg, "-nostdin", "-v", "error", "-threads", "1", "-i", str(clip), "-vf", f"select={select}",
             "-fps_mode", "passthrough", "-frames:v", str(len(frames)), "-threads", "1", str(Path(temp) / "%03d.png")],
            check=True, timeout=45, capture_output=True,
        )
        result = {}
        for number, frame in enumerate(frames, 1):
            path = Path(temp) / f"{number:03d}.png"
            pixels = cv2.imread(str(path)) if path.is_file() else None
            if pixels is None:
                raise ValueError(f"Continuity frame {frame} is missing or unreadable")
            result[frame] = pixels
        return result


def cut_frames(left_count, right_count, *, stride=6):
    """Include native seam and nearby frames to expose a copied first frame."""
    return [(left_count - 1, 0),
            (max(0, left_count - 1 - stride), min(stride, right_count - 1)),
            (max(0, left_count - 1 - 2 * stride), min(2 * stride, right_count - 1))]


def set_consensus(samples):
    statuses = [sample["status"] for sample in samples]
    # The native seam can be a pinned duplicate. Independent near-cut frames
    # need to corroborate either success or drift.
    following = statuses[1:]
    if following.count("drift") >= 2:
        return "drift"
    if statuses[0] == "confirmed" and following.count("confirmed") == len(following):
        return "confirmed"
    return "unverified"


def master_view_track(ffmpeg, clip, seconds):
    """Measure change against an early view and between neighboring observations."""
    last = round(seconds * 24) - 1
    if last < 23:
        raise ValueError("Measure a take of at least one second")
    indices = [6, *range(24, last, 24), last]
    frames = decoded_frames(ffmpeg, clip, indices)
    start = indices[0]
    measurements = []
    for before, after in zip(indices, indices[1:]):
        local = shared_view(frames[before], frames[after])
        anchored = local if before == start else shared_view(frames[start], frames[after])
        measurements.append({"from_seconds": round(before / 24, 3), "to_seconds": round(after / 24, 3),
                             "neighbor": local, "opening": anchored})
    anchored = [item["opening"]["status"] for item in measurements]
    local = [item["neighbor"]["status"] for item in measurements]
    abrupt = abrupt_view_changes(ffmpeg, clip, seconds)
    drift = bool(abrupt) or any(a == b == "drift" for a, b in zip(anchored, anchored[1:])) or local.count("drift") >= 2
    status = "drift" if drift else "confirmed" if set(anchored + local) == {"confirmed"} else "unverified"
    return {"status": status, "samples": measurements, "abrupt_view_changes": abrupt}


def abrupt_view_changes(ffmpeg, clip, seconds, *, start=0):
    """Locate whole-frame discontinuities inside a planned fixed-camera take."""
    width, height, cadence = 192, 108, 12
    raw = subprocess.check_output([
        ffmpeg, "-nostdin", "-v", "error", "-threads", "1", "-ss", str(start), "-i", str(clip), "-t", str(seconds),
        "-vf", f"fps={cadence},scale={width}:{height}:flags=area,format=gray", "-an", "-threads", "1",
        "-f", "rawvideo", "-",
    ], timeout=45)
    frames = np.frombuffer(raw, np.uint8).reshape(-1, height, width).astype(np.float32)
    expected = seconds * cadence
    if len(frames) not in {floor(expected + 1e-8), ceil(expected - 1e-8)}:
        raise ValueError("The clip does not cover the fixed-camera timeline")
    level = frames.mean(axis=(1, 2), keepdims=True)
    contrast = np.maximum(frames.std(axis=(1, 2), keepdims=True), 18)
    normalized = 56 * (frames - level) / contrast
    interval = 3
    change = np.abs(normalized[interval:] - normalized[:-interval])
    changed_area = (change >= 28).mean(axis=(1, 2))
    mean_change = change.mean(axis=(1, 2))
    candidate = (changed_area >= .43) & (mean_change >= 30)
    return [{"seconds": (int(i) + interval) / cadence, "changed_area": float(changed_area[i]),
             "mean_luma_difference": float(mean_change[i])}
            for i in np.flatnonzero(candidate & ~np.r_[False, candidate[:-1]])]


def master_cut_track(ffmpeg, left_clip, left_count, right_clip, right_count, *, right_start=0, expected=None):
    pairs = [(a, right_start + b) for a, b in cut_frames(left_count, right_count)]
    before, after = zip(*pairs, strict=True)
    earlier = decoded_frames(ffmpeg, left_clip, before)
    following = decoded_frames(ffmpeg, right_clip, after)
    measurements = [{"before_frame": a, "after_frame": b, **shared_view(earlier[a], following[b], expected)}
                    for a, b in pairs]
    status = set_consensus(measurements)
    result = {"status": status, "samples": measurements}
    if status == "drift":
        result["preceding_tail"] = set_consensus([
            {"status": "confirmed"},
            *(shared_view(earlier[a], earlier[before[0]]) for a in before[1:]),
        ])
        result["following_opening"] = set_consensus([
            {"status": "confirmed"},
            *(shared_view(following[after[0]], following[b]) for b in after[1:]),
        ])
    return result


def background_mask(image, people):
    mask = np.full(image.shape[:2], 255, np.uint8)
    height, width = mask.shape
    for person in people:
        left, top, right, bottom = map(round, person["box"])
        pad = max(6, round((right - left) * .08))
        mask[max(0, top - pad):min(height, bottom + pad),
             max(0, left - pad):min(width, right + pad)] = 0
    return mask


def distinct_boxes(boxes):
    """Remove repeated detections nested inside a higher-confidence box."""
    accepted = []
    for box in boxes:
        size = np.maximum(0, box[2:] - box[:2])
        area = size.prod()
        if area <= 0:
            continue
        for other in accepted:
            overlap = np.maximum(0, np.minimum(box[2:], other[2:]) - np.maximum(box[:2], other[:2]))
            small_area = min(area, (other[2:] - other[:2]).prod())
            if overlap.prod() >= .75 * small_area:
                break
        else:
            accepted.append(box)
    return [box.tolist() for box in accepted]


def adjacent_arrival(opening_box, closing_boxes, frame_width):
    """Check a two-person endpoint at an established actor's position in a fixed view."""
    if len(closing_boxes) != 2:
        return {"status": "unverified", "people": len(closing_boxes)}
    start_x = (opening_box[0] + opening_box[2]) / 2
    anchor_width = opening_box[2] - opening_box[0]
    if anchor_width <= 0:
        raise ValueError("The initial actor needs a visible bounding box")
    centers = sorted(((box[0] + box[2]) / 2 for box in closing_boxes), key=lambda x: abs(x - start_x))
    anchor_drift = abs(centers[0] - start_x)
    separation = abs(centers[1] - centers[0])
    confirmed = anchor_drift <= .6 * anchor_width and .45 * anchor_width <= separation <= 1.55 * anchor_width
    return {"status": "confirmed" if confirmed else "drift",
            "opening_actor_x": start_x / frame_width,
            "closing_actor_x": [center / frame_width for center in centers],
            "separation_in_actor_widths": separation / anchor_width}


def registered_occupancy(before, after, earlier_boxes, returned_boxes, *, allow_reframe=False):
    """Check who occupies the same visible part of a set when a wide view returns."""
    earlier = [{"box": box} for box in earlier_boxes]
    returned = [{"box": box} for box in returned_boxes]
    matches = static_matches(before, after, earlier, returned) if allow_reframe else None
    registration = shared_view(before, after, before_people=earlier, after_people=returned, correspondences=matches)
    if allow_reframe and registration["status"] != "confirmed":
        registration = reframed_view(matches, after.shape[:2]) or registration
    if registration["status"] != "confirmed" or not earlier_boxes:
        return {"status": "unverified", "registration": registration}
    height, width = after.shape[:2]
    width_height = np.array([width, height])
    transform = np.asarray(registration["observed_transform"])
    boxes = np.asarray(returned_boxes, dtype=np.float64).reshape(-1, 4)

    def person(box):
        left, top, right, bottom = box
        return {"box": box, "anchor": [(left + right) / 2, top + (bottom - top) * .42]}

    appearance = [torso_signature(after, person(box)) for box in returned_boxes]
    observations = []
    assignments = []
    for actor_index, box in enumerate(earlier_boxes):
        actor = person(box)
        center = np.array([actor["anchor"]], dtype=np.float64)
        projected, = cv2.transform(center[None], transform)[0]
        if np.any(projected < width_height * .05) or np.any(projected > width_height * .95):
            continue
        margin = max(5, .025 * height)
        covers = ((boxes[:, :2] - margin <= projected) & (boxes[:, 2:] + margin >= projected)).all(axis=1)
        identity = {"status": "unverified"}
        signature = torso_signature(before, actor)
        if signature is not None:
            matches = sorted((cv2.compareHist(signature, candidate, cv2.HISTCMP_BHATTACHARYYA), index)
                             for index, candidate in enumerate(appearance) if candidate is not None)
            if matches and matches[0][0] <= .55 and (len(matches) == 1 or matches[1][0] - matches[0][0] >= .12):
                distance, index = matches[0]
                current = np.asarray(person(returned_boxes[index])["anchor"])
                shift = float(np.linalg.norm(current - projected))
                limit = max(.04 * height, .15 * (box[3] - box[1]))
                matches_station = bool(covers[index] and shift <= limit)
                identity = {"status": "confirmed" if matches_station else "displaced", "match": index,
                            "shift_px": shift, "limit_px": limit, "appearance_error": distance}
        station = {"station": (projected / width_height).round(4).tolist(),
                   "status": "occluded" if covers.any() else "vacant", "identity": identity,
                   "actor_index": actor_index}
        for index in np.flatnonzero(covers):
            distance = np.linalg.norm(np.asarray(person(returned_boxes[index])["anchor"]) - projected)
            preferred = identity.get("match") == index and identity["status"] == "confirmed"
            assignments.append((not preferred, float(distance), len(observations), int(index)))
        observations.append(station)
    used_actors, used_detections = set(), set()
    for _, _, actor, detection in sorted(assignments):
        if actor not in used_actors and detection not in used_detections:
            observations[actor].update(status="occupied", detection=detection)
            used_actors.add(actor)
            used_detections.add(detection)
    return {"status": "measured" if observations else "unverified", "registration": registration,
            "earlier_count": len(earlier_boxes), "returned_count": len(returned_boxes),
            "positions": observations}


def static_matches(before, after, before_people, after_people):
    """Find reciprocal set features, excluding independently detected people."""
    feature = cv2.SIFT_create(nfeatures=1800)
    left, a = feature.detectAndCompute(cv2.cvtColor(before, cv2.COLOR_BGR2GRAY),
                                      background_mask(before, before_people))
    right, b = feature.detectAndCompute(cv2.cvtColor(after, cv2.COLOR_BGR2GRAY),
                                        background_mask(after, after_people))
    if a is None or b is None or min(len(a), len(b)) < 12:
        empty = np.empty((0, 2), np.float32)
        return empty, empty
    matcher = cv2.BFMatcher()

    def accepted(x, y):
        return {m.queryIdx: m.trainIdx for m, n in matcher.knnMatch(x, y, k=2) if m.distance < .76 * n.distance}

    forward, backward = accepted(a, b), accepted(b, a)
    pairs = [(i, j) for i, j in forward.items() if backward.get(j) == i]
    return (np.float32([left[i].pt for i, _ in pairs]).reshape(-1, 2),
            np.float32([right[j].pt for _, j in pairs]).reshape(-1, 2))


def shared_view(before, after, expected=None, *, before_people=(), after_people=(), correspondences=None):
    """Check a known master/crop transform with static texture matches."""
    cv2.setNumThreads(2)
    if before.shape != after.shape:
        raise ValueError("Compare master frames at the same resolution")
    height, width = before.shape[:2]
    expected = np.array([[1., 0., 0.], [0., 1., 0.]]) if expected is None else np.asarray(expected)
    x, y = static_matches(before, after, before_people, after_people) if correspondences is None else correspondences
    if len(x) < 12:
        return {"status": "unverified", "reason": "Too few common static landmarks", "matches": len(x)}
    threshold = max(2., height * .009)
    matrix, inliers = cv2.estimateAffinePartial2D(x, y, method=cv2.RANSAC, ransacReprojThreshold=threshold)
    keep = inliers.ravel().astype(bool) if inliers is not None else np.zeros(len(x), bool)
    regions = len({(min(2, int(3 * u / width)), min(2, int(3 * v / height))) for u, v in x[keep]})
    if matrix is None or np.count_nonzero(keep) < 12 or regions < 4 or np.mean(keep) < .40:
        return {"status": "unverified", "reason": "Correspondences do not cover enough of the same set",
                "matches": len(x), "inliers": int(keep.sum()), "regions": regions}
    from_expected = cv2.transform(x[keep][None], expected)[0]
    errors = np.linalg.norm(from_expected - y[keep], axis=1)
    p90 = float(np.quantile(errors, .9))
    return {"status": "confirmed" if p90 <= .036 * height else "drift",
            "matches": len(x), "inliers": int(keep.sum()), "regions": regions,
            "median_error_px": float(np.median(errors)), "p90_error_px": p90,
            "height": height, "observed_transform": matrix.tolist(), "expected_transform": expected.tolist()}


def reframed_view(correspondences, shape):
    """Verify a crop or focal change on spatially distributed held-out points."""
    x, y = correspondences
    height, width = shape
    regions = {}
    for index, point in enumerate(x):
        key = tuple((3 * point / [width, height]).astype(int))
        regions.setdefault(key, []).append(index)
    held_out = [index for group in regions.values() for index in group[2::4]]
    if len(regions) < 4 or len(held_out) < 8:
        return None
    fit = np.ones(len(x), dtype=bool)
    fit[held_out] = False
    limit = max(2.5, .008 * height)
    matrix, inliers = cv2.estimateAffinePartial2D(x[fit], y[fit], method=cv2.RANSAC, ransacReprojThreshold=limit)
    if matrix is None or inliers is None or inliers.mean() < .75:
        return None
    residuals = np.linalg.norm(cv2.transform(x[None, held_out], matrix)[0] - y[held_out], axis=1)
    p90 = float(np.quantile(residuals, .9))
    if p90 > limit:
        return None
    return {"status": "confirmed", "distinct_view": False, "view_relation": "reframed",
            "matches": len(x), "inliers": int(inliers.sum()), "held_out": len(held_out), "regions": len(regions),
            "p90_error_px": p90, "observed_transform": matrix.tolist()}


def register_camera_change(before, after, depth, optics, *, before_people=(), after_people=(),
                           correspondences=None, focal_ratios=(1.,)):
    """Compare a new viewpoint with the starting scene in its original depth coordinates."""
    cv2.setNumThreads(2)
    if depth.shape != before.shape[:2] or before.shape != after.shape:
        raise ValueError("The cut and opening depth must use the same canvas")
    matches, observed = (static_matches(before, after, before_people, after_people)
                         if correspondences is None else correspondences)
    height, width = depth.shape
    columns, rows = np.clip(np.rint(matches).astype(int), [0, 0], [width - 1, height - 1]).T
    ranges = depth[rows, columns]
    valid = np.isfinite(ranges) & (ranges > 0)
    matches, observed, ranges = matches[valid], observed[valid], ranges[valid]
    world, pixels, regions = {}, {}, {}
    for index, (point, image_point, distance) in enumerate(zip(matches, observed, ranges, strict=True)):
        region = tuple((3 * point / [width, height]).astype(int))
        regions.setdefault(region, []).append(index)
        world[index] = np.linalg.solve(optics, [*point, 1]) * distance
        pixels[index] = image_point
    held_out = {index for indices in regions.values() for index in indices[2::4]}
    if len(regions) < 4 or len(held_out) < 6:
        return {"status": "unverified", "matches": len(matches), "reason": "Too little common set geometry"}
    holdout = np.ones(len(matches), dtype=bool)
    holdout[list(held_out)] = False
    if len(focal_ratios) > 1:
        apparent, _ = cv2.estimateAffinePartial2D(matches[holdout], observed[holdout], method=cv2.RANSAC,
                                                   ransacReprojThreshold=max(2., height * .009))
        if apparent is not None:
            scale = np.linalg.norm(apparent[:, 0])
            focal_ratios = (*focal_ratios, *(scale * delta for delta in (.94, 1., 1.06) if .55 <= scale * delta <= 2.8))
    solutions = []
    for ratio in focal_ratios:
        target = np.array(optics, dtype=np.float64)
        target[0, 0] *= ratio
        target[1, 1] *= ratio
        fitted = calibrated_view(world, pixels, target, height, checkpoints=held_out)
        solutions.append((ratio, fitted))
    ratio, camera = min(solutions, key=lambda pair: (-pair[1].get("inliers", 0),
                         pair[1].get("fit_error_px", float("inf")), abs(pair[0] - 1)))
    if "rotation" not in camera:
        return {**camera, "matches": len(matches)}
    accuracy = 1 - len(held_out.intersection(camera["mismatched"])) / len(held_out)
    matrix, _ = cv2.estimateAffinePartial2D(matches, observed, method=cv2.RANSAC, ransacReprojThreshold=3)
    crop_error = None if matrix is None else float(np.quantile(
        np.linalg.norm(cv2.transform(matches[None], matrix)[0] - observed, axis=1), .75))
    angle = float(np.degrees(np.arccos(np.clip((np.trace(camera["rotation"]) - 1) / 2, -1, 1))))
    displacement = float(np.linalg.norm(camera["translation"]) / np.median(ranges))
    confirmed = accuracy >= .85
    distinct = confirmed and crop_error is not None and crop_error > .012 * height and angle >= 5 and displacement >= .035
    return {**camera, "status": "confirmed" if confirmed else "unverified", "matches": len(matches),
            "held_out": len(held_out), "held_out_inlier_fraction": accuracy, "angle_degrees": angle,
            "relative_camera_displacement": displacement, "crop_residual_p75_px": crop_error,
            "distinct_view": distinct, "target_focal_ratio": ratio}


def torso_signature(image, person):
    center = np.asarray(person["anchor"])
    left, top, right, bottom = person["box"]
    width = max(5, (right - left) * .24)
    height = max(5, (bottom - top) * .18)
    x1, y1 = np.maximum(0, np.floor(center - [width, height]).astype(int))
    x2, y2 = np.minimum(image.shape[1::-1], np.ceil(center + [width, height]).astype(int))
    if min(x2 - x1, y2 - y1) < 6:
        return None
    hsv = cv2.cvtColor(image[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1, 2], None, [9, 4, 4], [0, 180, 0, 256, 0, 256])
    return cv2.normalize(hist, None, norm_type=cv2.NORM_L1)


def garment_assignment(before, after, left, right):
    """Match actor appearances before comparing positions."""
    if not left or len(left) != len(right) or len(left) > 4:
        return None
    a = [torso_signature(before, person) for person in left]
    b = [torso_signature(after, person) for person in right]
    if any(hist is None for hist in (*a, *b)):
        return None
    distances = np.array([[cv2.compareHist(x, y, cv2.HISTCMP_BHATTACHARYYA) for y in b] for x in a])
    candidates = sorted((sum(distances[i, j] for i, j in enumerate(order)), order)
                        for order in permutations(range(len(right))))
    score, order = candidates[0]
    if max(distances[i, j] for i, j in enumerate(order)) > .60 or (
            len(candidates) > 1 and candidates[1][0] - score < .12):
        return None
    return order


def person_positions(before, after, left, right, registration, *, expected_to_stay=None):
    """Associate appearance first so screen-position swaps cannot become matches."""
    if registration["status"] != "confirmed":
        return {"status": "unverified", "reason": "The set could not be registered"}
    if expected_to_stay is not None and (len(left) != expected_to_stay or len(right) != expected_to_stay):
        return {"status": "unverified", "reason": "Not all continuing people are visible",
                "expected": expected_to_stay, "detected": [len(left), len(right)]}
    order = garment_assignment(before, after, left, right)
    if order is None:
        return {"status": "unverified", "reason": "Clothing appearance does not resolve the assignment"}
    result = []
    transform = np.asarray(registration["observed_transform"])
    for i, j in enumerate(order):
        # Compare supported body anchors, even in a seated or cropped shot.
        joint_names = set(left[i]["joints"]) & set(right[j]["joints"])
        if len(joint_names) < 2:
            return {"status": "unverified", "reason": "Too few consistent torso keypoints"}
        x = np.array([left[i]["joints"][key] for key in sorted(joint_names)])
        y = np.array([right[j]["joints"][key] for key in sorted(joint_names)])
        residual = cv2.transform(x[None], transform)[0] - y
        movement = float(np.median(np.linalg.norm(residual, axis=1)))
        threshold = max(.035 * before.shape[0], .095 * (left[i]["box"][3] - left[i]["box"][1]))
        result.append({"before_person": i, "after_person": j, "shift_px": movement,
                       "limit_px": threshold, "status": "confirmed" if movement <= threshold else "drift"})
    return {"status": "drift" if any(person["status"] == "drift" for person in result) else "confirmed",
            "people": result}


def projected_actor_stations(before, after, depth, optics, earlier_boxes, following_boxes, camera):
    """Measure torso displacement from its projected station for identifiable actors."""
    def person(box):
        left, top, right, bottom = box
        return {"box": box, "anchor": [(left + right) * .5, top + .45 * (bottom - top)]}

    left, right = [[person(box) for box in boxes] for boxes in (earlier_boxes, following_boxes)]
    order = garment_assignment(before, after, left, right)
    if camera["status"] != "confirmed" or order is None:
        return {"status": "unverified", "detected": [len(left), len(right)]}
    height, width = before.shape[:2]
    affine = camera.get("observed_transform")
    if affine is not None:
        affine = np.asarray(affine)
    else:
        rotation = np.asarray(camera["rotation"])
        translation = np.asarray(camera["translation"])
        inverse_optics = np.linalg.inv(optics)
    observations = []
    for a, b in zip(left, (right[index] for index in order), strict=True):
        if affine is not None:
            point = affine @ [*a["anchor"], 1.]
        else:
            x, y = np.rint(a["anchor"]).astype(int)
            patch = depth[max(0, y - 4):min(height, y + 5), max(0, x - 4):min(width, x + 5)]
            visible = patch[np.isfinite(patch) & (patch > 0)]
            if len(visible) < 12:
                continue
            world = inverse_optics @ [x, y, 1] * np.median(visible)
            target = rotation @ world + translation
            if target[2] <= 0:
                continue
            point = (np.asarray(camera.get("intrinsics", optics)) @ target)[:2] / target[2]
        if np.any(point < 0) or np.any(point >= [width, height]):
            continue
        tolerance = max(.036 * height, .15 * (b["box"][3] - b["box"][1]))
        delta = float(np.linalg.norm(point - b["anchor"]))
        observations.append({"projected_xy": point.round(1).tolist(), "observed_xy": b["anchor"],
                             "shift_px": delta, "tolerance_px": tolerance,
                             "status": "confirmed" if delta <= tolerance else "drift"})
    flags = {row["status"] for row in observations}
    status = "drift" if "drift" in flags else "confirmed" if flags and len(observations) == len(left) else "unverified"
    return {"status": status, "stations": observations}


def calibrated_view(world_landmarks, observations, intrinsics, frame_height, *, checkpoints=()):
    """Estimate a camera from independent measurements of named 3D landmarks."""
    keys = sorted(world_landmarks.keys() & observations.keys())
    controls = [index for index, key in enumerate(keys) if key not in checkpoints]
    if len(controls) < 6:
        return {"status": "unverified", "reason": "At least six known landmarks are required"}
    world = np.float64([world_landmarks[key] for key in keys])
    pixels = np.float64([observations[key] for key in keys])
    intrinsics = np.float64(intrinsics)
    controls = np.asarray(controls)
    fit_world, fit_pixels = world[controls], pixels[controls]
    if np.linalg.matrix_rank(fit_world - fit_world.mean(axis=0)) < 3:
        return {"status": "unverified", "reason": "Landmarks are coplanar"}
    threshold = max(2., frame_height * .009)
    ok, rotation, translation, inliers = cv2.solvePnPRansac(
        fit_world, fit_pixels, intrinsics, None, reprojectionError=threshold, iterationsCount=150,
        flags=cv2.SOLVEPNP_EPNP)
    if not ok or inliers is None or len(inliers) < 6 or len(inliers) / len(controls) < .65:
        return {"status": "unverified", "reason": "No reliable 3D camera registration"}
    keep = controls[inliers.ravel()]
    if np.linalg.matrix_rank(world[keep] - world[keep].mean(axis=0)) < 3:
        return {"status": "unverified", "reason": "The inlier landmarks are coplanar"}
    rotation, translation = cv2.solvePnPRefineLM(world[keep], pixels[keep], intrinsics, None,
                                                rotation, translation)
    basis = cv2.Rodrigues(rotation)[0]
    if np.any((world @ basis.T + translation.ravel())[:, 2] <= 0):
        return {"status": "unverified", "reason": "Some observed landmarks project behind the camera"}
    projected = cv2.projectPoints(world, rotation, translation, intrinsics, None)[0][:, 0]
    errors = np.linalg.norm(projected - pixels, axis=1)
    mismatched = [key for key, error in zip(keys, errors, strict=True) if error > 2 * threshold]
    unobserved = sorted(set(checkpoints) - set(keys))
    status = "drift" if mismatched else "unverified" if unobserved else "confirmed"
    return {"status": status, "inliers": len(keep), "unobserved_checkpoints": unobserved,
            "landmarks": len(world), "median_error_px": float(np.median(errors)),
            "fit_error_px": float(np.median(errors[controls])),
            "mismatched": mismatched, "rotation": basis.tolist(),
            "translation": translation.ravel().tolist(), "intrinsics": intrinsics.tolist()}


def floor_point(camera, pixel):
    inverse_rotation = np.asarray(camera["rotation"]).T
    origin = -inverse_rotation @ camera["translation"]
    ray = inverse_rotation @ np.linalg.solve(camera["intrinsics"], [*pixel, 1.])
    if abs(ray[2]) < .07:
        return None
    distance = -origin[2] / ray[2]
    if distance <= 0:
        return None
    return (origin + distance * ray)[:2]


def calibrated_positions(before, after, earlier_contacts, following_contacts, *, expected_people=None, tolerance=.22):
    if before["status"] != "confirmed" or after["status"] != "confirmed":
        return {"status": "unverified", "reason": "The views do not register to the same physical set"}
    names = earlier_contacts.keys() | following_contacts.keys() if expected_people is None else expected_people
    people = {}
    for name in sorted(names):
        if name not in earlier_contacts or name not in following_contacts:
            people[name] = {"status": "unverified", "reason": "A ground contact is occluded"}
            continue
        a = floor_point(before, earlier_contacts[name])
        b = floor_point(after, following_contacts[name])
        if a is None or b is None:
            people[name] = {"status": "unverified", "reason": "The floor projection is degenerate"}
            continue
        movement = float(np.linalg.norm(a - b))
        uncertainty = 0.
        for camera, contact, center in ((before, earlier_contacts[name], a), (after, following_contacts[name], b)):
            probes = [floor_point(camera, np.asarray(contact) + offset)
                      for offset in ((-2, 0), (2, 0), (0, -2), (0, 2))]
            uncertainty += (float("inf") if any(probe is None for probe in probes)
                            else max(float(np.linalg.norm(probe - center)) for probe in probes))
        status = ("confirmed" if movement + uncertainty <= tolerance else "drift"
                  if movement - uncertainty > tolerance else "unverified")
        people[name] = {"status": status, "shift_m": movement,
                        "contact_uncertainty_m": uncertainty if np.isfinite(uncertainty) else None,
                        "before_xy": a.tolist(), "after_xy": b.tolist()}
    statuses = {item["status"] for item in people.values()}
    status = "drift" if "drift" in statuses else "confirmed" if statuses == {"confirmed"} else "unverified"
    return {"status": status, "people": people, "tolerance_m": tolerance}


if __name__ == "__main__":
    import json
    import sys

    kind, ffmpeg, left, left_count, *following = sys.argv[1:]
    if kind == "take" and not following:
        result = master_view_track(ffmpeg, left, float(left_count))
    elif kind == "cut" and len(following) == 2:
        result = master_cut_track(ffmpeg, left, int(left_count), following[0], int(following[1]))
    else:
        raise ValueError("Expected a take duration or two cut clips and their frame counts")
    print(json.dumps(result))
