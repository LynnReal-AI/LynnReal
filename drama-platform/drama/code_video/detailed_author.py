"""Let the fine-tuned director write the scene program and its concrete animation."""

import ast
import hashlib
import json
from math import cos, dist, radians, sin
from pathlib import Path

from drama.stage3d import json_object
from .scene_program import FPS, Scene, interpolate, mechanical, save
from .animate import stage_code
from .shot_coverage import shot_limits, validate_coverage


DIRECTOR = Path(__file__).with_name('detailed-director.txt')


def program_text(value):
    content = value.strip()
    lines = content.splitlines()
    if len(lines) >= 3 and lines[0].startswith('```') and lines[-1] == '```':
        content = '\n'.join(lines[1:-1]).strip()
    return content + '\n'


def compile_layout(source, profile=None):
    profile = profile or {}
    tree = ast.parse(source)
    if any(not isinstance(row, ast.Expr) or not isinstance(row.value, ast.Call)
           or not isinstance(row.value.func, ast.Name) or row.value.func.id == 'key' for row in tree.body):
        raise ValueError('The layout pass must return only the scene, meshes, assets and camera calls')
    world = Scene().compile(source, require_motion=False)
    seconds = profile.get('seconds', 30)
    minimum, maximum = shot_limits(seconds)
    if world['seconds'] != seconds or not minimum <= len(world['shots']) <= maximum:
        raise ValueError(f'The cut must have {minimum}–{maximum} takes covering exactly {seconds} seconds')
    cast = profile.get('entities')
    if cast is not None and set(world['entities']) != set(cast):
        raise ValueError(f'Use only the tracked entities {cast}')
    landing = profile.get('prop_landing')
    if landing and (landing['prop'] not in world['entities'] or landing['mesh'] not in world['meshes']):
        raise ValueError(f'Include the tracked prop {landing["prop"]} and destination mesh {landing["mesh"]}')
    if len(world['entities']) > 7:
        raise ValueError('The ID pass supports up to seven tracked entities')
    if profile.get('repeat_opening'):
        first, last = world['shots'][0], world['shots'][-1]
        if any(first[k] != last[k] for k in ('eye', 'aim', 'lens', 'end_eye')):
            raise ValueError('The last view must return to the opening camera')
    clear_performers(world, (0,))
    validate_coverage(world)
    return world


def clear_performers(world, frames):
    solids = [(name, box['at'], box['size'], radians(box['rotate'][2]))
              for name, box in world['meshes'].items()
              if box['shape'] == 'box' and not any(box['rotate'][:2])]
    for name, actor in world['entities'].items():
        if actor['kind'] != 'robot':
            continue
        height = actor['height']
        bottom, top = (.20, .61) if mechanical(actor) else (.43, .82)
        for frame in frames:
            state = interpolate(actor['keys'], frame)
            x, y, z = state['at']
            for mesh, (mx, my, mz), (width, depth, thick), yaw in solids:
                if min(z + top * height, mz + thick / 2) - max(z + bottom * height, mz - thick / 2) <= .025:
                    continue
                c, s = cos(yaw), sin(yaw)
                local_x, local_y = (x - mx) * c + (y - my) * s, (y - my) * c - (x - mx) * s
                if abs(local_x) < width / 2 + .10 * height and abs(local_y) < depth / 2 + .10 * height:
                    raise ValueError(f'{name} intersects solid mesh {mesh} at {frame / FPS:g}s. '
                                     'Keep the torso outside the furniture and walls before reaching or turning.')


def animate_source(source, world, answer):
    motion = {'tracks': answer['tracks'], 'takes': {}}
    for shot in world['shots']:
        beat = answer['beats'][shot['id']]
        motion['takes'][shot['id']] = {'action': ' '.join(beat[k].strip()
                                                        for k in ('trigger', 'movement', 'result')),
                                      'focus': shot['focus']}
    return stage_code(source, world, motion)


