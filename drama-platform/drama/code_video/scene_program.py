"""Compile the director's bounded scene language into a single 24 fps world timeline."""

from __future__ import annotations

import ast
from bisect import bisect_right
import hashlib
import json
from math import copysign, cos, dist, isfinite, radians, sin
from pathlib import Path
import re
from tempfile import NamedTemporaryFile


FPS = 24
SHAPES = {'box', 'sphere', 'cylinder', 'cone', 'torus'}
SHOT_PURPOSES = {'establish', 'action', 'reaction', 'insert', 'reveal', 'exchange', 'payoff'}
SHOT_VIEWS = {'front', 'oblique', 'profile', 'over_shoulder', 'high', 'low', 'overhead', 'point_of_view'}
IDENTIFIER = re.compile(r'[a-z][a-z0-9_]{0,39}')
COLOR = re.compile(r'#[a-fA-F0-9]{6}')
MECHANICAL = re.compile(r'\b(?:robot|android|automaton|mech|mechanical doll)\b|机器人|机械人|机甲', re.I)


def save(path, obj):
    path = Path(path)
    with NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as stream:
        json.dump(obj, stream, ensure_ascii=False, indent=2, allow_nan=False)
    Path(stream.name).replace(path)


def scalar(value, lower, upper):
    if type(value) not in (int, float) or not isfinite(value) or not lower <= value <= upper:
        raise ValueError(f'expected a number in [{lower}, {upper}], got {value!r}')
    return float(value)


def xyz(value, lower=-30, upper=30):
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ValueError('expected a triple of coordinates')
    return [scalar(x, lower, upper) for x in value]


def material(value):
    if not isinstance(value, str) or not COLOR.fullmatch(value):
        raise ValueError('expected a color in #RRGGBB form')
    return value.lower()


def string(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f'expected text of at most {limit} characters')
    return value.strip()


def identity(value):
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ValueError('IDs must be lowercase letters/digits/underscores')
    return value


def shape(value):
    if value not in SHAPES:
        raise ValueError(f'unsupported mesh shape {value!r}')
    return value


def frame_at(seconds, maximum):
    frame = scalar(seconds, 0, maximum) * FPS
    if abs(frame - round(frame)) > .001:
        raise ValueError('place keys on the 24 fps frame grid')
    return round(frame)


def pose(at, yaw, left=0, right=0, head=0):
    return {'at': xyz(at), 'yaw': scalar(yaw, -360, 360),
            'left': scalar(left, -40, 145), 'right': scalar(right, -40, 145),
            'head': scalar(head, -120, 120)}


