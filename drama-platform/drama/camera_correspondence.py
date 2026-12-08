"""Match wide-baseline set landmarks, leaving people out of camera calibration."""

from math import isqrt

import cv2
import numpy as np

from .geometry_review import background_mask


def paired_cells(indices, confidence, height, width):
    """Keep reciprocal index pairs in a common order."""
    forward, reverse = indices
    count = len(forward)
    stride = isqrt(height * width // count)
    if not stride or height % stride or width % stride or height * width != count * stride**2:
        raise ValueError("The matching grid does not divide the image")
    cells = width // stride
    source = np.flatnonzero((forward >= 0) & (forward < len(reverse)) & (confidence[0] >= .45))
    target = forward[source]
    same = reverse[target] == source
    source, target = source[same], target[same]

    def coordinates(index):
        return np.column_stack((index % cells, index // cells)).astype(np.float32) * stride

    return coordinates(source), coordinates(target), confidence[0, source]


def refine_correspondences(before, after, x, y, scores):
    """Refine cell centers within each pair using local image alignment."""
    first, second = (cv2.cvtColor(view, cv2.COLOR_BGR2GRAY) for view in (before, after))
    params = {"winSize": (15, 15), "maxLevel": 1, "flags": cv2.OPTFLOW_USE_INITIAL_FLOW}
    to, ok, _ = cv2.calcOpticalFlowPyrLK(first, second, x, y.copy(), **params)
    back, returned, _ = cv2.calcOpticalFlowPyrLK(second, first, to, x.copy(), **params)
    keep = ok.ravel().astype(bool) & returned.ravel().astype(bool)
    keep &= (np.linalg.norm(back - x, axis=1) <= 1.8) & (np.linalg.norm(to - y, axis=1) <= 9)
    if np.count_nonzero(keep) < 12:
        return x, y, scores
    return x[keep], to[keep], scores[keep]


def distributed_matches(before, after, before_people, after_people, x, y, scores, *, threshold=.45):
    """Keep the strongest match per small patch in both views."""
    masks = (background_mask(before, before_people), background_mask(after, after_people))
    valid = (scores >= threshold) & np.isfinite(x).all(axis=1) & np.isfinite(y).all(axis=1)
    for coordinates, mask in zip((x, y), masks, strict=True):
        inside = ((coordinates >= 0) & (coordinates < mask.shape[::-1])).all(axis=1)
        pixels = np.rint(coordinates[inside]).astype(int).clip([0, 0], np.asarray(mask.shape[::-1]) - 1)
        valid[inside] &= mask[pixels[:, 1], pixels[:, 0]] != 0
        valid &= inside
    first, second = set(), set()
    grid = max(12, round(before.shape[0] / 35))
    selected = []
    for index in np.argsort(-scores, kind="stable"):
        if not valid[index]:
            continue
        start, end = (tuple((points[index] // grid).astype(int)) for points in (x, y))
        if start in first or end in second:
            continue
        first.add(start)
        second.add(end)
        selected.append(index)
    return np.float32(x[selected]).reshape(-1, 2), np.float32(y[selected]).reshape(-1, 2)


class WideBaselineMatcher:
    def __init__(self, weights):
        import torch
        from transformers import AutoImageProcessor, AutoModelForKeypointMatching

        self.torch = torch
        self.processor = AutoImageProcessor.from_pretrained(weights, local_files_only=True)
        self.model = AutoModelForKeypointMatching.from_pretrained(weights, local_files_only=True).eval().cuda()

    def match(self, before, after, before_people=(), after_people=()):
        images = [cv2.cvtColor(frame, cv2.COLOR_BGR2RGB) for frame in (before, after)]
        with self.torch.inference_mode():
            inputs = self.processor(images=images, return_tensors="pt").to("cuda")
            output = self.model(**inputs)
        height, width = inputs["pixel_values"].shape[-2:]
        x, y, scores = paired_cells(output.matches[0].cpu().numpy(),
                                    output.matching_scores[0].float().cpu().numpy(), height, width)
        x *= np.asarray(before.shape[:2][::-1]) / [width, height]
        y *= np.asarray(after.shape[:2][::-1]) / [width, height]
        if len(x) >= 12:
            x, y, scores = refine_correspondences(before, after, x, y, scores)
        return distributed_matches(before, after, before_people, after_people, x, y, scores)
