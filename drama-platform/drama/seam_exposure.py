"""Match verified scene surfaces across native take boundaries."""

import cv2
import numpy as np

from .geometry_review import decoded_frames, static_matches
from .media import LIGHT_CHANGE


ZERO = np.zeros(3)
LIMITS = np.array([22., 9., 9.])


def patch_offsets(reference, incoming, x, y, inliers):
    """Aggregate per-channel change over spatially distributed set patches."""
    if inliers is None:
        return None
    keep = inliers.ravel().astype(bool)
    if keep.sum() < 22 or keep.mean() < .42:
        return None
    height, width = reference.shape[:2]
    a, b = reference, incoming
    regions = {}
    for (u, v), (s, t) in zip(np.rint(x[keep]).astype(int), np.rint(y[keep]).astype(int), strict=True):
        if min(u, s, v, t) < 4 or max(u, s) >= width - 4 or max(v, t) >= height - 4:
            continue
        before, after = a[v, u], b[t, s]
        if min(before[0], after[0]) < 12 or max(before[0], after[0]) > 242:
            continue
        tile = (u * 4 // width, v * 3 // height)
        regions.setdefault(tile, []).append(before - after)
    patches = [np.median(values, axis=0) for values in regions.values() if len(values) >= 3]
    if len(patches) < 4:
        return None
    residuals = np.stack(patches)
    offset = np.median(residuals, axis=0)
    dispersion = np.quantile(np.abs(residuals - offset), .75, axis=0)
    if np.any(dispersion > [7., 5., 5.]):
        return None
    return offset, len(patches)



def surface_offsets(reference, incoming):
    """Measure Y, Cr and Cb on surfaces shared by the two camera views."""
    x, y = static_matches(reference, incoming, [], [])
    if len(x) < 24:
        return None
    height = reference.shape[0]
    a, b = (cv2.GaussianBlur(cv2.cvtColor(frame, cv2.COLOR_BGR2YCrCb).astype(np.float32), (0, 0), 2.)
            for frame in (reference, incoming))
    _, inliers = cv2.findHomography(x, y, cv2.RANSAC, max(2.5, height * .007))
    if measured := patch_offsets(a, b, x, y, inliers):
        return measured
    # A new camera sees landmarks at different depths. The epipolar fit
    # keeps those correspondences where a single planar fit discards them.
    _, inliers = cv2.findFundamentalMat(x, y, cv2.USAC_MAGSAC, max(2., height * .0046), .995, 1000)
    return patch_offsets(a, b, x, y, inliers)


def steady_offset(samples):
    tail = [offset for frame, offset in samples if frame >= 10]
    return np.median(tail, axis=0) if len(tail) >= 2 else None


def color_change(left, right):
    measurable = all((shot.get("scene_blocking") or {}).get("fixed_set", True) for shot in (left, right))
    return left["location"] != right["location"] or right["transition"] == "time_jump" or not measurable or any(
        LIGHT_CHANGE.search(line) for shot in (left, right)
        for line in (shot.get("action", ""), shot.get("framing", ""), shot.get("camera_move", ""))
    )


def flash_offsets(frames, *, outgoing=False):
    """Find short exposure pulses within one camera's boundary frames."""
    keys = sorted(frames)
    images = np.stack([
        cv2.cvtColor(cv2.resize(frames[key], (192, 108), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2YCrCb)
        for key in keys
    ]).astype(np.float32)
    stable = images[:3] if outgoing else images[-3:]
    reference = np.median(stable, axis=0)
    if np.max(np.mean(np.abs(stable[..., 0] - reference[..., 0]), axis=(1, 2))) > 5.:
        return {}
    measured = {}
    for key, image in zip(keys, images, strict=True):
        difference = reference - image
        tiles = difference.reshape(3, 36, 4, 48, 3)
        patch_offsets = np.median(tiles, axis=(1, 3)).reshape(-1, 3)
        offset = np.median(patch_offsets, axis=0)
        # A lighting pulse changes most regions equally. Moving actors or a
        # genuinely different composition leave unmatched local detail.
        if (abs(offset[0]) >= 8. and np.quantile(np.abs(patch_offsets[:, 0] - offset[0]), .8) <= 4.
                and np.quantile(np.abs(difference[..., 0] - offset[0]), .75) <= 8.):
            measured[key] = offset
    return measured if len(measured) <= 4 else {}


def head_curve(values, pulses, bias):
    stable = [(frame, offset) for frame, offset in values if frame not in pulses]
    settled = steady_offset(stable)
    if settled is None or len(stable) < 3:
        if not pulses:
            return None
        stable = [(0, ZERO), (24, ZERO)]
        settled = ZERO
        bias = ZERO
    settled = np.clip(settled + bias, -LIMITS, LIMITS)
    anchors = {0: stable[0][1] + bias, **{frame: offset + bias for frame, offset in stable}, 24: settled}
    base_frames = sorted(anchors)
    curve = np.stack([anchors[frame] for frame in base_frames])
    frames = sorted(set([*base_frames, *(frame + delta for frame in pulses for delta in (-1, 0, 1)
                                          if 0 <= frame + delta < 24)]))
    points = []
    for frame in frames:
        reference = np.array([np.interp(frame, base_frames, curve[:, channel]) for channel in range(3)])
        shift = np.clip(reference + pulses.get(frame, ZERO), -LIMITS, LIMITS)
        points.append([frame, *shift.round(2)])
    if not np.any(np.abs(np.asarray(points)[:, 1:]) >= [1.75, 1.6, 1.6]):
        return None
    return {"head": points, "steady": settled.round(2).tolist()}


def sample_surface_offsets(reference, head, frames):
    values, evidence = [], []
    for frame in frames:
        if result := surface_offsets(reference, head[frame]):
            offset, tiles = result
            values.append((frame, offset))
            evidence.append({"frame": frame, "raw_offset_y_cr_cb": offset.round(2).tolist(), "regions": tiles})
    return values, evidence


def combine_boundary_colors(anchored, outgoing, bias):
    """Match the cut itself, then settle onto the continuous scene's color."""
    colors = dict(anchored)
    indices = sorted(colors)
    levels = np.stack([colors[frame] for frame in indices])
    for frame, offset in outgoing:
        steady = np.array([np.interp(frame, indices, levels[:, channel]) for channel in range(3)])
        weight = max(0., 1. - frame / 12.)
        colors[frame] = (1. - weight) * steady + weight * (offset + bias)
    return sorted(colors.items())


def measurements(ffmpeg, folder, takes, plan):
    """Grade same-set cuts and detect bright or dark frames around their edges."""
    cv2.setNumThreads(2)
    results, grades = [], {}
    previous = anchor = None
    shots = plan["shots"]
    for take in takes:
        number = take["number"]
        path = folder / f"shot{number:02d}" / take.get("edited_file", "video.mp4")
        count = 24 * take["seconds"]
        shot = shots[take["shots"][0] - 1]
        same_light = previous is not None and take.get("linked_to_previous") and not color_change(previous[0], shot)
        if not same_light:
            anchor = None
        else:
            _, earlier, outgoing_path, previous_count = previous
            last = previous_count - 8
            left = decoded_frames(ffmpeg, outgoing_path, list(range(last, previous_count)))
            reference = left[last]
            bias = np.asarray(grades.get(earlier, {}).get("steady", ZERO))
            comparisons = (0, 2, 5, 10, 16, 24)
            head = decoded_frames(ffmpeg, path, sorted(set((*range(8), *comparisons))))
            if anchor is None:
                index = min(24, previous_count - 1)
                anchor = earlier, decoded_frames(ffmpeg, outgoing_path, [index])[index]
            anchor_take, scene_reference = anchor
            incoming_pulses = flash_offsets({frame: head[frame] for frame in range(8)})
            outgoing_pulses = flash_offsets(left, outgoing=True)
            values, evidence = sample_surface_offsets(scene_reference, head, comparisons)
            # Keep illumination anchored when returning to an earlier camera.
            # Only use the outgoing take's grade if it shares more usable surfaces.
            reliable = len(values) >= 3 and steady_offset(values) is not None
            cut_evidence = []
            if reliable:
                grade_bias, color_reference = ZERO, anchor_take
                if anchor_take != earlier:
                    nearby, cut_evidence = sample_surface_offsets(reference, head, comparisons[:3])
                    values = combine_boundary_colors(values, nearby, bias)
            else:
                values, evidence = sample_surface_offsets(reference, head, comparisons)
                grade_bias, color_reference = bias, earlier
            row = {"shot": shot["number"], "reference_take": color_reference,
                   "samples": evidence, "status": "unverified"}
            if cut_evidence:
                row["previous_take_samples"] = cut_evidence
            if grade := head_curve(values, incoming_pulses, grade_bias):
                grades[number] = grade
                row.update(status="matched", steady_offset_y_cr_cb=grade["steady"])
            elif len(values) >= 3 and steady_offset(values) is not None:
                row["status"] = "measured"
            if incoming_pulses:
                row["incoming_flash_frames"] = {frame: round(float(shift[0]), 2) for frame, shift in incoming_pulses.items()}
            if outgoing_pulses:
                points = [[frame, *np.clip(bias + outgoing_pulses.get(frame, ZERO), -LIMITS, LIMITS).round(2)]
                          for frame in left]
                grades.setdefault(earlier, {"head": [], "steady": bias.tolist()})["tail"] = points
                row["outgoing_flash_frames"] = {frame: round(float(shift[0]), 2) for frame, shift in outgoing_pulses.items()}
            else:
                tail = [surface_offsets(reference, left[frame]) for frame in (previous_count - 3, previous_count - 1)]
                if all(point is not None for point in tail) and max(abs(point[0][0]) for point in tail) >= 8:
                    first, final = (np.clip(point[0] + bias, -LIMITS, LIMITS) for point in tail)
                    grades.setdefault(earlier, {"head": [], "steady": bias.tolist()})["tail"] = [
                        [last, *bias], [previous_count - 3, *first], [previous_count - 1, *final],
                    ]
                    row["outgoing_flash_offset_y"] = round(float(final[0] - bias[0]), 2)
            results.append(row)
        previous = (shots[take["shots"][-1] - 1], number, path, count)
    return grades, results


def exposure_filter(grade, frames, input_label, output_label):
    """Grade the short boundary ramps in YUV and use a static LUT for the interior."""
    head, tail = grade.get("head", []), grade.get("tail", [])
    if not (head or tail):
        return [f"{input_label}null{output_label}"]
    tag = output_label.strip("[]")
    parts, labels = [], []
    start_middle, end_middle = (head[-1][0] if head else 0), (tail[0][0] if tail else frames)

    def expression(points, channel, first):
        value = str(points[-1][channel])
        for left, right in reversed(list(zip(points, points[1:]))):
            start, end = left[0] - first, right[0] - first
            delta = (right[channel] - left[channel]) / (end - start)
            value = f"if(lt(N,{end}),{left[channel]}+({delta:.6f})*(N-{start}),{value})"
        return value

    def levels(value, addition, ceiling):
        return f"clip({value}+({addition})*clip(min({value}-16,{ceiling}-{value})/16,0,1),16,{ceiling})"

    def segment(first, last, points):
        index = len(parts)
        source, output = f"[{tag}in{index}]", f"[{tag}out{index}]"
        labels.append((source, output))
        order = ((1, 219, 235, "y", "lum"), (3, 224, 240, "u", "cb"), (2, 224, 240, "v", "cr"))
        if points:
            color = ":".join(
                f"{key}='{levels(key + '(X,Y)', expression(points, channel, first) + f'*{scale}/255', ceiling)}'"
                for channel, scale, ceiling, _, key in order)
            operator = f"geq={color}"
        else:
            bias = [0, *grade["steady"]]
            color = ":".join(f"{key}='{levels('val', str(bias[channel] * scale / 255), ceiling)}'"
                             for channel, scale, ceiling, key, _ in order)
            operator = f"lutyuv={color}"
        parts.append(f"{source}trim=start_frame={first}:end_frame={last},setpts=PTS-STARTPTS,{operator}{output}")

    if head:
        segment(0, start_middle, head)
    segment(start_middle, end_middle, None)
    if tail:
        segment(end_middle, frames, tail)
    return [f"{input_label}split={len(parts)}" + "".join(a for a, _ in labels), *parts,
            "".join(b for _, b in labels) + f"concat=n={len(parts)}:v=1:a=0,setpts=N/(24*TB){output_label}"]