class Scene:
    def __init__(self):
        self.world = {}
        self.meshes = {}
        self.entities = {}
        self.shots = []
        self.contacts = []
        self.signals = []
        self.calls = {name: getattr(self, name) for name in ('scene', 'mesh', 'robot', 'prop', 'key', 'take',
                                                             'grip', 'signal')}

    def scene(self, title, seconds, look):
        if (self.world or type(seconds) not in (int, float) or not 4 <= seconds <= 120
                or int(seconds) != seconds):
            raise ValueError('declare one scene with an integer duration of 4–120 seconds')
        self.world = {'title': string(title, 120), 'seconds': int(seconds), 'look': string(look, 350)}

    def new_id(self, name, limit, catalog):
        name = identity(name)
        if name in self.meshes or name in self.entities or len(catalog) >= limit:
            raise ValueError(f'duplicate ID or too many objects: {name}')
        return name

    def mesh(self, id, shape_name, color, center, size, rotation=(0, 0, 0)):
        name = self.new_id(id, 64, self.meshes)
        self.meshes[name] = {'shape': shape(shape_name), 'color': material(color), 'at': xyz(center),
                             'size': xyz(size, .01, 35), 'rotate': xyz(rotation, -360, 360)}

    def robot(self, id, description, color, accent, at, yaw=0, height=1.45):
        name = self.new_id(id, 8, self.entities)
        self.entities[name] = {
            'kind': 'robot', 'description': string(description, 200), 'color': material(color),
            'accent': material(accent), 'height': scalar(height, .55, 2.5),
            'keys': [{'frame': 0, **pose(at, yaw)}],
        }

    def prop(self, id, description, shape_name, color, size, at, yaw=0):
        name = self.new_id(id, 8, self.entities)
        if type(size) in (int, float):
            size = (size, size, size)
        self.entities[name] = {
            'kind': 'prop', 'description': string(description, 200), 'shape': shape(shape_name),
            'color': material(color), 'size': xyz(size, .035, 4),
            'keys': [{'frame': 0, **pose(at, yaw)}],
        }

    def key(self, id, time, at, yaw=0, left=0, right=0, head=0):
        entity = self.entities[id]
        frame = frame_at(time, self.world['seconds'])
        keys = entity['keys']
        item = {'frame': frame, **pose(at, yaw, left, right, head)}
        previous = keys[-1]
        if frame == 0 and len(keys) == 1:
            if dist(previous['at'], item['at']) > 1e-6:
                raise ValueError(f'key at t=0 changes the declared position of {id}')
            keys[0] = item
            return
        if frame <= previous['frame']:
            raise ValueError(f'key times must increase for {id}')
        seconds = (frame - previous['frame']) / FPS
        limit = 1.8 if entity['kind'] == 'robot' else 2.5
        if dist(previous['at'], item['at']) / seconds > limit:
            raise ValueError(f'{id} jumps too far at t={time}')
        keys.append(item)

    def take(self, id, seconds, eye, aim, lens, action, focus, end_eye=None, purpose=None, view=None):
        name = identity(id)
        if any(shot['id'] == name for shot in self.shots) or len(self.shots) >= 30:
            raise ValueError(f'duplicate shot ID or too many shots: {id}')
        frames = frame_at(scalar(seconds, 1.5, 12), 12)
        eye, aim = xyz(eye), xyz(aim)
        if isinstance(end_eye, str) and end_eye in SHOT_PURPOSES and view is None:
            end_eye, purpose, view = None, end_eye, purpose
        end_eye = xyz(end_eye) if end_eye is not None else eye
        if min(dist(eye, aim), dist(end_eye, aim)) < .4 or dist(eye, end_eye) / seconds > 1:
            raise ValueError(f'invalid camera or camera speed in {id}')
        if (not isinstance(focus, (list, tuple)) or not focus or len(set(focus)) != len(focus)
                or not all(id in self.entities for id in focus)):
            raise ValueError(f'focus in {id} must name unique entity IDs')
        start = sum(shot['frames'] for shot in self.shots)
        shot = {'id': name, 'start': start, 'frames': frames,
                'eye': eye, 'end_eye': end_eye, 'aim': aim, 'lens': scalar(lens, 20, 95),
                'action': string(action, 450), 'focus': list(focus)}
        for field, value, choices in (('purpose', purpose, SHOT_PURPOSES), ('view', view, SHOT_VIEWS)):
            if value is not None:
                if value not in choices:
                    raise ValueError(f'unsupported {field} {value!r}')
                shot[field] = value
        self.shots.append(shot)

    def grip(self, prop_id, actor_id, hand, start, end):
        if (self.entities[prop_id]['kind'], self.entities[actor_id]['kind']) != ('prop', 'robot'):
            raise ValueError('a grip binds a tracked prop to a robot hand')
        first, last = (frame_at(value, self.world['seconds']) for value in (start, end))
        if hand not in {'left', 'right'} or last <= first:
            raise ValueError('supply a hand and positive grip interval')
        if any(row['actor'] == actor_id and row['hand'] == hand and first <= row['end'] and last >= row['start']
               for row in self.contacts):
            raise ValueError('one hand cannot hold overlapping grips')
        self.contacts.append({'prop': prop_id, 'actor': actor_id, 'hand': hand, 'start': first, 'end': last})

    def signal(self, time, level):
        frame = frame_at(time, self.world['seconds'])
        if self.signals and self.signals[-1]['frame'] >= frame:
            raise ValueError('signal times must increase')
        self.signals.append({'frame': frame, 'level': scalar(level, .15, 1.5)})

    def compile(self, source, *, require_motion=True):
        if len(source) > 100000:
            raise ValueError('scene program is too long')
        program = ast.parse(source, mode='exec')
        if not 1 <= len(program.body) <= 640:
            raise ValueError('expected 1–640 scene statements')
        for statement in program.body:
            try:
                if (not isinstance(statement, ast.Expr) or not isinstance(statement.value, ast.Call)
                        or not isinstance(statement.value.func, ast.Name)
                        or statement.value.func.id not in self.calls):
                    raise ValueError('only the defined scene calls are allowed')
                call = statement.value
                kwargs = {argument.arg: ast.literal_eval(argument.value) for argument in call.keywords}
                self.calls[call.func.id](*(ast.literal_eval(arg) for arg in call.args), **kwargs)
            except (KeyError, TypeError, ValueError) as error:
                raise ValueError(f'line {statement.lineno}: {error}') from error
        if not self.world or len(self.meshes) < 3 or not self.entities or not self.shots:
            raise ValueError('scene needs a set, tracked entities and a camera')
        frames = self.world['seconds'] * FPS
        if sum(shot['frames'] for shot in self.shots) != frames:
            raise ValueError('shot lengths do not cover the complete scene timeline')
        if len(self.shots) > 1 and len({tuple(shot['eye']) for shot in self.shots}) < 2:
            raise ValueError('use distinct camera angles')
        if require_motion and not any(
                any(pose_values(entity['keys'][0]) != pose_values(key) for key in entity['keys'][1:])
                for entity in self.entities.values()):
            raise ValueError('the story needs movement by at least one tracked entity')
        if self.contacts:
            validate_grips(self.entities, self.contacts)
            self.world['contacts'] = self.contacts
        if self.signals:
            self.world['signals'] = self.signals
        return {**self.world, 'fps': FPS, 'frames': frames, 'meshes': self.meshes,
                'entities': self.entities, 'shots': self.shots,
                'program_sha256': hashlib.sha256(source.encode()).hexdigest()}