def motion_checks(world, answer, profile=None):
    profile = profile or {}
    report, errors = {}, []
    for shot in world['shots']:
        first, frames = shot['start'], shot['frames']
        clear_performers(world, range(first, first + frames + 1))
        metrics = {}
        for name, entity in world['entities'].items():
            poses = [interpolate(entity['keys'], f) for f in range(first, first + frames)]
            span = max(dist(p['at'], poses[0]['at']) for p in poses)
            turn = max(abs((p[key] - poses[0][key] + 180) % 360 - 180)
                       for p in poses for key in ('yaw', 'head', 'left', 'right'))
            metrics[name] = {'translation_m': round(span, 3), 'pose_sweep_deg': round(turn, 2)}
        beat = answer['beats'][shot['id']]
        roles = tuple(beat['evidence'])
        start, end = first / FPS, (first + frames) / FPS
        if any(role not in shot['focus'] for role in roles):
            errors.append(f'{shot["id"]} names evidence outside the camera focus')
        elif not any(metrics[role]['translation_m'] >= movement_threshold(world['entities'][role])
                     or metrics[role]['pose_sweep_deg'] >= 23 for role in roles):
            errors.append(f'{shot["id"]} ({start:g}–{end:g}s): give {roles} a visible change in position or pose')
        if not beat['trigger'].strip() or any(sum(ch.isalnum() for ch in beat[key]) < 5 for key in ('movement', 'result')):
            errors.append(f'{shot["id"]} lacks a physical trigger, movement or visible result')
        report[shot['id']] = {'focus': shot['focus'], 'beat': beat, 'motion': metrics}
    landing = profile.get('prop_landing')
    if landing:
        support = world['meshes'][landing['mesh']]
        prop = world['entities'][landing['prop']]
        destination = [*support['at'][:2], support['at'][2] + (support['size'][2] + prop['size'][2]) / 2]
        if dist(prop['keys'][-1]['at'], destination) > .12:
            errors.append(f'Finish {landing["prop"]} at its physical support coordinates {destination}')
    if any(entity['keys'][-1]['frame'] != world['frames']
           for entity in world['entities'].values()):
        errors.append('All world tracks must reach the end of the film')
    if profile.get('left_and_right'):
        left_id, right_id = profile['left_and_right']
        left, right = (world['entities'][name]['keys'] for name in (left_id, right_id))
        gap = min(interpolate(right, frame)['at'][0] - interpolate(left, frame)['at'][0]
                  for frame in range(world['frames'] + 1))
        if gap < .25:
            errors.append(f'Keep {left_id} and {right_id} separated along their world-space interaction axis')
    if errors:
        raise ValueError('\n'.join(errors))
    return report


def movement_threshold(entity):
    return min(.105, max(.025, .45 * max(entity['size']))) if entity['kind'] == 'prop' else .105


def generate_layout(model, root, brief, profile):
    minimum, maximum = shot_limits(profile.get('seconds', 30))
    system = DIRECTOR.read_text() + (
        '\nThis invocation is layout only. Emit the whole scene program and omit every key() call. '
        'You choose the geometry and coordinates of the room, camera positions and editorial coverage. '
        f'Keep the cameras and actors physically in the scene. Use {minimum}–{maximum} takes over '
        f'exactly {profile.get("seconds", 30)} seconds. Use purpose="action" and view="oblique" as keyword arguments '
        'for editorial tags. Include all of the scene and take calls in the result. '
        'Include different but compatible camera angles, closeups of consequential actions, and visible results. '
        + profile.get('layout_notes', '')
    )
    messages = [{'role': 'system', 'content': system}, {'role': 'user', 'content': brief}]
    for attempt in range(1, 4):
        reply, metrics = model({'messages': messages, 'max_tokens': 4600 if maximum > 15 else 3000})
        if not metrics.get('adapter_verified'):
            raise ValueError('The planner did not attest the fine-tuned adapter')
        source = program_text(reply['text'])
        (root / f'layout-attempt-{attempt}.py').write_text(source)
        try:
            world = compile_layout(source, profile)
        except (SyntaxError, ValueError) as error:
            messages = messages[:2]
            if len(source) <= 6000 and maximum <= 15:
                messages.append({'role': 'assistant', 'content': source})
            messages.append({'role': 'user', 'content':
                             f'Fix the layout error: {error}. Return the entire corrected scene, including every declaration.'})
            print(f'Layout validation {attempt}: {error}', flush=True)
            continue
        (root / 'scene-layout.py').write_text(source)
        save(root / 'qwen-layout-metrics.json', metrics)
        return source, world
    raise ValueError('Qwen did not complete the layout tool after three attempts')


