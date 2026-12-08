"""Prevent repeated generations from accumulating contrast on a registered set."""

import argparse
from pathlib import Path

import numpy as np

from .geometry_review import background_mask, cv2, shared_view
from .person_geometry import person_boxes
from .state import write


def luma(image):
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32)


def surface_mask(reference, current, reference_boxes, current_boxes, safe_in_frame):
    before, after = ([{"box": box} for box in items] for items in (reference_boxes, current_boxes))
    registration = shared_view(reference, current, before_people=before, after_people=after)
    if registration["status"] != "confirmed":
        return registration, None, None
    height, width = current.shape[:2]
    transform = np.asarray(registration["observed_transform"])
    aligned = cv2.warpAffine(reference, transform, (width, height), flags=cv2.INTER_LINEAR)
    visible = cv2.warpAffine(background_mask(reference, before), transform, (width, height),
                             flags=cv2.INTER_NEAREST) & background_mask(current, after)
    top = np.zeros((height, width), dtype=np.uint8)
    for first_x, first_y, last_x, last_y in safe_in_frame or ((0., 0., 1., .58),):
        x0, y0, x1, y1 = (round(fraction * size) for fraction, size in
                          zip((first_x, first_y, last_x, last_y), (width, height, width, height), strict=True))
        if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
            raise ValueError("The static surface selection is outside the camera frame")
        top[y0:y1, x0:x1] = 255
    soft_before = cv2.GaussianBlur(luma(aligned), (0, 0), 4.)
    soft_after = cv2.GaussianBlur(luma(current), (0, 0), 4.)
    common = (visible & top) != 0
    if np.count_nonzero(common) < 2048:
        return registration, None, None
    reference_median = np.median(soft_before[common])
    current_median = np.median(soft_after[common])
    light_shift = np.clip(current_median - reference_median, -8, 8)
    diff = soft_after - soft_before - light_shift
    # A surface whose broad shading or layout changed is not a texture reference.
    visible &= top & np.where(np.abs(diff) <= 18, 255, 0).astype(np.uint8)
    visible = cv2.erode(visible, np.ones((7, 7), np.uint8))
    return registration, visible, aligned


def rms(array):
    return float(np.sqrt(np.mean(np.square(array))))


def highpass(image):
    return image - cv2.GaussianBlur(image, (0, 0), .9)


def local_band_gain(reference, current, weights, coverage, window):
    energy = [np.maximum(cv2.boxFilter(band * band * weights, -1, window), 0.) / np.maximum(coverage, .01)
              for band in (reference, current)]
    ratio = np.sqrt(energy[1]) / np.maximum(np.sqrt(energy[0]), .45)
    # Fade the response near moving subjects, or where too little of the wall is visible.
    support = np.clip((coverage - .35) / .30, 0, 1)
    gain = np.clip(1. - 1.13 / np.maximum(ratio, 1.), 0., .65)
    return gain * support


def inspect(reference, current, reference_boxes, current_boxes, safe_in_frame):
    registration, mask, aligned = surface_mask(reference, current, reference_boxes, current_boxes, safe_in_frame)
    if mask is None or np.count_nonzero(mask) < 2048:
        return {"status": "unverified", "registration": registration}, None, None
    selected = mask != 0
    baseline, observed = luma(aligned), luma(current)
    before, after = [rms(highpass(image)[selected]) for image in (baseline, observed)]
    texture = {"status": "measured", "high_band_rms": after, "reference_high_band_rms": before,
               "high_band_ratio": after / max(before, .01), "visible_pixels": int(np.count_nonzero(mask)),
               "registration": registration}
    return texture, mask, aligned


