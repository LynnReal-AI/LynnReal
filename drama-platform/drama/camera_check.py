"""Verify candidate cuts against the actual set geometry on the render worker."""

import argparse
from math import radians, tan
from pathlib import Path

import cv2
import numpy as np

from .creation import media_hash
from .geometry_review import background_mask, projected_actor_stations, reframed_view, register_camera_change, shared_view
from .person_geometry import person_boxes
from .state import write


def opening_depth(image, weights):
    import torch
    from PIL import Image
    from transformers import AutoImageProcessor, AutoModelForDepthEstimation

    torch.set_num_threads(2)
    processor = AutoImageProcessor.from_pretrained(weights, local_files_only=True)
    model = AutoModelForDepthEstimation.from_pretrained(weights, local_files_only=True).eval().cuda()
    pixels = Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
    height, width = image.shape[:2]
    with torch.inference_mode():
        result = model(**processor(images=pixels, return_tensors="pt").to("cuda"))
        depth = processor.post_process_depth_estimation(result, target_sizes=[(height, width)])[0]
    focal = width / (2 * tan(radians(57 / 2)))
    optics = np.array([[focal, 0., (width - 1) / 2], [0., focal, (height - 1) / 2], [0., 0., 1.]])
    return depth["predicted_depth"].cpu().numpy(), optics


def track_set_corners(source, frame, earlier, later):
    """Track line and texture intersections on surfaces visible from both views."""
    first, second = (cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) for image in (source, frame))
    points = cv2.goodFeaturesToTrack(first, maxCorners=650, qualityLevel=.007, minDistance=9,
                                     mask=background_mask(source, earlier))
    empty = np.empty((0, 2), np.float32)
    if points is None:
        return empty, empty
    params = {"winSize": (31, 31), "maxLevel": 4}
    moved, forward, error = cv2.calcOpticalFlowPyrLK(first, second, points, None, **params)
    if moved is None:
        return empty, empty
    height, width = first.shape
    source_xy, target_xy = points[:, 0], moved[:, 0]
    inside = ((target_xy >= [0, 0]) & (target_xy < [width, height])).all(axis=1)
    index = np.flatnonzero(inside & forward[:, 0].astype(bool) & (error[:, 0] <= 24.))
    if not len(index):
        return empty, empty
    returned, backward, _ = cv2.calcOpticalFlowPyrLK(second, first, moved[index], None, **params)
    if returned is None:
        return empty, empty
    consistent = np.linalg.norm(returned[:, 0] - source_xy[index], axis=1) <= 1.4
    x, y = target_xy[index].astype(int).T
    kept = index[consistent & backward[:, 0].astype(bool) & (background_mask(frame, later)[y, x] > 0)]
    return source_xy[kept], target_xy[kept]



def measure_opening(source, frame, depth, optics, earlier, later, *, matcher=None, require_distinct=False):
    exclusion = {"before_people": earlier, "after_people": later}
    same = shared_view(source, frame, **exclusion)
    if same["status"] == "confirmed" and not require_distinct:
        return {**same, "distinct_view": False, "matcher": "sift"}
    ratios = (.8, 1., 1.15, 1.3, 1.5, 1.8) if require_distinct else (1.,)
    geometry = register_camera_change(source, frame, depth, optics, focal_ratios=ratios, **exclusion)
    if geometry["status"] == "confirmed" and (geometry.get("distinct_view") or not require_distinct):
        return {**geometry, "matcher": "sift"}
    if require_distinct:
        tracked = track_set_corners(source, frame, earlier, later)
        if len(tracked[0]) >= 32 and reframed_view(tracked, source.shape[:2]) is None:
            motion = register_camera_change(source, frame, depth, optics, **exclusion,
                                            correspondences=tracked, focal_ratios=ratios)
            if motion.get("distinct_view"):
                return {**motion, "matcher": "corner_tracks"}
    if matcher is None:
        return {**geometry, "matcher": "sift"}
    pairs = matcher.match(source, frame, earlier, later)
    evidence = {"matcher": "efficientloftr", "sift_matches": geometry["matches"]}
    learned_same = shared_view(source, frame, **exclusion, correspondences=pairs)
    if learned_same["status"] == "confirmed" and not require_distinct:
        return {**learned_same, **evidence, "distinct_view": False}
    if not require_distinct:
        if reframed := reframed_view(pairs, source.shape[:2]):
            return {**reframed, **evidence}
    return {**register_camera_change(source, frame, depth, optics, **exclusion, correspondences=pairs,
                                     focal_ratios=(.65, .8, 1., 1.25, 1.55, 1.9, 2.4)), **evidence}