def motion_program(source, tracks, start, duration):
    proposed = {entity: list(rows) for entity, rows in tracks.items()}
    beat = None
    for expression in ast.parse(program_text(source)).body:
        if not isinstance(expression, ast.Expr) or not isinstance(expression.value, ast.Call):
            raise ValueError('Only literal key and beat calls are accepted')
        call = expression.value
        if not isinstance(call.func, ast.Name) or call.keywords:
            raise ValueError('Only literal key and beat calls are accepted')
        args = [ast.literal_eval(arg) for arg in call.args]
        if call.func.id == 'beat' and len(args) == 4 and beat is None:
            trigger, movement, result, evidence = args
            if not all(isinstance(item, str) for item in args):
                raise ValueError('The four beat arguments must be literal strings')
            beat = {'trigger': trigger, 'movement': movement, 'result': result, 'evidence': [evidence]}
        elif call.func.id == 'key' and len(args) == 7:
            name, time, point, yaw, left, right, head = args
            rows = proposed[name]
            values = [*point, yaw, left, right, head]
            if time == 0 and values == rows[-1][1:]:
                continue
            if not 0 < time <= duration:
                raise ValueError(f'{name} key must be inside 0–{duration:g}s of this shot')
            rows.append([start + round(time * FPS) / FPS, *values])
        else:
            raise ValueError('Use one beat call and key(id,t,(x,y,z),yaw,left,right,head) only')
    if beat is None:
        raise ValueError('The shot needs an authored cause, action and result')
    for rows in proposed.values():
        if rows[-1][0] < start + duration:
            rows.append([start + duration, *rows[-1][1:]])
    return proposed, beat


def parse_actions(result, layout):
    if not result['metrics'].get('adapter_verified'):
        raise ValueError('The action script did not use the verified adapter')
    focus = {shot['id']: shot['focus'] for shot in layout['shots']}
    proposed = json.loads(program_text(result['reply']['text']))
    if not isinstance(proposed, dict) or proposed.keys() != focus.keys():
        raise ValueError('The Qwen action script must cover every shot')
    for name, beat in proposed.items():
        if not isinstance(beat, dict) or beat.get('actor') not in focus[name]:
            raise ValueError(f'Unexpected action script focus in {name}')
        if not all(isinstance(beat.get(key), str) and beat[key].strip() for key in ('trigger', 'movement', 'result')):
            raise ValueError(f'The action script needs a trigger, movement and outcome in {name}')
    return {name: {'evidence': [beat['actor']], **{key: beat[key] for key in ('trigger', 'movement', 'result')}}
            for name, beat in proposed.items()}


