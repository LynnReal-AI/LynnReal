"""Blender batch entry point for the validated layout JSON."""
import json
import math
from pathlib import Path
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector


def mesh(part, matrix, *, neutral=False):
    shape = part["shape"]
    if shape == "box":
        bpy.ops.mesh.primitive_cube_add(size=1)
    elif shape == "sphere":
        bpy.ops.mesh.primitive_uv_sphere_add(radius=.5, segments=12, ring_count=8)
    elif shape == "cylinder":
        bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=.5, depth=1)
    elif shape == "cone":
        bpy.ops.mesh.primitive_cone_add(vertices=12, radius1=.5, depth=1)
    else:
        bpy.ops.mesh.primitive_torus_add(major_segments=16, minor_segments=8, major_radius=.38, minor_radius=.12)
    obj = bpy.context.object
    obj.location = part["at"]
    obj.rotation_euler = [math.radians(v) for v in part["rotate"]]
    size = part["size"]
    obj.scale = (size[0], size[1], size[2] / .24) if shape == "torus" else size
    bpy.context.view_layer.update()
    obj.matrix_world = matrix @ obj.matrix_world
    shade = "bdbdbd" if neutral else part["color"].lower().removeprefix("#")
    mat = bpy.data.materials.get(shade)
    if mat is None:
        mat = bpy.data.materials.new(shade)
        channels = [(int(shade[i:i+2], 16) / 255) ** 2.2 for i in (0, 2, 4)]
        mat.diffuse_color = (*channels, 1)
        mat.use_nodes = True
        material = mat.node_tree.nodes.get("Principled BSDF")
        material.inputs["Base Color"].default_value = (*channels, 1)
        material.inputs["Roughness"].default_value = .85
    obj.data.materials.append(mat)
    return obj


def asset(parts, at=(0, 0, 0), yaw=0, *, neutral=False):
    transform = Matrix.Translation(Vector(at)) @ Matrix.Rotation(math.radians(yaw), 4, "Z")
    return [mesh(part, transform, neutral=neutral) for part in parts]


def reset():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 4
    scene.cycles.use_denoising = True
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes.get("Background")
    background.inputs["Color"].default_value = (.65, .65, .65, 1)
    background.inputs["Strength"].default_value = .3
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    return scene


def lens(scene, eye, target, focal_length, extent):
    direction = Vector(target) - Vector(eye)
    camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    scene.collection.objects.link(camera)
    camera.location = eye
    if math.hypot(direction.x, direction.y) < 1e-7:
        camera.rotation_euler = (0 if direction.z < 0 else math.pi, 0, 0)
    else:
        camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    camera.data.lens = focal_length
    camera.data.clip_start = .02
    scene.camera = camera
    light = bpy.data.objects.new("Softbox", bpy.data.lights.new("Softbox", "AREA"))
    scene.collection.objects.link(light)
    light.location = Vector(target) + Vector((-2.5, -3, 5)) * extent
    light.rotation_euler = (Vector(target) - light.location).to_track_quat("-Z", "Y").to_euler()
    light.data.size = 5 * extent
    light.data.energy = 700 * extent**2
    return camera, light


def image(scene, path, width, height, *, transparent=False):
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = transparent
    scene.render.image_settings.color_mode = "RGBA" if transparent else "RGB"
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def render_asset(directory, name, parts):
    scene = reset()
    objects = asset(parts)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(directory / f"{name}.glb"), export_format="GLB",
                              use_selection=True)
    vertices = [obj.matrix_world @ Vector(corner) for obj in objects for corner in obj.bound_box]
    minimum = Vector(tuple(min(v[i] for v in vertices) for i in range(3)))
    maximum = Vector(tuple(max(v[i] for v in vertices) for i in range(3)))
    bounds = maximum - minimum
    center = (minimum + maximum) * .5
    size = max(.2, bounds.length)
    isolated = not name.startswith("location-")
    offsets = ((0, -2.2, .16), (2.2, 0, .16), (0, 2.2, .16)) if isolated else ((1.1, -1.9, 1.1),)
    for index, offset in enumerate(offsets, 1):
        camera, light = lens(scene, center + Vector(offset) * size, center, 52, size)
        if isolated:
            camera.data.type = "ORTHO"
            camera.data.ortho_scale = size * 1.16
        image(scene, directory / f"{name}-{index}.png", 240 if isolated else 640, 256 if isolated else 360,
              transparent=isolated)
        bpy.data.objects.remove(camera, do_unlink=True)
        bpy.data.objects.remove(light, do_unlink=True)