def clipped_actor(frame, boxes, expected_count):
    height, width = frame.shape[:2]
    visible = [box for box in boxes if box[3] - box[1] >= .18 * height and box[2] - box[0] >= .04 * width]
    return len(visible) >= expected_count and any(box[1] <= max(3, .008 * height) for box in visible)


def verify_openings(reference, options, weights, detector, stationary_cast_count=None, *, matcher_model=None,
                    same_camera=False, headroom_count=None, require_distinct=False, guide=None):
    cv2.setNumThreads(2)
    if reference == Path("-"):
        if not headroom_count:
            raise ValueError("A headroom-only check needs an expected visible cast count")
        frames = [cv2.imread(str(path)) for path in options]
        if any(frame is None for frame in frames):
            raise ValueError("Could not decode a candidate opening")
        people = person_boxes(frames, detector)
        return [{"candidate_sha256": media_hash(path), "status": "unverified",
                 "clipped_actor": clipped_actor(frame, boxes, headroom_count)}
                for path, frame, boxes in zip(options, frames, people, strict=True)]
    images = [cv2.imread(str(path)) for path in (reference, *options)]
    source, *candidates = images
    if source is None or any(frame is None for frame in candidates):
        raise ValueError("Could not decode every cut reference")
    depth, optics = (None, None) if same_camera else opening_depth(source, weights)
    projected = cv2.imread(str(guide)) if require_distinct and guide is not None else None
    if projected is not None and projected.shape != source.shape:
        projected = None
    source_boxes, *boxes = person_boxes(images + ([projected] if projected is not None else []), detector)
    projected_people = [{"box": box} for box in boxes.pop()] if projected is not None else []
    matcher = None
    if matcher_model is not None:
        from .camera_correspondence import WideBaselineMatcher

        matcher = WideBaselineMatcher(matcher_model)
    earlier = [{"box": box} for box in source_boxes]
    guide_pose = None
    observations = []
    for path, frame, shown in zip(options, candidates, boxes, strict=True):
        if frame.shape != source.shape:
            observations.append({"candidate_sha256": media_hash(path), "status": "unverified",
                                 "reason": "The preview uses a different canvas"})
            continue
        later = [{"box": box} for box in shown]
        if same_camera:
            exclusions = {"before_people": earlier, "after_people": later}
            measurement = shared_view(source, frame, **exclusions)
            if measurement["status"] == "unverified" and matcher is not None:
                pairs = matcher.match(source, frame, earlier, later)
                measurement = shared_view(source, frame, **exclusions, correspondences=pairs)
            measurement["distinct_view"] = False
        else:
            measurement = measure_opening(source, frame, depth, optics, earlier, later, matcher=matcher,
                                          require_distinct=require_distinct)
        if projected is not None and not (measurement["status"] == "confirmed" and measurement.get("distinct_view")):
            if guide_pose is None:
                guide_pose = measure_opening(source, projected, depth, optics, earlier, projected_people,
                                             require_distinct=True)
            if guide_pose["status"] == "confirmed" and guide_pose.get("distinct_view"):
                registration = shared_view(projected, frame, before_people=projected_people, after_people=later)
                if registration["status"] == "confirmed":
                    measurement = {**guide_pose, "matcher": "verified_camera_guide",
                                   "guide_registration": registration}
        compare_stations = (len(source_boxes) == len(shown) == stationary_cast_count
                            if stationary_cast_count is not None else "rotation" in measurement)
        if compare_stations and measurement["status"] == "confirmed":
            measurement["actor_stations"] = projected_actor_stations(
                source, frame, depth, optics, source_boxes, shown, measurement)
        observations.append({"candidate_sha256": media_hash(path), **measurement,
                             "source_people": len(source_boxes), "candidate_people": len(shown),
                             **({"clipped_actor": clipped_actor(frame, shown, headroom_count)} if headroom_count else {})})
    return observations


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "weights", "detector", "report"):
        parser.add_argument(name, type=Path)
    parser.add_argument("candidates", type=Path, nargs="+")
    parser.add_argument("--stationary-cast-count", type=int)
    parser.add_argument("--matcher-model", type=Path)
    parser.add_argument("--same-camera", action="store_true")
    parser.add_argument("--headroom-count", type=int)
    parser.add_argument("--require-distinct", action="store_true")
    parser.add_argument("--guide", type=Path)
    args = parser.parse_args()
    write(args.report, verify_openings(args.reference, args.candidates, args.weights, args.detector,
                                       args.stationary_cast_count, matcher_model=args.matcher_model,
                                       same_camera=args.same_camera, headroom_count=args.headroom_count,
                                       require_distinct=args.require_distinct, guide=args.guide))
