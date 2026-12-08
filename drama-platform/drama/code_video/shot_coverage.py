"""Measure camera coverage from authored geometry and time, not shot names."""

from collections import Counter
from itertools import pairwise
from math import atan2, ceil, degrees, dist, hypot, log
from statistics import median
import subprocess

from .scene_program import FPS


def shot_limits(seconds):
    if seconds < 8:
        return 1, 2
    return min(24, max(2, ceil(seconds / 6))), min(30, max(3, ceil(seconds / 3.5)))


def describe_camera(shot, height):
    eye = [(a + b) / 2 for a, b in zip(shot['eye'], shot['end_eye'], strict=True)]
    x, y, z = (a - b for a, b in zip(eye, shot['aim'], strict=True))
    bearing = degrees(atan2(x, -y))
    elevation = degrees(atan2(z, hypot(x, y)))
    vertical_span = dist(eye, shot['aim']) * (36 * 9 / 16) / shot['lens']
    span = vertical_span / height
    scale = next(label for cap, label in ((.65, 'detail'), (1.35, 'close'), (2.4, 'medium'),
                                           (float('inf'), 'wide')) if span <= cap)
    angle = ('overhead' if elevation >= 55 else 'high' if elevation >= 28 else
             'low' if elevation <= -8 else 'profile' if abs(bearing) >= 55 else
             'oblique' if abs(bearing) >= 22 else 'front')
    return {'scale': scale, 'angle': angle, 'bearing': round(bearing, 2),
            'elevation': round(elevation, 2), 'span': round(span, 3),
            'move_m': round(dist(shot['eye'], shot['end_eye']), 3),
            'purpose': shot.get('purpose'), 'view': shot.get('view')}


def similar(a, b, x, y, height):
    bearing_change = abs((a['bearing'] - b['bearing'] + 180) % 360 - 180)
    aim_change = dist(x['aim'], y['aim']) / height
    if set(x['focus']) == set(y['focus']):
        aim_change /= 2
    return (bearing_change < 17 and abs(a['elevation'] - b['elevation']) < 12
            and abs(log(a['span'] / b['span'])) < log(1.30) and aim_change < .40)


def coverage_report(world):
    shots = world['shots']
    height = median([item['height'] for item in world['entities'].values() if item['kind'] == 'robot'] or [1.45])
    views = [describe_camera(shot, height) for shot in shots]
    representative, adjacent = [], []
    for index, view in enumerate(views):
        if not any(similar(view, views[ref], shots[index], shots[ref], height) for ref in representative):
            representative.append(index)
    for a, b in pairwise(range(len(shots))):
        if similar(views[a], views[b], shots[a], shots[b], height):
            adjacent.append([shots[a]['id'], shots[b]['id']])
    return {'shots': len(shots), 'cuts': len(shots) - 1, 'distinct_views': len(representative),
            'scales': dict(Counter(row['scale'] for row in views)),
            'angles': dict(Counter(row['angle'] for row in views)),
            'purposes': dict(Counter(row['purpose'] for row in views if row['purpose'])),
            'similar_adjacent': adjacent,
            'views': {shot['id']: item for shot, item in zip(shots, views, strict=True)}}


def validate_coverage(world):
    report = coverage_report(world)
    count = report['shots']
    minimum = min(count, 7, max(2, ceil(count * .60)))
    failures = []
    if report['distinct_views'] < minimum:
        failures.append(f'Use {minimum} different physical setups. Detected {report["distinct_views"]}')
    if len(report['scales']) < min(3, max(1, count - 1)):
        failures.append(f'Vary the subject scale. Measured {report["scales"]}; change distance or focal length')
    if len(report['angles']) < min(3, max(1, count - 1)):
        failures.append(f'Use distinct physical angle families. Measured {report["angles"]}')
    if len(report['purposes']) < min(4, max(1, count - 1)):
        failures.append('Combine different editorial purposes such as establishment, reaction, inserts and payoff')
    if report['similar_adjacent']:
        failures.append(f'Change the adjacent cameras {report["similar_adjacent"]}')
    if failures:
        raise ValueError('\n'.join(failures))
    return report


def decoded_cut_review(ffmpeg, takes):
    """Record actual change across cuts and flag two takes that start alike."""
    import numpy as np

    def thumbnail(source, frame):
        data = subprocess.check_output([ffmpeg, '-nostdin', '-v', 'error', '-threads', '1',
                                        '-ss', f'{frame/FPS:.6f}', '-i', str(source), '-frames:v', '1',
                                        '-vf', 'scale=96:54:flags=area', '-pix_fmt', 'rgb24',
                                        '-f', 'rawvideo', '-'], timeout=12)
        return np.frombuffer(data, dtype=np.uint8).reshape(54, 96, 3).astype(np.float32) / 255

    def difference(a, b):
        return round(float(np.abs(a-b).mean()), 4)

    prev, result = None, []
    for file, frames in takes:
        first = thumbnail(file, min(3, frames-1))
        if prev is not None:
            name, previous_first, previous_tail = prev
            start_delta = difference(previous_first, first)
            result.append({'from': name, 'to': file.parent.name, 'visible_cut_delta': difference(previous_tail, first),
                           'opening_similarity_check': 'review' if start_delta < .04 else 'distinct',
                           'opening_frame_delta': start_delta})
        prev = file.parent.name, first, thumbnail(file, max(0, frames-4))
    return result