def prepare(reference, image, reference_boxes, boxes, regions):
    measurement, mask, aligned = inspect(reference, image, reference_boxes, boxes, regions)
    if mask is None:
        return image.copy(), {**measurement, "applied": False}
    baseline, observed = luma(aligned), luma(image)
    selected = mask != 0
    smooth = [(layer, *(cv2.GaussianBlur(layer, (0, 0), scale) for scale in (.9, 2.4, 5.)))
              for layer in (baseline, observed)]
    bands = [[a - b for a, b in zip(levels, levels[1:])] for levels in smooth]
    pairs = list(zip(*bands, strict=True))
    for name, (target, actual) in zip(("medium", "coarse"), pairs[1:], strict=True):
        measurement[f"{name}_band_ratio"] = rms(actual[selected]) / max(rms(target[selected]), .35)
    weight = np.clip(cv2.distanceTransform(mask, cv2.DIST_L2, 3) / 8., 0, 1)
    # Compare neighborhoods so a rough wall does not soften an unchanged door or window.
    side = max(15, (image.shape[0] // 10) | 1)
    window = (side, side)
    weights = selected.astype(np.float32)
    coverage = cv2.boxFilter(weights, -1, window)
    filtered = sum(local_band_gain(target, actual, weights, coverage, window) * actual
                   for target, actual in pairs)
    correction = np.clip(-weight * filtered, -16, 16)
    result = np.uint8(np.clip(np.rint(image + correction[..., None]), 0, 255))
    changed = int(np.any(image != result, axis=2).sum())
    return result, {**measurement, "applied": bool(changed), "changed_pixels": changed,
                    "prepared_high_band_rms": rms(highpass(luma(result))[selected])}


def stabilize_opening(reference, current, output, regions, checkpoint, expected_cast, *,
                      reference_cast=None, detector=None, alternate_views=()):
    frame = cv2.imread(str(current))
    if frame is None:
        raise OSError("A set reference could not be decoded")
    views = [(reference, reference_cast), *alternate_views]
    candidates = [(index, pixels, cast) for index, (path, cast) in enumerate(views)
                  if (pixels := cv2.imread(str(path))) is not None and pixels.shape == frame.shape]
    if not candidates:
        return {"status": "unverified", "applied": False, "reason": "The reference canvases differ"}
    *earlier, after = person_boxes([*(pixels for _, pixels, _ in candidates), frame], checkpoint, detector=detector)
    if reference_cast is None and not regions:
        reference_cast = expected_cast
    if len(after) != expected_cast:
        return {"status": "unverified", "applied": False, "reason": "The opening cast could not be isolated"}
    for (index, anchor, cast), before in zip(candidates, earlier, strict=True):
        count = reference_cast if index == 0 else cast
        if count is not None and count != len(before):
            continue
        image, receipt = prepare(anchor, frame, before, after, regions)
        if receipt["status"] != "measured":
            continue
        if receipt["applied"] and not cv2.imwrite(str(output), image):
            raise OSError("Could not write the stabilized opening reference")
        return {**receipt, "reference_index": index}
    return {"status": "unverified", "applied": False, "reason": "No trusted view registered the visible surfaces"}


def build_static_plate(reference, opening, reference_boxes, boxes):
    """Transfer only registered architecture outside the performance area."""
    regions = ((0., 0., 1., .57), (0., .57, .15, .82), (.86, .57, 1., .82))
    registration, mask, aligned = surface_mask(reference, opening, reference_boxes, boxes, regions)
    if mask is None:
        return None, None, {"status": "unverified", "registration": registration}
    height, width = mask.shape
    # Leave a margin around actors and their moving hands.
    for left, top, right, bottom in boxes:
        pad = max(round(width * .06), round(.42 * (right - left)))
        mask[max(0, round(top) - pad):min(height, round(bottom) + pad),
             max(0, round(left) - pad):min(width, round(right) + pad)] = 0
    selected = mask != 0
    # A very small patch can disappear when the video encoder downsamples its mask.
    fraction = float(selected.mean())
    if fraction < .04:
        return None, None, {"status": "unverified", "registration": registration, "fraction": fraction}
    weight = np.clip((cv2.distanceTransform(mask, cv2.DIST_L2, 3) - 4.) / 12., 0, 1)
    matte = np.uint8(np.rint(255 * weight))
    if cv2.resize(matte, (max(1, width // 32), max(1, height // 32)), interpolation=cv2.INTER_AREA).max() < 72:
        return None, None, {"status": "unverified", "registration": registration}
    plate = np.uint8(np.rint(opening * (1 - weight[..., None]) + aligned * weight[..., None]))
    return plate, matte, {"status": "confirmed", "registration": registration,
                          "fraction": float(matte.mean() / 255)}


def render_static_plate(reference, opening, output, mask, checkpoint, expected_cast):
    source, current = [cv2.imread(str(path)) for path in (reference, opening)]
    if source is None or current is None or source.shape != current.shape:
        return {"status": "unverified", "reason": "Different set reference canvases"}
    earlier, residents = person_boxes([source, current], checkpoint)
    if earlier or len(residents) != expected_cast:
        return {"status": "unverified", "reason": "The stationary architecture and cast could not be isolated",
                "detected_people": [len(earlier), len(residents)]}
    plate, matte, result = build_static_plate(source, current, earlier, residents)
    if plate is not None and (not cv2.imwrite(str(output), plate) or not cv2.imwrite(str(mask), matte)):
        raise OSError("Could not write the protected set surfaces")
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "current", "output", "report", "detector"):
        cli.add_argument(name, type=Path)
    cli.add_argument("cast", type=int)
    cli.add_argument("--reference-cast", type=int)
    cli.add_argument("--alternate-view", nargs=2, action="append", default=[])
    cli.add_argument("--static-mask", type=Path)
    args = cli.parse_args()
    if args.static_mask is not None:
        write(args.report, render_static_plate(args.reference, args.current, args.output, args.static_mask,
                                               args.detector, args.cast))
        raise SystemExit(0)
    alternate = [(Path(path), int(count)) for path, count in args.alternate_view]
    result = stabilize_opening(args.reference, args.current, args.output, None, args.detector, args.cast,
                               reference_cast=args.reference_cast, alternate_views=alternate)
    write(args.report, result)
