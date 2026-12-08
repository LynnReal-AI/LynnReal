"""Frame an editorial insert from the accepted master performance."""

from math import ceil, floor


def normalize_coverage(candidate, shot):
    if not isinstance(candidate, dict) or candidate.get("use") is not True:
        return None
    start, end = candidate.get("start"), candidate.get("end")
    if type(start) not in (int, float) or type(end) not in (int, float):
        return None
    whole = shot.get("editorial_framing", {}).get("whole_take")
    valid = (start == 0 and end == shot["seconds"] if whole
             else .5 <= start < end <= shot["seconds"] - .5 and .75 <= end - start <= 3.5)
    if not valid:
        return None
    first, last = ceil(start * 24), floor(end * 24)
    if last - first < 18:
        return None
    lines = shot.get("dialogue") or []
    if not isinstance(lines, list) or any(first < ceil(line["end"] * 24) + 6
                                          and last > floor(line["start"] * 24) - 6 for line in lines):
        return None
    bounds = candidate.get("bounds")
    if (not isinstance(bounds, list) or len(bounds) != 4
            or any(type(value) not in (int, float) or not 0 <= value <= 1 for value in bounds)):
        return None
    left, top, right, bottom = bounds
    reason = candidate.get("reason", "")
    if left >= right or top >= bottom or not isinstance(reason, str) or not reason.strip():
        return None
    size = max(right - left, bottom - top) + .06
    sizes = (.52, .60, .68, .76, .84) if whole else (.68, .76, .84)
    fraction = next((value for value in sizes if size <= value), None)
    if fraction is None:
        return None
    x = min(1 - fraction, max(0., (left + right - fraction) / 2))
    y = min(1 - fraction, max(0., (top + bottom - fraction) / 2))
    return {"frames": [first, last], "crop": [fraction, round(x, 5), round(y, 5)], "reason": reason.strip()[:240]}


def coverage_graph(graph, inserts, width, height):
    heads = []
    for index, cue in sorted(inserts.items()):
        input_label, output = f"[{index}:v]", f"[coverage{index}]"
        before, middle, after = (f"[cov{index}{name}]" for name in ("wide1", "tight", "wide2"))
        first, last = cue["frames"]
        fraction, x, y = cue["crop"]
        crop = (f"crop=trunc(iw*{fraction}/2)*2:trunc(ih*{fraction}/2)*2:"
                f"trunc(iw*{x}/2)*2:trunc(ih*{y}/2)*2,scale={width}:{height}:flags=bicubic,setsar=1")
        a, b, c = (f"[cov{index}{part}]" for part in ("a", "b", "c"))
        heads.extend((f"{input_label}split=3{before}{middle}{after}",
                      f"{before}trim=end_frame={first},setpts=PTS-STARTPTS,setsar=1{a}",
                      f"{middle}trim=start_frame={first}:end_frame={last},setpts=PTS-STARTPTS,{crop}{b}",
                      f"{after}trim=start_frame={last},setpts=PTS-STARTPTS,setsar=1{c}",
                      f"{a}{b}{c}concat=n=3:v=1:a=0,setpts=N/(24*TB){output}"))
        graph = graph.replace(input_label, output, 1)
    return ";".join([*heads, graph])
