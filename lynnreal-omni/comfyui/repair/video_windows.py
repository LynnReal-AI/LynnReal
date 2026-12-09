"""Prepare frame-aligned 24 fps windows and put them back on the source timeline."""

from dataclasses import dataclass
from fractions import Fraction
import json
from pathlib import Path
import subprocess


WIDTH, HEIGHT, FPS = 1920, 1080, 24
WINDOW, OVERLAP = 48, 8
FFMPEG = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-y"]


@dataclass(frozen=True)
class Window:
    start: int
    end: int
    keep_start: int
    keep_end: int


def streams(path):
    command = ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)]
    return json.loads(subprocess.check_output(command))["streams"]


def probe(path):
    tracks = streams(path)
    video = next((track for track in tracks if track["codec_type"] == "video"), None)
    if video is None or min(video["width"], video["height"]) < 32:
        raise ValueError("The input must contain a video stream at least 32 pixels wide and high")
    return video, next((track for track in tracks if track["codec_type"] == "audio"), None)


def picture_rect(video):
    width, height = video["width"], video["height"]
    sar = Fraction(video.get("sample_aspect_ratio", "1:1").replace(":", "/").replace("N/A", "1"))
    aspect = Fraction(width, height) * (sar or 1)
    turn = next((s["rotation"] for s in video.get("side_data_list", []) if "rotation" in s), 0)
    if turn % 180:
        aspect = 1 / aspect
    active_width = min(WIDTH, round(HEIGHT * aspect / 2) * 2)
    active_height = min(HEIGHT, round(WIDTH / aspect / 2) * 2)
    if min(active_width, active_height) < 2:
        raise ValueError("Display aspect ratio is too extreme for the 1080p canvas")
    return active_width, active_height, (WIDTH - active_width) // 4 * 2, (HEIGHT - active_height) // 4 * 2


def normalize(source, video, scratch):
    rect = picture_rect(video)
    square = video.get("sample_aspect_ratio", "1:1") in ("1:1", "N/A")
    rotated = any(s.get("rotation", 0) for s in video.get("side_data_list", []))
    at_24 = all(Fraction(video.get(key, "0/1").replace("0/0", "0/1")) == FPS
                for key in ("avg_frame_rate", "r_frame_rate"))
    count = video.get("nb_frames", "N/A")
    if (rect == (WIDTH, HEIGHT, 0, 0) and square and not rotated and at_24
            and count.isdigit() and float(video.get("start_time", 0)) == 0):
        return source, int(count), rect
    width, height, x, y = rect
    transform = (f"fps={FPS},scale={width}:{height}:flags=lanczos,setsar=1,"
                 f"pad={WIDTH}:{HEIGHT}:{x}:{y}:black")
    output = scratch / "normalized.mp4"
    subprocess.run(FFMPEG + ["-threads", "2", "-i", str(source), "-map", "0:v:0", "-an",
                             "-filter_threads", "2", "-vf", transform, "-c:v", "libx264rgb",
                             "-crf", "0", "-preset", "fast", "-threads", "4", str(output)], check=True)
    return output, int(probe(output)[0]["nb_frames"]), rect


def plan(frame_count, cuts):
    if frame_count < 2:
        raise ValueError("At least two video frames are required at 24 fps")
    if cuts != sorted(set(cuts)) or any(not 0 < cut < frame_count for cut in cuts):
        raise ValueError("Shot cuts must be increasing frame indices inside the 24 fps timeline")
    boundaries = [0, *cuts, frame_count]
    for first, last in zip(boundaries, boundaries[1:]):
        starts = [first]
        while starts[-1] + WINDOW < last:
            starts.append(min(starts[-1] + WINDOW - OVERLAP, last - WINDOW))
        ends = [min(start + WINDOW, last) for start in starts]
        joins = [first, *((left + right) // 2 for left, right in zip(ends, starts[1:])), last]
        for i, (start, end) in enumerate(zip(starts, ends, strict=True)):
            yield Window(start, end, joins[i] - start, joins[i + 1] - start)


def cut_reference(source, window, output, frame_count):
    if window.start == 0 and window.end == frame_count == WINDOW:
        return source
    # An integer-second seek stays on the normalized clock. Trim the residual by frame index.
    second = window.start // FPS
    origin = second * FPS
    # Restore the filter-link frame rate after setpts, before tpad uses it
    # to timestamp cloned frames. The encoder clock alone is insufficient.
    transform = (f"trim=start_frame={window.start-origin}:end_frame={window.end-origin},"
                 f"setpts=PTS-STARTPTS,fps={FPS},"
                 f"tpad=stop_mode=clone:stop={WINDOW-window.end+window.start}")
    subprocess.run(FFMPEG + ["-ss", str(second), "-threads", "2", "-i", str(source),
                             "-map", "0:v:0", "-an", "-filter_threads", "2", "-vf", transform,
                             "-r", str(FPS), "-fps_mode", "cfr",
                             "-frames:v", str(WINDOW), "-c:v", "libx264rgb", "-crf", "0",
                             "-preset", "fast", "-threads", "4", str(output)], check=True)
    check_clock(output, WINDOW)
    return output


def check_clock(path, expected_frames):
    video, _ = probe(path)
    if int(video["nb_frames"]) != expected_frames or Fraction(video["avg_frame_rate"]) != FPS:
        raise ValueError(f"Unexpected output timing in {path}: "
                         f"{video.get('nb_frames')} frames at {video.get('avg_frame_rate')} fps; "
                         f"expected {expected_frames} frames at {FPS} fps")
    return video


def trim_render(source, window, rect, output):
    if (window.keep_start, window.keep_end, rect) == (0, WINDOW, (WIDTH, HEIGHT, 0, 0)):
        return source
    start, stop = window.keep_start, window.keep_end
    transform = f"trim=start_frame={start}:end_frame={stop},setpts=PTS-STARTPTS"
    if rect != (WIDTH, HEIGHT, 0, 0):
        width, height, x, y = rect
        transform += f",crop={width}:{height}:{x}:{y},pad={WIDTH}:{HEIGHT}:{x}:{y}:black"
    subprocess.run(FFMPEG + ["-threads", "2", "-i", str(source), "-an", "-filter_threads", "2",
                             "-vf", transform, "-r", str(FPS), "-fps_mode", "cfr",
                             "-c:v", "libx264", "-crf", "18", "-preset", "fast",
                             "-pix_fmt", "yuv420p", "-threads", "4", str(output)], check=True)
    check_clock(output, stop - start)
    return output


def mux(segments, source, audio, frame_count, output, scratch):
    playlist = scratch / "concat.txt"
    # Segment filenames are generated internally and are relative to this file.
    playlist.write_text("".join(f"file '{path.name}'\n" for path in segments))
    pending = scratch / "combined.mp4"
    command = FFMPEG + ["-f", "concat", "-i", str(playlist), "-i", str(source),
                        "-map", "0:v:0", "-map", "1:a:0?", "-c:v", "copy",
                        "-c:a", "copy" if audio is None or audio["codec_name"] == "aac" else "aac",
                        "-t", f"{frame_count/FPS:.9f}", "-movflags", "+faststart", str(pending)]
    subprocess.run(command, check=True)
    video = check_clock(pending, frame_count)
    if (video["width"], video["height"]) != (WIDTH, HEIGHT):
        raise ValueError("Expected a 1920×1080 output")
    pending.replace(output)