def direct_beats(model, path, brief, layout, profile, previous=None):
    if path.is_file():
        return parse_actions(json.loads(path.read_text()), layout)
    shots = [{'id': shot['id'], 'seconds': shot['frames'] / FPS,
              'visible': shot['focus'], 'outline': shot['action']} for shot in layout['shots']]
    rules = json_object({shot['id']: json_object({
        'actor': {'type': 'string', 'enum': shot['visible']},
        **{key: {'type': 'string'} for key in ('trigger', 'movement', 'result')},
    }) for shot in shots})
    messages = [{'role': 'system', 'content': (
        'Write an action script in JSON keyed by shot ID. The actor is one of the exact listed entity IDs. '
        'Give a physical trigger, concrete movement and visible result as distinct short phrases. '
        'For a hand movement, the actor is the person performing the movement. '
        'Every movement changes the chosen actor position or orientation. A glance uses a large turn, and '
        'a reach changes an arm angle. A prop slides or lifts due to contact. In the first shot show a physical '
        'character reaction to the opening incident. Keep the assigned camera and focus. Avoid passive descriptions.'
    )}, {'role': 'user', 'content': '\n'.join((brief, profile.get('motion_notes', ''),
                                              f'Action already completed before this batch: {previous}' if previous else '',
                                              json.dumps(shots, ensure_ascii=False)))}]
    for attempt in range(1, 4):
        reply, metrics = model({'max_tokens': 1400, 'messages': messages, 'output_schema': rules})
        result = {'reply': reply, 'metrics': metrics}
        try:
            plan = parse_actions(result, layout)
        except (KeyError, TypeError, ValueError) as error:
            save(path.with_name(f'{path.stem}-rejected-{attempt}.json'), result)
            print(f'{path.stem} attempt {attempt}: {error}', flush=True)
            messages = [*messages[:2], {'role': 'assistant', 'content': reply['text']},
                        {'role': 'user', 'content': f'Repair the JSON action script: {error}'}]
            continue
        save(path, result)
        return plan
    raise ValueError('Qwen did not supply valid actions for all camera views')


