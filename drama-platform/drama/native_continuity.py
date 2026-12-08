"""Check occupied stations in rendered frames, independently of the pinned opening."""

import argparse
from pathlib import Path

from .geometry_review import cv2, decoded_frames, projected_actor_stations, shared_view
from .person_geometry import person_boxes
from .state import write


def compare_station_samples(frames, boxes, expected):
    first, *others = frames
    before, *rest = boxes
    if len(before) != expected:
        return {"status": "unverified", "reason": "Expected cast could not be identified in the opening"}
    rows = []
    source_people = [{"box": box} for box in before]
    for frame, people in zip(others, rest, strict=True):
        registration = shared_view(first, frame, before_people=source_people,
                                   after_people=[{"box": box} for box in people])
        found = len(people)
        status = "unverified"
        if registration["status"] == "confirmed":
            if found != expected:
                status = "cast_changed"
            else:
                positions = projected_actor_stations(first, frame, None, None, before, people, registration)
                status = "station_changed" if positions["status"] == "drift" else positions["status"]
        elif registration["status"] == "drift":
            status = "set_shifted"
        rows.append({"status": status, "people": found, "landmarks": registration["status"]})
    evidence = {kind: sum(row["status"] == kind for row in rows)
                for kind in ("cast_changed", "station_changed", "set_shifted")}
    faults = {kind: count for kind, count in evidence.items() if count >= 2}
    status = "drift" if faults else "confirmed" if all(row["status"] == "confirmed" for row in rows) else "unverified"
    return {"status": status, "samples": rows, "faults": faults}


def inspect_take(ffmpeg, clip, detector, frames, expected):
    # Include separated instants across the take and omit the copied first frame.
    cv2.setNumThreads(2)
    indexes = [6, round(frames * .28), round(frames * .59), frames - 6]
    pictures = decoded_frames(ffmpeg, clip, indexes)
    times = [pictures[index] for index in indexes]
    boxes = person_boxes(times, detector)
    return {**compare_station_samples(times, boxes, expected), "frames": indexes}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ffmpeg")
    p.add_argument("clip", type=Path)
    p.add_argument("detector", type=Path)
    p.add_argument("frames", type=int)
    p.add_argument("actors", type=int)
    p.add_argument("report", type=Path)
    args = p.parse_args()
    write(args.report, inspect_take(args.ffmpeg, args.clip, args.detector, args.frames, args.actors))
