"""Render the authored world and its visibility masks in Blender."""

import argparse
import json
from math import cos, log2, radians, sin
from pathlib import Path
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scene_program import FPS, hand_contact, interpolate, mechanical, save, shoulder_offset


def surface(color, finish, glow=0):
    name = f'{color}-{finish}-{glow}'
    if (material := bpy.data.materials.get(name)) is not None:
        return material
    material = bpy.data.materials.new(name)
    rgba = tuple((int(color[i:i + 2], 16) / 255) ** 2.2 for i in (1, 3, 5)) + (1,)
    material.diffuse_color = rgba
    material.use_nodes = True
    shader = material.node_tree.nodes['Principled BSDF']
    shader.inputs['Base Color'].default_value = rgba
    shader.inputs['Roughness'].default_value = .44 if finish == 'metal' else .67
    shader.inputs['Metallic'].default_value = .38 if finish == 'metal' else .04
    shader.inputs['Emission Color'].default_value = rgba
    shader.inputs['Emission Strength'].default_value = glow
    return material


def object_mesh(name, shape, color, at, size, rotate=(0, 0, 0), *, parent=None,
                finish='matte', radius=.018, glow=0):
    ops = bpy.ops.mesh
    if shape == 'box':
        ops.primitive_cube_add(size=1)
    elif shape == 'sphere':
        ops.primitive_uv_sphere_add(radius=.5, segments=24, ring_count=12)
    elif shape == 'cylinder':
        ops.primitive_cylinder_add(vertices=28, radius=.5, depth=1)
    elif shape == 'cone':
        ops.primitive_cone_add(vertices=28, radius1=.5, depth=1)
    else:
        ops.primitive_torus_add(major_segments=32, minor_segments=12, major_radius=.37, minor_radius=.13)
    obj = bpy.context.object
    obj.name = name
    obj.scale = (*size[:2], size[2] / .26) if shape == 'torus' else size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.parent = parent
    obj.location = at
    obj.rotation_euler = tuple(radians(x) for x in rotate)
    obj.data.materials.append(surface(color, finish, glow))
    if shape == 'box' and radius:
        bevel = obj.modifiers.new('Rounded edges', 'BEVEL')
        bevel.width = min(radius, min(size) * .23)
        bevel.segments = 3
        weighted = obj.modifiers.new('Face normals', 'WEIGHTED_NORMAL')
        weighted.keep_sharp = True
    if shape in {'sphere', 'torus'}:
        for polygon in obj.data.polygons:
            polygon.use_smooth = True
    return obj


def pivot(scene, name, position, parent=None):
    joint = bpy.data.objects.new(name, None)
    scene.collection.objects.link(joint)
    joint.parent = parent
    joint.location = position
    return joint


def robot(scene, name, spec):
    height = spec['height']
    main, accent = spec['color'], spec['accent']
    root = pivot(scene, name, (0, 0, 0))
    head = pivot(scene, name + '_neck', (0, 0, .71 * height), root)
    arms = []
    pieces = []

    def add(label, primitive, color, at, size, rotate=(0, 0, 0), parent=root, glow=0):
        obj = object_mesh(name + '_' + label, primitive, color, [i * height for i in at],
                          [i * height for i in size], rotate, parent=parent,
                          finish='metal', radius=.07 * height, glow=glow)
        pieces.append(obj)

    add('body', 'box', main, (0, 0, .40), (.48, .40, .43))
    add('front_panel', 'box', accent, (0, -.205, .43), (.29, .042, .20))
    add('belly', 'box', '#25353c', (0, 0, .17), (.51, .45, .18))
    add('head', 'box', main, (0, -.007, .13), (.48, .36, .30), parent=head)
    add('visor', 'box', '#162731', (0, -.185, .125), (.36, .045, .20), parent=head)
    add('antenna', 'cylinder', accent, (.135, .03, .28), (.035, .035, .15), parent=head)
    add('antenna_tip', 'sphere', accent, (.135, .03, .352), (.063, .063, .063), parent=head, glow=.25)
    for sign, side in ((-1, 'left'), (1, 'right')):
        add('eye_' + side, 'sphere', '#c4f7ed', (sign * .084, -.211, .134),
            (.068, .024, .073), parent=head, glow=.55)
        joint = pivot(scene, name + '_' + side + '_shoulder',
                      (sign * .26 * height, -.045 * height, .58 * height), root)
        arms.append(joint)
        add(side + '_cap', 'sphere', accent, (0, 0, 0), (.177, .16, .16), parent=joint)
        add(side + '_arm', 'box', accent, (0, 0, -.18), (.13, .13, .30), parent=joint)
        add(side + '_tip', 'sphere', '#33454a', (0, -.012, -.36), (.15, .15, .16), parent=joint)
        for y in (-.13, .13):
            add(side + '_wheel', 'cylinder', '#17262b', (sign * .23, y, .085),
                (.172, .172, .085), (0, 90, 0))
            add(side + '_hub', 'cylinder', accent, (sign * .275, y, .085),
                (.10, .10, .02), (0, 90, 0))
    return {'root': root, 'head': head, 'arms': arms, 'meshes': pieces, 'height': height, 'arm_length': .36 * height}