def screen_footprint(scene, camera, objects):
    points = [world_to_camera_view(scene, camera, obj.matrix_world @ Vector(corner))
              for obj in objects for corner in obj.bound_box]
    projected = [point for point in points if point.z > camera.data.clip_start]
    if not projected:
        return None
    x0, x1 = min(point.x for point in projected), max(point.x for point in projected)
    y0, y1 = min(point.y for point in projected), max(point.y for point in projected)
    if x1 < 0 or x0 > 1 or y1 < 0 or y0 > 1:
        return None
    width_center = (max(0, x0) + min(1, x1)) / 2
    height_center = (max(0, y0) + min(1, y1)) / 2
    return [round(width_center, 3), round(1 - height_center, 3)]


def camera_observations(scene, camera, target, set_parts, labels):
    eye = camera.location
    direction = Vector(target) - eye
    ray = direction.normalized()
    near = camera.data.clip_start
    contacts = []
    for obj, part in set_parts:
        if part["shape"] != "box":
            continue
        local = obj.matrix_world.inverted()
        if any(max(abs(value) for value in local @ point) <= .50001
               for point in (eye, eye + near * ray)):
            contacts.append({"mesh": labels[obj.name], "center_m": part["at"], "size_m": part["size"]})
    hit, point, _, _, obj, _ = scene.ray_cast(bpy.context.evaluated_depsgraph_get(), eye + near * ray,
                                              ray, distance=max(0, direction.length - near - .025))
    return {
        "lens_intersects_set": contacts,
        "center_ray_before_target": {"mesh": labels[obj.name], "distance_m": round((point - eye).length, 3)}
        if hit and obj.name in labels else None,
    }


def fit_inside_set(scene, camera, target, set_parts):
    target = Vector(target)
    offset = camera.location - target
    distance = offset.length
    outward = offset.normalized()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    hit, _, _, _, obstacle, _ = scene.ray_cast(depsgraph, camera.location, -outward,
                                               distance=max(0, distance - .35))
    if not hit:
        return None
    for obj, part in set_parts:
        sx, sy, sz = part["size"]
        if (obj.name != obstacle.name or part["shape"] != "box"
                or min(sx, sy) > .18 or max(sx, sy) < 1.2 or sz < 1.4):
            continue
        inverse = obj.matrix_world.inverted()
        inner_origin = inverse @ target
        if max(abs(coord) for coord in inner_origin) <= .5:
            return None
        intersects, point, _, _ = obj.ray_cast(inner_origin, inverse.to_3x3() @ outward)
        if not intersects:
            return None
        clear = (obj.matrix_world @ point - target).length - .18
        if not .5 <= clear < distance:
            return None
        camera.location = target + clear * outward
        camera.data.lens = max(14, camera.data.lens * clear / distance)
        bpy.context.view_layer.update()
        return {"eye": list(camera.location), "lens_mm": camera.data.lens,
                "reason": "Moved the camera inside the foreground wall while keeping the viewing axis"}
    return None


