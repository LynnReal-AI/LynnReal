"""Have Qwen author sparse continuous motion for an already laid out scene."""

import ast
from .scene_program import FPS


def stage_code(source, world, motion):
    # Keep the same meshes, characters and world coordinates. Replace only animation and cameras.
    definitions = [ast.get_source_segment(source, st) for st in ast.parse(source).body
                   if st.value.func.id not in {'key', 'take'}]
    for name, rows in motion['tracks'].items():
        for time, x, y, z, yaw, left, right, head in rows:
            args = name, time, (x, y, z), yaw, left, right, head
            definitions.append('key(' + ', '.join(map(repr, args)) + ')')
    for shot in world['shots']:
        track = motion['takes'][shot['id']]
        frames = shot['frames']
        duration = frames // FPS if frames % FPS == 0 else frames / FPS
        args = (shot['id'], duration, tuple(shot['eye']), tuple(shot['aim']),
                shot['lens'], track['action'], tuple(track['focus']), tuple(shot['end_eye']))
        if not track['focus']:
            raise ValueError(f"{shot['id']} has no focus")
        fields = [repr(arg) for arg in args]
        fields.extend(f'{tag}={shot[tag]!r}' for tag in ('purpose', 'view') if tag in shot)
        definitions.append('take(' + ', '.join(fields) + ')')
    return '\n'.join(definitions) + '\n'