def human(scene, name, spec):
    height = spec['height']
    cloth, skin = spec['color'], spec['accent']
    root = pivot(scene, name, (0, 0, 0))
    head = pivot(scene, name + '_neck', (0, 0, .85 * height), root)
    arms, legs, pieces = [], [], []

    def add(label, color, at, size, parent=root, shape='sphere'):
        pieces.append(object_mesh(name + '_' + label, shape, color,
                                  tuple(height * n for n in at), tuple(height * n for n in size), parent=parent))

    add('neck', skin, (0, 0, -.017), (.063, .063, .081), head, 'cylinder')
    add('head', skin, (0, -.012, .075), (.122, .127, .164), head)
    add('pelvis', cloth, (0, 0, .49), (.216, .165, .142))
    add('torso', cloth, (0, 0, .655), (.28, .17, .31))
    add('shoulders', cloth, (0, 0, .753), (.313, .158, .108))
    for sign, side in ((-1, 'left'), (1, 'right')):
        shoulder = pivot(scene, name + '_' + side + '_shoulder', shoulder_offset(spec, side), root)
        hip = pivot(scene, name + '_' + side + '_hip', (sign * .056 * height, 0, .47 * height), root)
        arms.append(shoulder)
        legs.append(hip)
        add(side + '_arm', cloth, (0, 0, -.135), (.076, .092, .31), shoulder)
        add(side + '_hand', skin, (0, -.008, -.30), (.048, .061, .074), shoulder)
        add(side + '_leg', cloth, (0, 0, -.21), (.095, .10, .485), hip)
        add(side + '_shoe', '#262933', (0, -.030, -.447), (.097, .154, .046), hip, 'box')
    return {'root': root, 'head': head, 'arms': arms, 'legs': legs, 'meshes': pieces,
            'height': height, 'arm_length': .30 * height}


def aim(camera, eye, target, focal_length):
    camera.location = eye
    camera.rotation_euler = (Vector(target) - camera.location).to_track_quat('-Z', 'Y').to_euler()
    camera.data.lens = focal_length


def light(scene, name, position, target, color, energy, size):
    data = bpy.data.lights.new(name, 'AREA')
    data.color, data.energy, data.shape, data.size = color, energy, 'DISK', size
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = position
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()


def named_visibility(scene, camera, rigs, name):
    rig = rigs[name]
    graph = bpy.context.evaluated_depsgraph_get()
    eye = camera.location
    prefix = rig['root'].name + '_'
    pieces = [node for node in rig['meshes']
              if node.name.endswith(('_body', '_head', '_torso', '_front_panel', '_visor', '_contact'))]
    for obj in pieces:
        for local in ((0, 0, 0), *obj.bound_box):
            point = obj.matrix_world @ Vector(local)
            uv = world_to_camera_view(scene, camera, point)
            if uv.z < .04 or not (.025 <= uv.x <= .975 and .025 <= uv.y <= .975):
                continue
            ray = point - eye
            hit, _, _, _, hit_obj, _ = scene.ray_cast(graph, eye, ray.normalized(), distance=ray.length + .01)
            if hit and hit_obj.name.startswith(prefix):
                return True
    return False