def generate_motion(model, root, source, layout, brief, profile, report):
    system = (
        'You are a 3D character animator. Write 3 or 4 literal key() calls per moving asset with distinct numerical values. '
        'key(ID,time,(x,y,z),yaw,left_arm,right_arm,head_yaw). Yaw 0 faces the front, 90 faces right. '
        'ID is a quoted string. Keep feet or wheels at ground level when standing. Head yaw is between -60 and 60 degrees. '
        'Arm angles are -40 to 145, with 100 reaching and 0 relaxed. A rigid prop has no joints. '
        'Use increasing local times and stay within this shot. Put reaction, contact and release on concrete beats '
        'with natural acceleration. Add a small, visible response for any other protagonist sharing the frame. '
        'Keep reference positions between cuts. Return key calls only.'
    )
    tracks = {name: [[0, *start['at'], start['yaw'], start['left'], start['right'], start['head']]]
              for name, entity in layout['entities'].items() for start in (entity['keys'][0],)}
    beats, receipts = {}, {}
    folder = root / 'animated-shots'
    folder.mkdir(exist_ok=True)
    camera_calls = [ast.get_source_segment(source, row) for row in ast.parse(source).body
                    if row.value.func.id == 'take']
    action_script = {}
    for index, shot in enumerate(layout['shots']):
        report('mesh_motion', index, len(layout['shots']))
        if index % 8 == 0:
            batch = {**layout, 'shots': layout['shots'][index:index+8]}
            previous = beats[layout['shots'][index-1]['id']]['result'] if index else None
            action_script.update(direct_beats(model, folder / f'actions-{index:02d}.json',
                                              brief, batch, profile, previous))
        name = shot['id']
        start, duration = shot['start'] / FPS, shot['frames'] / FPS
        direction = action_script[name]
        active = direction['evidence'][0]
        entity = layout['entities'][active]
        _, x, y, z, yaw, left, right, head = tracks[active][-1]
        description = (f'Over {duration:g}s animate the {entity["description"]} with ID {active}. '
                       f'{direction["trigger"]} {direction["movement"]} {direction["result"]} '
                       f'Starts at {(x, y, z)} facing yaw={yaw}, arms={left},{right}, head={head}. '
                       f'Move at least {movement_threshold(entity):g} m or rotate an angle by at least 25 degrees. '
                       'For a reach, keep the torso at its station unless the action asks for a step. '
                       'The actor stays outside walls and furniture. Make the action quick and readable. Output key() calls.')
        supporting = {name: tracks[name][-1][1:] for name in shot['focus']
                      if name != active and layout['entities'][name]['kind'] == 'robot'}
        if supporting:
            description += (f' Other on-camera actors and their starting x,y,z,yaw,left arm,right arm,head '
                            f'are {supporting}. Give them responsive glances or small natural gestures as appropriate.')
        if entity['kind'] == 'robot' and max(abs(left), abs(right)) > 40:
            description += (' The arm starts raised from the previous shot. Articulate it to a new angle during '
                            'the action, then lower it or disengage after contact.')
        last = index == len(layout['shots']) - 1
        landing = profile.get('prop_landing')
        if landing and (last or active == landing['prop']):
            prop_id = landing['prop']
            support = layout['meshes'][landing['mesh']]
            prop_z = support['at'][2] + (support['size'][2] + layout['entities'][prop_id]['size'][2]) / 2
            destination = (*support['at'][:2], round(prop_z, 3))
            if last:
                description += (f' Also animate {prop_id} from {tuple(tracks[prop_id][-1][1:4])} '
                                f'to the support at {destination} by the end of this shot.')
            else:
                description += (f' The dock is at {destination}. A slide toward it changes x from {x:g} '
                                f'toward {destination[0]:g} while staying on the same surface. '
                                'Choose a different point along the bench for the end of this shot. '
                                'Use local times starting from zero.')
        messages = [{'role': 'system', 'content': system}, {'role': 'user', 'content': description}]
        accepted = folder / f'{name}.json'
        for attempt in range(1, 5):
            if attempt == 1 and accepted.is_file():
                saved = json.loads(accepted.read_text())
                reply, metrics = saved['reply'], saved['metrics']
            else:
                reply, metrics = model({'messages': messages, 'max_tokens': 900})
                save(folder / f'{name}-attempt-{attempt}.json', {'reply': reply, 'metrics': metrics})
            if not metrics.get('adapter_verified'):
                raise ValueError('The motion director did not attest the fine-tuned adapter')
            try:
                args = (direction['trigger'], direction['movement'], direction['result'], active)
                beat_call = 'beat(' + ', '.join(map(repr, args)) + ')\n'
                proposed, beat = motion_program(beat_call + program_text(reply['text']), tracks, start, duration)
                proposal = {'tracks': proposed, 'beats': {**beats, name: beat}}
                partial = {**layout, 'shots': layout['shots'][:index + 1]}
                partial_source = animate_source(source, partial, proposal)
                full_source = partial_source + ''.join(row + '\n' for row in camera_calls[index + 1:])
                world = Scene().compile(full_source, require_motion=False)
                shot_world = {**world, 'shots': [world['shots'][index]], 'frames': shot['start'] + shot['frames']}
                checks = profile if last else {**profile, 'prop_landing': None}
                motion_checks(shot_world, proposal, checks)
            except (KeyError, TypeError, SyntaxError, ValueError) as error:
                print(f'{name} attempt {attempt}: {error}', flush=True)
                messages = [*messages[:2], {'role': 'assistant', 'content': reply['text']},
                            {'role': 'user', 'content':
                             f'Repair the rejected keyframe code: {error}. Keep the named IDs as quoted strings. '
                             f'All times are local, 0 to {duration:g} seconds. Use a concise sequence with '
                             'distinctly different numeric poses. Return calls only.'}]
                continue
            tracks, beats = proposed, proposal['beats']
            receipts[name] = metrics
            save(accepted, {'reply': reply, 'metrics': metrics})
            print(f'{name}: Qwen motion and action verified', flush=True)
            break
        else:
            raise ValueError(f'Qwen did not supply valid action in {name}')
    answer = {'tracks': tracks, 'beats': beats}
    program = animate_source(source, layout, answer)
    world = Scene().compile(program)
    evidence = motion_checks(world, answer, profile)
    (root / 'scene.py').write_text(program)
    save(root / 'world.json', world)
    save(root / 'beat-verification.json', evidence)
    save(root / 'qwen-metrics.json', {'adapter_verified': True, 'shots': receipts})
    print(f'Qwen authored {len(world["shots"])} grounded takes covering {world["seconds"]} seconds.', flush=True)


