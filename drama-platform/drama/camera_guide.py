"""Stage a translated camera from the outgoing frame's visible geometry."""

import argparse
from math import cos, radians, sin
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

import cv2
import numpy as np

from .camera_check import opening_depth
from .creation import media_hash
from .state import read, write


def project_view(frame, depth, optics, focus, yaw, zoom, *, raster_scale=1.):
    """Rasterize the nearer visible surface and report disoccluded pixels."""
    source_height, source_width = depth.shape
    height, width = round(source_height * raster_scale), round(source_width * raster_scale)
    y, x = np.indices(depth.shape, dtype=np.float32)
    points = np.stack(((x - optics[0, 2]) / optics[0, 0], (y - optics[1, 2]) / optics[1, 1],
                       np.ones_like(x)), axis=-1).reshape(-1, 3)
    angle = radians(yaw)
    rotation = np.array([[cos(angle), 0, sin(angle)], [0, 1, 0], [-sin(angle), 0, cos(angle)]], np.float32)
    center = np.array([sin(angle) * focus, 0, (1 - cos(angle)) * focus], np.float32)
    moved = (points * depth.ravel()[:, None] - center) @ rotation.T
    z = moved[:, 2]
    focal = optics.diagonal()[:2] * zoom
    screen = moved[:, :2] / np.maximum(z[:, None], .01) * focal + optics[:2, 2]
    screen *= [width / source_width, height / source_height]
    base = np.floor(screen).astype(np.int32)
    fractions = screen - base
    destinations, sources, weights = [], [], []
    for dx, dy in ((0, 0), (0, 1), (1, 0), (1, 1)):
        u, v = base[:, 0] + dx, base[:, 1] + dy
        weight = (fractions[:, 0] if dx else 1 - fractions[:, 0]) * (fractions[:, 1] if dy else 1 - fractions[:, 1])
        valid = (z > .01) & (u >= 0) & (u < width) & (v >= 0) & (v < height) & (weight >= .025)
        destinations.append(v[valid] * width + u[valid])
        sources.append(np.flatnonzero(valid))
        weights.append(weight[valid])
    destination, source, weight = (np.concatenate(parts) for parts in (destinations, sources, weights))
    size = height * width
    nearest = np.full(size, np.inf, dtype=np.float32)
    np.minimum.at(nearest, destination, z[source])
    front = z[source] <= nearest[destination] * 1.008
    destination, source, weight = destination[front], source[front], weight[front]
    coverage = np.bincount(destination, weight, minlength=size)
    covered = coverage > 0
    projected = np.zeros((size, 3), np.uint8)
    pixels = frame.reshape(-1, 3)
    for channel in range(3):
        totals = np.bincount(destination, weight * pixels[source, channel], minlength=size)
        projected[covered, channel] = np.rint(totals[covered] / coverage[covered])
    holes = (~covered).reshape(height, width).astype(np.uint8)
    result = cv2.inpaint(projected.reshape(height, width, 3), holes, 2.5, cv2.INPAINT_TELEA)
    if raster_scale != 1.:
        result = cv2.resize(result, (source_width, source_height), interpolation=cv2.INTER_LINEAR)
        holes = cv2.resize(holes, (source_width, source_height), interpolation=cv2.INTER_NEAREST)
    return result, holes


def frame_camera(source, output, weights, side, tight):
    cv2.setNumThreads(2)
    frame = cv2.imread(str(source))
    if frame is None:
        raise ValueError("The preceding frame could not be decoded")
    depth, optics = opening_depth(frame, weights)
    if not np.isfinite(depth).all():
        return {"status": "unverified", "reason": "The source depth contains nonfinite values"}
    # A median filter removes isolated depth spikes without merging the foremost surfaces.
    depth = cv2.medianBlur(np.maximum(depth.astype(np.float32), .08), 5)
    height, width = depth.shape
    center = np.s_[height // 3:height * 2 // 3, width // 3:width * 2 // 3]
    focus = float(np.median(depth[center]))

    def candidate(yaw, zoom):
        # Several input samples cover each output pixel. This closes splat gaps
        # on textured planes while preserving measurable scene parallax.
        image, holes = project_view(frame, depth, optics, focus, yaw, zoom, raster_scale=.67)
        unsupported = cv2.distanceTransform(holes, cv2.DIST_L2, 3) > 2.
        return float(unsupported[center].mean()), float(unsupported.mean()), yaw, zoom, image, float(holes.mean())

    zooms = (1.18, 1.28) if tight else (1.08, 1.16)
    signs = (side,) if side else (-1, 1)
    for turn in (15, 12, 9):
        options = (candidate(sign * turn, zoom) for sign in signs for zoom in zooms)
        central, uncovered, yaw, zoom, image, raw_uncovered = min(options, key=lambda item: (item[0], item[1]))
        if central <= .14 and uncovered <= .20:
            if not cv2.imwrite(str(output), image):
                raise OSError("Could not write the camera guide")
            return {"status": "guide_ready", "yaw_degrees": yaw, "zoom": zoom, "raw_uncovered_fraction": raw_uncovered,
                    "uncovered_fraction": uncovered, "central_uncovered_fraction": central}
    return {"status": "unverified", "uncovered_fraction": uncovered, "central_uncovered_fraction": central}


def prepare_camera_guide(folder, source, settings, python, device, shot):
    weights = settings.get("depth_model")
    if not weights or not Path(weights).is_dir() or not python:
        return None
    description = shot["framing"]
    left = bool(re.search(r"camera left|from the left|机位在左|从左侧", description, re.I))
    right = bool(re.search(r"camera right|from the right|机位在右|从右侧", description, re.I))
    side = int(right) - int(left)
    tight = shot["camera"] in {"detail", "reaction"}
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    output, report = folder / "view.png", folder / "guide.json"
    signature = {"source_sha256": media_hash(source), "side": side, "tight": tight, "weights": str(weights),
                 "raster_scale": .67}
    if report.is_file():
        saved = read(report)
        if saved["input"] == signature:
            return output if saved["status"] == "guide_ready" and output.is_file() else None
    with TemporaryDirectory(dir=folder, prefix=".camera-projection-") as temp:
        picture, evidence = Path(temp) / output.name, Path(temp) / report.name
        env = {**os.environ, "CUDA_VISIBLE_DEVICES": device} if device is not None else None
        try:
            subprocess.run([python, "-m", "drama.camera_guide", str(source), str(weights), str(picture),
                            str(evidence), str(side), *(["--tight"] if tight else [])],
                           cwd=Path(__file__).resolve().parents[1], env=env, timeout=95, check=True, capture_output=True)
        except (OSError, subprocess.SubprocessError) as error:
            result = {"status": "unverified", "reason": type(error).__name__}
        else:
            result = read(evidence)
            if result["status"] == "guide_ready":
                picture.replace(output)
        write(report, {"input": signature, **result})
    return output if result["status"] == "guide_ready" else None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "weights", "output", "report"):
        parser.add_argument(name, type=Path)
    parser.add_argument("side", type=int, choices=(-1, 0, 1))
    parser.add_argument("--tight", action="store_true")
    args = parser.parse_args()
    write(args.report, frame_camera(args.source, args.output, args.weights, args.side, args.tight))