def pose_values(key):
    return tuple(key[name] for name in ('at', 'yaw', 'left', 'right', 'head'))


def interpolate(keys, frame):
    index = bisect_right(keys, frame, key=lambda row: row['frame'])
    left = keys[index - 1]
    if index == len(keys):
        return left
    right = keys[index]
    t = (frame - left['frame']) / (right['frame'] - left['frame'])
    t = t * t * (3 - 2 * t)

    def mix(a, b):
        return a + (b - a) * t

    yaw_delta = (right['yaw'] - left['yaw'] + 180) % 360 - 180
    return {'at': [mix(a, b) for a, b in zip(left['at'], right['at'], strict=True)],
            'yaw': left['yaw'] + yaw_delta * t,
            **{name: mix(left[name], right[name]) for name in ('left', 'right', 'head')}}


def mechanical(actor):
    return bool(MECHANICAL.search(actor['description']))


def shoulder_offset(actor, hand):
    sign = -1 if hand == 'left' else 1
    height = actor['height']
    width, depth, level = (.26, -.045, .58) if mechanical(actor) else (.155, 0, .78)
    return sign * width * height, depth * height, level * height


def shoulder_position(pose, actor, hand):
    x, y, z = shoulder_offset(actor, hand)
    angle = radians(pose['yaw'])
    return (pose['at'][0] + x*cos(angle) - y*sin(angle), pose['at'][1] + x*sin(angle) + y*cos(angle),
            pose['at'][2] + z)


def hand_contact(prop, point, robot, robot_pose):
    # Keep the palm beside the object's edge so the hands do not hide its body.
    offset = .5*prop['size'][0] + .068*robot['height']
    side = copysign(1, robot_pose['at'][0] - point[0])
    return (point[0]+side*offset, point[1], point[2])


def validate_grips(entities, grips):
    for grip in grips:
        robot, prop = (entities[grip[id]] for id in ('actor', 'prop'))
        for frame in range(grip['start'], grip['end'] + 1):
            pose = interpolate(robot['keys'], frame)
            anchor = shoulder_position(pose, robot, grip['hand'])
            target = hand_contact(prop, interpolate(prop['keys'], frame)['at'], robot, pose)
            reach = dist(anchor, target)
            if reach > .72*robot['height']:
                raise ValueError(f'{grip["actor"]} cannot reach {grip["prop"]} at {frame / FPS:.2f}s '
                                 f'({reach:.2f}m, limit {.72*robot["height"]:.2f}m). Move the actor or adjust the grip.')
