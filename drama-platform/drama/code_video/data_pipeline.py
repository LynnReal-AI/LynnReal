"""Compile reproducible Blender footage, ID planes and DiT inputs for each camera."""

from pathlib import Path
import subprocess

import numpy as np
from PIL import Image, ImageFilter

from .scene_program import FPS, save


HERE = Path(__file__).resolve().parent


def blender_command(blender, world, out, mode, height, engine, shot=None):
    command = [blender, '-b', '--disable-autoexec', '--python-exit-code', '2', '--python', str(HERE / 'render_stage.py'),
               '--', '--world', str(world), '--out', str(out), '--mode', mode,
               '--engine', engine, '--height', str(height)]
    if shot is not None:
        selected = [shot] if isinstance(shot, int) else shot
        for index in selected:
            command.extend(('--shot', str(index)))
    return command


def run_blender(blender, world, out, mode, height, engine, log, shot=None):
    with log.open('ab') as stream:
        subprocess.run(blender_command(blender, world, out, mode, height, engine, shot),
                       check=True, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
                       timeout=1800)


def encode_frames(ffmpeg, source, target):
    pending = target.with_stem(target.stem + '-pending')
    subprocess.run([ffmpeg, '-nostdin', '-hide_banner', '-loglevel', 'error', '-y',
                    '-framerate', str(FPS), '-i', str(source / '%04d.png'), '-an',
                    '-threads', '3', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '15',
                    '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(pending)],
                   check=True, timeout=120)
    pending.replace(target)


def pixels(path):
    with Image.open(path) as picture:
        return np.array(picture.convert('RGB'))


def decode_ids(rgb):
    high = rgb > 190
    return high[..., 0] + 2 * high[..., 1] + 4 * high[..., 2]


def shot_audit(label_folder, world, shot, out, *, prop_visibility=13):
    union = None
    visibility = []
    for index in range(shot['frames']):
        codes = decode_ids(pixels(label_folder / f'{index:04}.png'))
        visible = codes > 0
        union = visible if union is None else (union | visible)
        counts = np.bincount(codes.reshape(-1), minlength=8)
        visibility.append({name: int(counts[i + 1])
                           for i, name in enumerate(world['entities'])})
    # Leave room around all actor motion in the per-shot background condition.
    open_mask = Image.fromarray((union * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(15))
    static = Image.fromarray(255 - np.asarray(open_mask))
    with Image.open(out / 'opening.png') as image:
        static.resize(image.size, Image.Resampling.NEAREST).save(out / 'static-mask.png')
    report = {}
    for name in world['entities']:
        minimum = prop_visibility if world['entities'][name]['kind'] == 'prop' else 13
        presence = [row[name] >= minimum for row in visibility]
        report[name] = {'visible_frames': sum(presence), 'pixel_area_min': min(row[name] for row in visibility),
                        'pixel_area_max': max(row[name] for row in visibility)}
    for name in shot['focus']:
        if not report[name]['visible_frames']:
            raise ValueError(f"Camera {shot['id']} never exposes required entity {name}")
    save(out / 'visibility.json', {'summary': report, 'frames': visibility})
    return report
