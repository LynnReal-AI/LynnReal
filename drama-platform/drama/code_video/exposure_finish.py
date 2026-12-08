"""Smooth brief terminal codec pulses in a finished DiT edit."""

from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from .scene_program import FPS, save
from .detailed_film import digest, inspect


def pulse_correction(gray, end):
    left = gray[:5].mean(axis=0)
    right = gray[-2:].mean(axis=0)
    luma = gray.mean(axis=(1, 2))
    endpoints = (luma[:5].mean(), luma[-2:].mean())
    high, low = luma[5] - max(endpoints), min(endpoints) - luma[5]
    sign = 1 if high >= low else -1
    if np.ptp(luma[:5]) > 3 or max(high, low) < 8 or sign * (luma[5] - luma[6]) <= 0:
        return {}
    result = {}
    for index in range(5, 9):
        fraction = (index-4)/5
        predicted = (1-fraction)*left + fraction*right
        excess = float(np.median(gray[index]-predicted))
        if sign * excess >= 1.5:
            result[end-10+index] = round(excess, 3)
    return result


def measure(video, bounds, ffmpeg):
    frames = [index for start, end in zip(bounds, bounds[1:]) if end-start >= 10
              for index in range(end-10, end)]
    selector = '+'.join(f'eq(n\\,{frame})' for frame in frames)
    raw = subprocess.check_output([ffmpeg, '-nostdin', '-v', 'error', '-threads', '2', '-i', str(video),
                                   '-vf', f'select={selector},scale=192:108:flags=area,format=gray',
                                   '-fps_mode', 'passthrough', '-an', '-f', 'rawvideo', '-'], timeout=120)
    observations = np.frombuffer(raw, dtype=np.uint8).reshape(len(frames), 108, 192)
    samples = dict(zip(frames, observations, strict=True))
    result = {}
    for start, end in zip(bounds, bounds[1:]):
        if end-start >= 10:
            group = np.asarray([samples[i] for i in range(end-10, end)], dtype=np.float32)
            result.update(pulse_correction(group, end))
    return result


def finish(source, target, film, ffmpeg, ffprobe, *, planned_light_change=False):
    if film['sha256'] != digest(source):
        raise ValueError('The finished video does not match its cut timeline')
    bounds = [0, *film['cut_frames'], film['total_frames']]
    corrections = {} if planned_light_change else measure(source, bounds, ffmpeg)
    before = {item['codec_type']: item for item in inspect(ffprobe, source)}
    if (int(before['video']['nb_frames']) != film['total_frames'] or
            any(abs(float(stream['duration']) - film['total_frames'] / FPS) > .042 for stream in before.values())):
        raise ValueError('The finished video and audio must match the storyboard duration')
    with TemporaryDirectory(dir=target.parent, prefix='.exposure-') as folder:
        pending = Path(folder)/'film.mp4'
        if corrections:
            brightness = '+'.join(f'({-excess/255:.8f})*eq(n,{frame})' for frame, excess in corrections.items())
            subprocess.run([ffmpeg, '-nostdin', '-v', 'error', '-threads', '2', '-i', str(source),
                            '-map', '0:v:0', '-map', '0:a:0', '-vf', f"eq=brightness='{brightness}':eval=frame",
                            '-c:v', 'libx264', '-preset', 'fast', '-crf', '15', '-pix_fmt', 'yuv420p',
                            '-threads', '4', '-c:a', 'copy', '-movflags', '+faststart', str(pending)],
                           check=True, timeout=120)
        else:
            try:
                pending.hardlink_to(source)
            except OSError:
                shutil.copyfile(source, pending)
        after = {item['codec_type']: item for item in inspect(ffprobe, pending)}
        if any(before['video'][key] != after['video'][key] for key in ('width', 'height', 'nb_frames', 'avg_frame_rate')):
            raise ValueError('Exposure processing changed the video timeline')
        if before['audio'] != after['audio']:
            raise ValueError('Exposure processing changed the audio stream metadata')
        remaining = measure(pending, bounds, ffmpeg) if corrections else {}
        if remaining:
            raise ValueError(f'A closing pulse still appears after correction: {remaining}')
        pending.replace(target)
    save(target.with_suffix('.json'), {**film, 'sha256': digest(target), 'source_sha256': digest(source),
                                      'terminal_luma_corrections': corrections, 'media': after})