def author(model, root, brief, profile, report):
    frozen = root / 'world.json'
    if (root / 'qwen-metrics.json').is_file():
        world = json.loads(frozen.read_text())
        if world['program_sha256'] != hashlib.sha256((root / 'scene.py').read_bytes()).hexdigest():
            raise ValueError('The scene program changed after commit')
        return world
    layout = root / 'scene-layout.py'
    if layout.is_file() and (root / 'qwen-layout-metrics.json').is_file():
        source = layout.read_text()
        world = compile_layout(source, profile)
    else:
        report('mesh_layout')
        source, world = generate_layout(model, root, brief, profile)
    generate_motion(model, root, source, world, brief, profile, report)
    return json.loads(frozen.read_text())


def render_direction(model, root, world, brief, report):
    path = root / 'qwen-render-direction.json'
    if path.is_file():
        return
    beats = json.loads((root / 'beat-verification.json').read_text())
    folder = root / 'direction'
    folder.mkdir(exist_ok=True)
    ids = [shot['id'] for shot in world['shots']]
    directions, metrics = {}, []
    system = (
        'Write concise final diffusion directions as a JSON object keyed by camera take. '
        'Keep the given action, performer positions, '
        'camera and cast. Specify readable real-time moves and the surface, costume and set details '
        'that must persist at the next cut. Preserve the language and original wording of supplied dialogue. '
        'For a talking take, include the speaker, exact words and time within this take in sound, '
        'with on-screen mouth movement and off-screen voices distinguished. Do not add shots or actors.'
    )
    for start in range(0, len(ids), 6):
        report('mesh_direction', start, len(ids))
        part = folder / f'{start:02d}.json'
        if part.is_file():
            result = json.loads(part.read_text())
        else:
            batch = ids[start:start+6]
            context = {shot['id']: {'seconds': shot['frames'] / FPS, **beats[shot['id']]['beat']}
                       for shot in world['shots'][start:start+6]}
            rules = json_object({name: json_object({key: {'type': 'string', 'minLength': 1, 'maxLength': 600}
                                                    for key in ('visual', 'audio')}) for name in batch})
            messages = [{'role': 'system', 'content': system},
                        {'role': 'user', 'content': brief + '\n' + json.dumps(context, ensure_ascii=False)}]
            for attempt in range(1, 4):
                reply, receipt = model({'messages': messages, 'max_tokens': 1900, 'output_schema': rules})
                if not receipt.get('adapter_verified'):
                    raise ValueError('Render direction requires the verified Qwen adapter')
                try:
                    rows = direction_rows(reply['text'], batch)
                except (TypeError, ValueError) as error:
                    save(part.with_name(f'{part.stem}-rejected-{attempt}.json'), reply)
                    messages = [*messages[:2], {'role': 'user', 'content': f'Return complete corrected JSON. {error}'}]
                    continue
                result = {'shots': rows, 'metrics': receipt}
                save(part, result)
                break
            else:
                raise ValueError('Qwen did not finish the shot directions')
        directions.update(result['shots'])
        metrics.append(result['metrics'])
    save(path, {'program': world['program_sha256'], 'shots': directions,
                'metrics': {'adapter_verified': all(row['adapter_verified'] for row in metrics)}})


def direction_rows(source, expected):
    result = json.loads(program_text(source))
    if not isinstance(result, dict) or result.keys() != set(expected):
        raise ValueError(f'Render direction must cover {expected}')
    for row in result.values():
        if (not isinstance(row, dict) or row.keys() != {'visual', 'audio'}
                or not all(isinstance(text, str) and text.strip() and len(text) <= 600 for text in row.values())):
            raise ValueError('Supply one visual and one audio direction for each take')
    return result