def projected_subjects(scene, camera, subjects, set_parts, labels, *, allow_cutaway=True):
    graph = bpy.context.evaluated_depsgraph_get()
    eye = camera.location
    obstacles = {}
    visible = []
    for key, objects in subjects.items():
        hits = set()
        for obj in objects:
            # A reel's center can be open or covered by a support. Sample real
            # mesh faces as well so the check can see the visible rim.
            faces = obj.data.polygons
            points = (obj.matrix_world.translation,
                      *(obj.matrix_world @ faces[i].center for i in range(0, len(faces), max(1, len(faces) // 9))))
            for point in points:
                uv = world_to_camera_view(scene, camera, point)
                if uv.z <= camera.data.clip_start or not (0 <= uv.x <= 1 and 0 <= uv.y <= 1):
                    continue
                ray = point - eye
                touched, _, _, _, first, _ = scene.ray_cast(graph, eye, ray.normalized(), distance=ray.length + .02)
                if touched:
                    hits.add(first.name)
                    if labels.get(first.name) == key:
                        break
            if any(labels.get(name) == key for name in hits):
                break
        obstacles[key] = hits
        if any(labels.get(name) == key for name in hits):
            visible.append(key)
    if allow_cutaway and subjects and not visible:
        common = set.intersection(*obstacles.values())
        for wall, part in set_parts:
            sx, sy, sz = part["size"]
            if wall.name in common and part["shape"] == "box" and min(sx, sy) <= .18 and max(sx, sy) >= 1.2 and sz >= 1.4:
                wall.hide_render = wall.hide_viewport = True
                bpy.context.view_layer.update()
                repaired, _ = projected_subjects(scene, camera, subjects, [], labels)
                return repaired, labels[wall.name]
    return visible, None


def reframe_subjects(scene, camera, subject_nodes, set_parts, labels, original_target):
    """Find a clear lens position with the authored world placements held fixed."""
    if not subject_nodes:
        return None
    eye, rotation, focal = camera.location.copy(), camera.rotation_euler.copy(), camera.data.lens
    vertices = [node.matrix_world @ Vector(corner) for objects in subject_nodes.values()
                for node in objects for corner in node.bound_box]
    minimum = Vector([min(v[i] for v in vertices) for i in range(3)])
    maximum = Vector([max(v[i] for v in vertices) for i in range(3)])
    center = (minimum + maximum) * .5
    radius = max(.10, (maximum - minimum).length / 2)
    offset = eye - Vector(original_target)
    yaw = math.degrees(math.atan2(offset.x, -offset.y))
    tilt = math.degrees(math.atan2(offset.z, math.hypot(offset.x, offset.y)))
    trial_focal = min(focal, 44)
    distance = max(.55, radius * (1 + trial_focal / 21))
    headings = (0, -15, 15, -32, 32, -55, 55)
    elevations = sorted({max(18, min(tilt, 84)), 32, 45, 60, 75}, key=lambda value: abs(value - tilt))
    camera.data.lens = trial_focal
    for elevation in elevations:
        vertical = math.radians(elevation)
        for deviation in headings:
            heading = math.radians(yaw + deviation)
            direction = Vector((math.cos(vertical) * math.sin(heading), -math.cos(vertical) * math.cos(heading),
                                math.sin(vertical)))
            for multiplier in (1., .76, 1.28):
                camera.location = center + direction * (distance * multiplier)
                camera.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
                bpy.context.view_layer.update()
                physical = camera_observations(scene, camera, center, set_parts, labels)
                if physical["lens_intersects_set"]:
                    continue
                visible, _ = projected_subjects(scene, camera, subject_nodes, [], labels, allow_cutaway=False)
                if set(visible) == set(subject_nodes):
                    return {"eye": list(camera.location), "target": list(center), "lens": camera.data.lens}
    camera.location, camera.rotation_euler, camera.data.lens = eye, rotation, focal
    bpy.context.view_layer.update()
    return None


def main(directory):
    spec = json.loads((directory / "stage.json").read_text())
    if not spec.get("layout_preview"):
        for name, parts in spec["assets"].items():
            render_asset(directory, name, parts)
    screen = {}
    closing_screen = {}
    diagnostics = {}
    for number, shot in spec["shots"].items():
        scene = reset()
        location = spec["locations"][number]
        parts = spec["assets"][f"location-{location}"]
        set_parts = list(zip(asset(parts, neutral=True), parts, strict=True))
        labels = {obj.name: f"{location} set part {i}" for i, (obj, _) in enumerate(set_parts, 1)}
        instances = {}
        for kind, label in (("cast", "character"), ("props", "prop")):
            for identifier, instance in shot[kind].items():
                if instance is not None:
                    instances[identifier] = asset(spec["assets"][f"{label}-{identifier}"],
                                                  instance["at"], instance["yaw"], neutral=True)
                    labels.update((obj.name, identifier) for obj in instances[identifier])
        cam = shot["camera"]
        camera, _ = lens(scene, cam["eye"], cam["target"], cam["lens"], 1)
        scene.render.resolution_x, scene.render.resolution_y = 640, 360
        bpy.context.view_layer.update()
        fitted = fit_inside_set(scene, camera, cam["target"], set_parts)
        cast = {key: nodes for key, nodes in instances.items() if key in shot["cast"]}
        focus = Vector(cam["target"])
        detail = camera.data.lens >= 40 or (camera.location - focus).length < 1.0
        props = {key: nodes for key, nodes in instances.items() if key in shot["props"]}
        focal_props = {key: nodes for key, nodes in props.items() if detail
                       and min((node.matrix_world.translation - focus).length for node in nodes) < .3}
        if not focal_props and props and spec.get("coverage", {}).get(number) == "detail":
            key = min(props, key=lambda name: min((node.matrix_world.translation - focus).length for node in props[name]))
            focal_props = {key: props[key]}
        primary = focal_props or cast or instances
        visible, section = projected_subjects(scene, camera, primary, set_parts, labels, allow_cutaway=False)
        adjusted = None
        if spec.get("layout_preview"):
            physical = camera_observations(scene, camera, cam["target"], set_parts, labels)
            if physical["lens_intersects_set"] or set(primary) != set(visible):
                adjusted = reframe_subjects(scene, camera, primary, set_parts, labels, cam["target"])
        if adjusted is not None:
            visible, section = projected_subjects(scene, camera, primary, set_parts, labels, allow_cutaway=False)
        elif not visible:
            visible, section = projected_subjects(scene, camera, primary, set_parts, labels)
        screen[number] = {key: screen_footprint(scene, camera, nodes) for key, nodes in instances.items()}
        if "closing" in shot:
            closing_screen[number] = {}
            for group, label in (("cast", "character"), ("props", "prop")):
                for key, placement in shot["closing"][group].items():
                    if placement is None:
                        continue
                    parts = spec["assets"][f"{label}-{key}"]
                    base, height = placement["at"], max(part["at"][2] + part["size"][2] / 2 for part in parts)
                    point = world_to_camera_view(scene, camera, Vector((base[0], base[1], base[2] + .5 * height)))
                    if point.z > camera.data.clip_start and 0 <= point.x <= 1 and 0 <= point.y <= 1:
                        closing_screen[number][key] = [round(point.x, 3), round(1 - point.y, 3)]
        if spec.get("layout_preview"):
            active_set = [(obj, part) for obj, part in set_parts if not obj.hide_render]
            target = adjusted["target"] if adjusted is not None else cam["target"]
            diagnostics[number] = camera_observations(scene, camera, target, active_set, labels)
            diagnostics[number]["expected_subjects"] = list(primary)
            diagnostics[number]["visible_subjects"] = visible
            if adjusted is not None:
                diagnostics[number]["reframed_camera"] = adjusted
            if section:
                diagnostics[number]["foreground_cutaway"] = section
            if fitted is not None:
                diagnostics[number]["camera_fit"] = fitted
        image(scene, directory / f"shot-{number}.png", 640, 360)
    (directory / "screen-positions.json").write_text(json.dumps(screen))
    if closing_screen:
        (directory / "closing-screen-positions.json").write_text(json.dumps(closing_screen))
    if spec.get("layout_preview"):
        (directory / "camera-observations.json").write_text(json.dumps(diagnostics))


if __name__ == "__main__":
    main(Path(sys.argv[sys.argv.index("--") + 1]))