def check_camera(scene, camera, rigs, world, shot):
    offsets = (0, shot['frames'] // 4, shot['frames'] // 2, shot['frames'] - 1)
    checks = []
    for offset in offsets:
        world_frame(camera, rigs, world, shot, offset)
        bpy.context.view_layer.update()
        checks.append([name for name in shot['focus'] if named_visibility(scene, camera, rigs, name)])
    return checks


def focus_bounds(world, shots):
    points = []
    for shot in shots:
        for name in shot['focus']:
            entity = world['entities'][name]
            for offset in (0, shot['frames'] // 2, shot['frames'] - 1):
                point = Vector(interpolate(entity['keys'], shot['start'] + offset)['at'])
                if entity['kind'] == 'robot':
                    points += [point, point + Vector((0, 0, entity['height']))]
                else:
                    half = .5 * Vector(entity['size'])
                    points += [point - half, point + half]
    center = Vector([(min(point[i] for point in points) + max(point[i] for point in points)) / 2
                     for i in range(3)])
    return center, max((point - center).length for point in points)


def framed_shots(scene, camera, rigs, world):
    groups = {}
    for shot in world['shots']:
        setup = (*shot['eye'], *shot['end_eye'], *shot['aim'], shot['lens'])
        groups.setdefault(setup, []).append(shot)
    result = {}
    for shots in groups.values():
        required = 4 * sum(len(shot['focus']) for shot in shots)
        checks = [check_camera(scene, camera, rigs, world, shot) for shot in shots]
        score = sum(len(row) for view in checks for row in view)
        chosen = shots
        if score < required:
            # A return to an earlier camera gets the same corrections as the original wide view.
            for height, forward, zoom in ((.4, -.2, 1), (.65, -.4, .94), (1.05, -.55, .88)):
                for x_offset in (0, -.85, .85, -1.7, 1.7, -2.55):
                    proposals = [{**shot, 'lens': max(21, shot['lens'] * zoom)} for shot in shots]
                    for original, proposed in zip(shots, proposals, strict=True):
                        for name in ('eye', 'end_eye'):
                            x, y, z = original[name]
                            proposed[name] = [x + x_offset, y + forward, z + height]
                    reviews = [check_camera(scene, camera, rigs, world, shot) for shot in proposals]
                    accepted = sum(len(row) for view in reviews for row in view)
                    if accepted > score:
                        score, chosen, checks = accepted, proposals, reviews
                    if score == required:
                        break
                if score == required:
                    break
        if score < required:
            target, radius = focus_bounds(world, shots)
            for scale in (1., 1.28, 1.55):
                proposals = []
                for original in shots:
                    lens = max(21, min(original['lens'], 35))
                    shot = {**original, 'aim': list(target), 'lens': lens}
                    for name in ('eye', 'end_eye'):
                        direction = Vector(original[name]) - Vector(original['aim'])
                        distance = max(direction.length, 2.30 * radius * lens / 35)
                        shot[name] = list(target + direction.normalized() * distance * scale)
                    proposals.append(shot)
                reviews = [check_camera(scene, camera, rigs, world, shot) for shot in proposals]
                accepted = sum(len(row) for view in reviews for row in view)
                if accepted > score:
                    score, chosen, checks = accepted, proposals, reviews
                if score == required:
                    break
        if score < required and world.get('contacts'):
            for elevation in (45, 55, 62, 70):
                proposals = []
                for original in shots:
                    shot = {**original}
                    target = Vector(shot['aim'])
                    for name in ('eye', 'end_eye'):
                        displacement = Vector(shot[name]) - target
                        bearing = Vector((displacement.x, displacement.y, 0)).normalized()
                        angle = radians(elevation)
                        shot[name] = tuple(target + displacement.length * (
                            bearing*cos(angle) + Vector((0, 0, sin(angle)))))
                    proposals.append(shot)
                reviews = [check_camera(scene, camera, rigs, world, shot) for shot in proposals]
                accepted = sum(len(row) for view in reviews for row in view)
                if accepted > score:
                    score, chosen, checks = accepted, proposals, reviews
                if score == required:
                    break
        for shot, observations in zip(chosen, checks, strict=True):
            result[shot['id']] = {'shot': shot, 'visible': observations, 'reframed': chosen is not shots}
    return result


def color_view(scene, engine):
    scene.render.engine = engine
    scene.view_settings.view_transform = 'AgX' if engine != 'BLENDER_WORKBENCH' else 'Standard'
    scene.view_settings.exposure = 1.0 if engine == 'BLENDER_WORKBENCH' else .55
    scene.world.color = (.14, .16, .2)
    shading = scene.display.shading
    shading.light = 'STUDIO'
    shading.studiolight_rotate_z = -.30
    shading.color_type = 'MATERIAL'
    shading.show_shadows = True
    shading.show_cavity = True
    shading.cavity_type = 'WORLD'
    shading.curvature_ridge_factor = .85
    shading.curvature_valley_factor = .65
    shading.show_specular_highlight = True
    shading.background_type = 'WORLD'
    scene.display.render_aa = 'FXAA'


def mask_view(scene):
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.exposure = 0
    scene.world.color = (0, 0, 0)
    shading = scene.display.shading
    shading.light = 'FLAT'
    shading.color_type = 'OBJECT'
    shading.show_shadows = shading.show_cavity = shading.show_specular_highlight = False
    shading.background_type = 'WORLD'
    scene.display.render_aa = 'OFF'


def save_frame(scene, path, width, height):
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def set_camera(camera, shot, offset):
    t = offset / max(1, shot['frames'] - 1)
    eye = [a + (b - a) * t for a, b in zip(shot['eye'], shot['end_eye'])]
    aim(camera, eye, shot['aim'], shot['lens'])


def set_pose(rig, pose):
    rig['root'].location = pose['at']
    rig['root'].rotation_euler.z = radians(pose['yaw'])
    if 'head' in rig:
        rig['head'].rotation_euler.z = radians(pose['head'])
        for joint, side in zip(rig['arms'], ('left', 'right')):
            joint.rotation_euler = (-radians(pose[side]), 0, 0)
            joint.scale = (1, 1, 1)


def apply_grips(rigs, world, poses, frame):
    for grip in world.get('contacts', ()):
        lead = max(grip['start'] - frame, frame - grip['end'], 0)
        if lead >= 4:
            continue
        rig = rigs[grip['actor']]
        pose = poses[grip['actor']]
        prop = world['entities'][grip['prop']]
        target = hand_contact(prop, poses[grip['prop']]['at'], world['entities'][grip['actor']], pose)
        x, y, z = (a - b for a, b in zip(target, pose['at'], strict=True))
        angle = radians(-pose['yaw'])
        local = Vector((x*cos(angle) - y*sin(angle), x*sin(angle) + y*cos(angle), z))
        joint = rig['arms'][grip['hand'] == 'right']
        direction = local - joint.location
        weight = 1 - lead / 4
        turn = direction.to_track_quat('-Z', 'Y')
        joint.rotation_euler = joint.rotation_euler.to_quaternion().slerp(turn, weight).to_euler()
        joint.scale.z = 1 + (direction.length / rig['arm_length'] - 1)*weight


def play_world(rigs, world, frame):
    poses = {name: interpolate(entity['keys'], frame) for name, entity in world['entities'].items()}
    for name, pose in poses.items():
        rig = rigs[name]
        set_pose(rig, pose)
        if 'legs' in rig:
            keys = world['entities'][name]['keys']
            before = interpolate(keys, max(0, frame - 1))
            after = interpolate(keys, min(world['frames'], frame + 1))
            speed = (Vector(after['at']) - Vector(before['at'])).length * FPS / 2
            swing = min(.35, speed * .25) * sin(radians(frame * 26))
            for i, leg in enumerate(rig['legs']):
                leg.rotation_euler.x = swing if i == 0 else -swing
    apply_grips(rigs, world, poses, frame)


def signal_level(world, frame):
    keys = world.get('signals', [])
    for i in reversed(range(len(keys))):
        cue = keys[i]
        elapsed = frame - cue['frame']
        if elapsed < 0:
            continue
        if i == 0 or elapsed >= 4:
            return cue['level']
        previous = keys[i-1]['level']
        return previous + (cue['level']-previous)*elapsed/4
    return 1.


def world_frame(camera, rigs, world, shot, offset):
    set_camera(camera, shot, offset)
    play_world(rigs, world, shot['start'] + offset)


def export_project(scene, spec, framing, rigs, output):
    scene.frame_start, scene.frame_end = 1, spec['frames']
    for i in range(spec['frames']):
        frame = i + 1
        play_world(rigs, spec, i)
        for rig in rigs.values():
            root = rig['root']
            root.keyframe_insert(data_path='location', frame=frame)
            root.keyframe_insert(data_path='rotation_euler', frame=frame)
            if 'head' in rig:
                rig['head'].keyframe_insert(data_path='rotation_euler', frame=frame)
                for joint in rig['arms']:
                    joint.keyframe_insert(data_path='rotation_euler', frame=frame)
                    joint.keyframe_insert(data_path='scale', frame=frame)
                for leg in rig.get('legs', ()):
                    leg.keyframe_insert(data_path='rotation_euler', frame=frame)
    for row in spec['shots']:
        shot = framing[row['id']]['shot']
        data = bpy.data.cameras.new(shot['id'])
        camera = bpy.data.objects.new(shot['id'], data)
        scene.collection.objects.link(camera)
        data.clip_start = .02
        for offset in (0, shot['frames'] - 1):
            set_camera(camera, shot, offset)
            frame = shot['start'] + offset + 1
            camera.keyframe_insert(data_path='location', frame=frame)
            camera.keyframe_insert(data_path='rotation_euler', frame=frame)
        scene.timeline_markers.new(shot['id'], frame=shot['start'] + 1).camera = camera
    scene.frame_set(1)
    scene.render.filepath = '//frame-'
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(output / 'world.blend'))


def render(spec, output, frames, mode, engine, height):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.compression = 14
    scene.render.fps = FPS
    scene.render.threads_mode = 'FIXED'
    scene.render.threads = 6
    scene.world = bpy.data.worlds.new('Workshop atmosphere')
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes['Background'].inputs
    sky['Color'].default_value = (.24, .33, .52, 1)
    sky['Strength'].default_value = .30
    if engine == 'BLENDER_EEVEE_NEXT':
        scene.eevee.taa_render_samples = 8
    if engine == 'CYCLES':
        devices = bpy.context.preferences.addons['cycles'].preferences
        devices.compute_device_type = 'CUDA'
        devices.get_devices()
        available = [device for device in devices.devices if device.type == 'CUDA']
        if not available:
            raise RuntimeError('CUDA rendering was requested but Blender sees no CUDA GPUs')
        for device in devices.devices:
            device.use = device in available[:1]
        scene.cycles.device = 'GPU'
        scene.cycles.samples = 8
        scene.cycles.use_denoising = True
        scene.render.use_persistent_data = True
    light(scene, 'Window', (-2.5, -.55, 2.7), (0, .1, .35), (.60, .81, 1), 330, 2.6)
    light(scene, 'Bench', (1.6, -.5, 2.65), (0, .15, .60), (1, .71, .37), 240, 1.65)
    light(scene, 'Camera fill', (.3, -3.0, 2.5), (0, .4, 1.0), (.88, .92, 1), 170, 3.3)
    camera = bpy.data.objects.new('Perspective', bpy.data.cameras.new('Perspective'))
    scene.collection.objects.link(camera)
    camera.data.clip_start = .02
    scene.camera = camera

    fixed = []
    for name, spec_mesh in spec['meshes'].items():
        parts = [(name, spec_mesh['at'], spec_mesh['size'])]
        if name.endswith('window_frame') and spec_mesh['shape'] == 'box' and spec_mesh['rotate'] == [0, 0, 0]:
            x, y, z = spec_mesh['at']
            w, depth, h = spec_mesh['size']
            border = .065 * min(w, h)
            parts = [
                (f'{name}_{sign}_side', (x + sign * (w - border) / 2, y, z), (border, depth, h))
                for sign in (-1, 1)
            ] + [
                (f'{name}_{sign}_cross', (x, y, z + sign * (h - border) / 2), (w - 2 * border, depth, border))
                for sign in (-1, 1)
            ]
        for component, at, size in parts:
            obj = object_mesh(component, spec_mesh['shape'], spec_mesh['color'], at, size, spec_mesh['rotate'],
                              glow=.23 if name.endswith('window_glass') else 0)
            obj.color = (0, 0, 0, 1)
            fixed.append(obj)
    rigs = {}
    for index, (name, entity) in enumerate(spec['entities'].items()):
        if entity['kind'] == 'robot':
            rig = (robot if mechanical(entity) else human)(scene, name, entity)
        else:
            root = pivot(scene, name, (0, 0, 0))
            shell = object_mesh(name + '_body', entity['shape'], entity['color'], (0, 0, 0), entity['size'],
                                parent=root, finish='metal', radius=.012)
            badge = object_mesh(name + '_contact', 'box', '#e8b871', (0, 0, entity['size'][2] * .49),
                                (entity['size'][0] * .58, entity['size'][1] * .36, .009),
                                parent=root, finish='metal', radius=.003)
            rig = {'root': root, 'meshes': [shell, badge]}
        rigs[name] = rig
        for obj in rig['meshes']:
            obj.color = tuple(float(bool((index + 1) & bit)) for bit in (1, 2, 4)) + (1,)

    width = height * 16 // 9
    selected = frames or list(range(len(spec['shots'])))
    if mode in {'preview', 'refs', 'project', 'structure'}:
        scene.render.resolution_x, scene.render.resolution_y = width, height
        framing = framed_shots(scene, camera, rigs, spec)
        save(output / 'cameras.json', framing)
    else:
        framing = json.loads((output / 'cameras.json').read_text())
    color_view(scene, engine)
    if mode == 'project':
        export_project(scene, spec, framing, rigs, output)
        return
    spec = {**spec, 'shots': [framing[shot['id']]['shot'] for shot in spec['shots']]}
    if mode in {'preview', 'refs'}:
        refs = output / 'refs'
        refs.mkdir(exist_ok=True)
        shots = spec['shots']
        for index in selected:
            shot = shots[index]
            folder = output / shot['id']
            folder.mkdir(exist_ok=True)
            for frame in (0, shot['frames'] // 2, shot['frames'] - 1) if mode == 'preview' else (0,):
                world_frame(camera, rigs, spec, shot, frame)
                save_frame(scene, folder / (f'preview-{frame:03}.png' if mode == 'preview' else 'opening.png'),
                           width, height)
            for rig in rigs.values():
                for obj in rig['meshes']:
                    obj.hide_render = True
            set_camera(camera, shot, 0)
            save_frame(scene, folder / 'set.png', width, height)
            for rig in rigs.values():
                for obj in rig['meshes']:
                    obj.hide_render = False
        for obj in fixed:
            obj.hide_render = True
        for name, rig in rigs.items():
            entity = spec['entities'][name]
            for item in rigs.values():
                for obj in item['meshes']:
                    obj.hide_render = item is not rig
            set_pose(rig, {'at': (0, 0, 0), 'yaw': 0, 'head': 0, 'left': 0, 'right': 0})
            size = entity.get('height', max(entity.get('size', (1,))))
            z = size * .5 if entity['kind'] == 'robot' else 0
            camera.data.type = 'ORTHO'
            camera.data.ortho_scale = size * 1.34
            aim(camera, (.90 * size, -2.4 * size, z + .70 * size), (0, 0, z), 45)
            save_frame(scene, refs / f'{name}.png', 400, 400)
        return

    for index in selected:
        shot = spec['shots'][index]
        folder = output / shot['id']
        folder.mkdir(exist_ok=True)
        for flavor in ('guide', 'labels'):
            directory = folder / flavor
            directory.mkdir(exist_ok=True)
            if flavor == 'labels':
                mask_view(scene)
            else:
                color_view(scene, engine)
                if mode == 'structure':
                    scene.render.engine = 'BLENDER_WORKBENCH'
                    scene.view_settings.view_transform = 'Standard'
                    scene.view_settings.exposure = 0
                    scene.display.shading.color_type = 'MATERIAL' if spec.get('contacts') else 'SINGLE'
                    scene.display.shading.single_color = (.66, .66, .66)
                    scene.display.shading.show_specular_highlight = False
            for frame in range(shot['frames']):
                filename = directory / f'{frame:04}.png'
                if filename.exists():
                    continue
                world_frame(camera, rigs, spec, shot, frame)
                if flavor == 'guide' and spec.get('signals'):
                    scene.view_settings.exposure = log2(signal_level(spec, shot['start'] + frame))
                save_frame(scene, filename, width if flavor == 'guide' else 320,
                           height if flavor == 'guide' else 180)
            print(f"{shot['id']}: {flavor} {shot['frames']} frames", flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--world', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--mode', choices=('preview', 'refs', 'full', 'project', 'structure'), required=True)
    parser.add_argument('--engine', choices=('BLENDER_WORKBENCH', 'BLENDER_EEVEE_NEXT', 'CYCLES'),
                        default='BLENDER_WORKBENCH')
    parser.add_argument('--height', type=int, default=540)
    parser.add_argument('--shot', type=int, action='append', help='Zero-indexed shot number')
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    args.out.mkdir(parents=True, exist_ok=True)
    render(json.loads(args.world.read_text()), args.out, args.shot, args.mode, args.engine, args.height)
