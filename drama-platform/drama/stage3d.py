"""Validated scene geometry and camera blocking authored by the story director."""
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from .state import read, write
from .story_plan import ask, text

MODE = "stage3d"
SHAPES = ("box", "sphere", "cylinder", "cone", "torus")
COMPONENTS = {
    "prop": ("body", "attachment", "support", "trim", "marking", "left_detail", "right_detail"),
    "location": ("ground", "backdrop", "left_boundary", "right_boundary", "overhead",
                 "primary_landmark", "secondary_landmark", "tertiary_landmark"),
}
TURNTABLE_VIEWS = (
    ("front", "orthographic camera directly in front of the subject"),
    ("profile", "orthographic camera ninety degrees to the right of the front, showing the true right profile"),
    ("rear", "orthographic camera directly behind the subject"),
)


def white_background(source, target):
    from PIL import Image

    with Image.open(source) as image:
        foreground = image.convert("RGBA")
        output = Image.new("RGB", foreground.size, "white")
        output.paste(foreground, mask=foreground.getchannel("A"))
        output.save(target)


def has_white_margin(source):
    from PIL import Image, ImageChops

    with Image.open(source) as image:
        rgb = image.convert("RGB")
        rgb.thumbnail((240, 240))
        red, green, blue = rgb.split()
        white = ImageChops.darker(ImageChops.darker(red, green), blue)
    width, height = white.size
    dx, dy = max(1, width // 12), max(1, height // 12)
    for rectangle in ((0, 0, width, dy), (0, height - dy, width, height),
                      (0, 0, dx, height), (width - dx, 0, width, height)):
        edge = white.crop(rectangle)
        if sum(edge.histogram()[235:]) < .85 * edge.width * edge.height:
            return False
    return True


def turnaround_sheet(views, target):
    from PIL import Image, ImageChops

    panel_width, panel_height = 320, 384
    sheet = Image.new("RGB", (panel_width * len(TURNTABLE_VIEWS), panel_height), "white")
    crops = []
    for view in views:
        with Image.open(view) as picture:
            white = Image.new("L", picture.size, 255)
            difference = ImageChops.difference(picture.convert("L"), white)
            bounds = difference.point(lambda value: 255 if value >= 24 else 0).getbbox()
            if bounds is None:
                raise ValueError("The view does not show a visible subject on white")
            crops.append(picture.convert("RGB").crop(bounds))
    if len(crops) != len(TURNTABLE_VIEWS):
        raise ValueError("A turnaround requires a front, profile, and rear view")
    scale = min((panel_width - 40) / max(crop.width for crop in crops),
                (panel_height - 40) / max(crop.height for crop in crops))
    for index, crop in enumerate(crops):
        panel = crop.resize((max(1, round(crop.width * scale)), max(1, round(crop.height * scale))),
                            Image.Resampling.LANCZOS)
        left = index * panel_width + (panel_width - panel.width) // 2
        sheet.paste(panel, (left, (panel_height - panel.height) // 2))
    with TemporaryDirectory(dir=target.parent, prefix=".turnaround-") as scratch:
        pending = Path(scratch) / target.name
        sheet.save(pending)
        pending.replace(target)


def json_object(properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def triplet_schema(minimum=-100, maximum=100):
    return {"type": "array", "items": {"type": "number", "minimum": minimum, "maximum": maximum},
            "minItems": 3, "maxItems": 3}


def vector(value, name, *, length=3, minimum=-100, maximum=100):
    if (not isinstance(value, list) or len(value) != length
            or any(type(v) not in (int, float) or not math.isfinite(v) or not minimum <= v <= maximum for v in value)):
        raise ValueError(f"{name} needs {length} numbers between {minimum} and {maximum}")
    return value


def number(value, name, minimum, maximum):
    return vector([value], name, length=1, minimum=minimum, maximum=maximum)[0]


def asset_parts(raw, limit, *, kind=None):
    if not isinstance(raw, dict) or set(raw) != {"parts"}:
        raise ValueError("Return a root object whose only key is parts, with new geometry from the design")
    parts = raw["parts"]
    if not isinstance(parts, list) or not 1 <= len(parts) <= limit:
        raise ValueError(f"Specify 1 to {limit} mesh parts")
    result = []
    for part in parts:
        if isinstance(part, list):
            if len(part) != 5:
                raise ValueError("A mesh row is [shape, color, center, size, rotation]")
            part = dict(zip(("shape", "color", "at", "size", "rotate"), part, strict=True))
        shape, color = part["shape"], part["color"]
        if shape not in SHAPES or not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            raise ValueError("Each part needs a supported mesh shape and hex material color")
        result.append({"shape": shape, "color": color,
                       "at": vector(part["at"], "mesh center"),
                       "size": vector(part["size"], "full mesh dimensions", minimum=.005, maximum=80),
                       "rotate": vector(part.get("rotate", [0, 0, 0]), "mesh rotation", minimum=-360, maximum=360)})
    if kind is not None and len({tuple(item["at"]) for item in result}) < (4 if kind == "character" else 1):
        raise ValueError("Model the distinct body parts of the character at different coordinates")
    return result


def component_schema(kind):
    mesh = json_object({"shape": {"enum": list(SHAPES)},
                        "color": {"type": "string", "pattern": "^#[0-9a-fA-F]{6}$"},
                        "at": triplet_schema(), "size": triplet_schema(.005, 80), "rotate": triplet_schema(-360, 360)})
    main, *optional = COMPONENTS[kind]
    return {"type": "object", "properties": {name: mesh for name in (main, *optional)},
            "required": [main], "additionalProperties": False}


def asset_components(raw, kind):
    slots = COMPONENTS[kind]
    if not isinstance(raw, dict) or not set(raw) <= set(slots) or raw.get(slots[0]) is None:
        raise ValueError("Return the required base component and include only the named features you need")
    parts = asset_parts({"parts": [raw[slot] for slot in slots if raw.get(slot) is not None]}, len(slots))
    distinct = []
    for part in parts:
        if any(part == original for original in distinct):
            continue
        distinct.append(part)
    return distinct


def participants(shot, kind):
    if kind == "character":
        return shot["cast"]
    return list(shot.get("prop_states", shot.get("props", {})))


def shared_cut_placements(shots):
    result = {}
    for left, right in zip(shots, shots[1:]):
        if left["location"] != right["location"] or right["transition"] == "time_jump":
            continue
        result[str(left["number"])] = {
            group: sorted(participants(left, kind))
            for group, kind in (("cast", "character"), ("props", "prop"))
        }
    return result


def layout_schema(shots, handoffs=None):
    position = {"anyOf": [json_object({"at": triplet_schema(),
                                     "yaw": {"type": "number", "minimum": -360, "maximum": 360}}), {"type": "null"}]}
    camera = json_object({"target": triplet_schema(), "distance": {"type": "number", "minimum": .25, "maximum": 80},
                          "azimuth": {"type": "number", "minimum": -180, "maximum": 180},
                          "elevation": {"type": "number", "minimum": -90, "maximum": 90},
                          "lens": {"type": "number", "minimum": 14, "maximum": 120}})
    result = {}
    for shot in shots:
        key = str(shot["number"])
        fields = {"cast": json_object({actor: position for actor in participants(shot, "character")}),
                  "props": json_object({prop: position for prop in participants(shot, "prop")}),
                  "camera": camera}
        if key in (handoffs or {}):
            fields["closing"] = json_object({group: json_object(dict.fromkeys(names, position))
                                             for group, names in handoffs[key].items()})
        result[key] = json_object(fields)
    return json_object({"shots": json_object(result)})


def placement(value):
    if value is None:  # Explicitly off camera or fully occluded.
        return None
    return {"at": vector(value["at"], "instance position"),
            "yaw": number(value.get("yaw", 0), "instance yaw", -360, 360)}


def camera_pose(camera, number_of_shot):
    target = vector(camera["target"], "camera target")
    if "eye" in camera:
        eye = vector(camera["eye"], "camera eye")
        if math.dist(eye, target) < .25:
            raise ValueError(f"Shot {number_of_shot} camera and target must be at least 0.25 m apart")
    else:
        distance = number(camera["distance"], "camera distance", .25, 80)
        azimuth = math.radians(number(camera["azimuth"], "camera azimuth", -180, 180))
        elevation = math.radians(number(camera["elevation"], "camera elevation", -90, 90))
        horizontal = distance * math.cos(elevation)
        offset = [horizontal * math.sin(azimuth), -horizontal * math.cos(azimuth), distance * math.sin(elevation)]
        eye = [point + delta for point, delta in zip(target, offset, strict=True)]
    return {"eye": eye, "target": target, "lens": number(camera["lens"], "lens mm", 14, 120)}


def validate_layout(raw, shots, previous_camera=None, *, handoffs=None, previous_layout=None):
    rows = raw["shots"]
    if not isinstance(rows, dict) or set(rows) != {str(shot["number"]) for shot in shots}:
        raise ValueError("Return one layout per requested shot number")
    handoffs = handoffs or {}
    result = {}
    for shot in shots:
        key = str(shot["number"])
        row = rows[key]
        pose = camera_pose(row["camera"], key)
        instances = {}
        boundary = previous_layout.get("world_at_cut", previous_layout.get("closing", {})) if previous_layout else {}
        for part, kind in (("cast", "character"), ("props", "prop")):
            if not isinstance(row[part], dict) or set(row[part]) != set(participants(shot, kind)):
                raise ValueError(f"Shot {key} {part} must contain each assigned ID once, using null for offscreen")
            instances[part] = {name: placement(value) for name, value in row[part].items()}
            for name, pose_at_cut in boundary.get(part, {}).items():
                # The same person can remain offscreen throughout a reverse angle.
                if pose_at_cut is not None and instances[part].get(name) is not None:
                    instances[part][name] = pose_at_cut
        visible = [tuple(item["at"]) for item in instances["cast"].values() if item is not None]
        for line in shot.get("dialogue") or []:
            if not line.get("offscreen") and instances["cast"].get(line["speaker"]) is None:
                raise ValueError(f"Shot {key} omits the on-screen actor speaking a line")
        if len(visible) != len(set(visible)):
            raise ValueError(f"Shot {key} places two people at one position")
        coverage = shot.get("camera")
        if (previous_camera is not None and shot.get("transition") == "cut"
                and coverage != previous_camera[0] and pose == previous_camera[1]):
            raise ValueError(f"Shot {key} changes coverage. Change the camera position, aim or focal length to frame it.")
        result[key] = {**instances, "camera": pose}
        if key in handoffs:
            closing = row["closing"]
            if closing.keys() != handoffs[key].keys() or any(
                set(closing[group]) != set(names) for group, names in handoffs[key].items()
            ):
                raise ValueError(f"Keep the same cast and props at the boundary after shot {key}")
            result[key]["closing"] = {group: {name: placement(value) for name, value in placements.items()}
                                      for group, placements in closing.items()}
            result[key]["world_at_cut"] = {
                group: {**boundary.get(group, {}),
                        **{name: value if value is not None else instances[group][name]
                           for name, value in positions.items()
                           if value is not None or instances[group][name] is not None}}
                for group, positions in result[key]["closing"].items()
            }
        previous_layout = result[key]
        previous_camera = (coverage, pose)
    return result


def blender_scene(blender, directory, log):
    script = Path(__file__).with_name("stage3d_blender.py")
    with log.open("ab") as stream:
        subprocess.run([blender, "--background", "--factory-startup", "--threads", "4", "--python-exit-code", "1",
                        "--python", str(script), "--", str(directory)], check=True, timeout=900,
                       stdout=stream, stderr=subprocess.STDOUT)


def layout_review(complete, layouts, catalog, batch, metrics, checkpoint, blender):
    from PIL import Image

    base = checkpoint / "layout-previews"
    base.mkdir(mode=0o700, exist_ok=True)
    details = {"assets": catalog, "shots": layouts, "layout_preview": True, "camera_observations": 4,
               "locations": {str(shot["number"]): shot["location"] for shot in batch},
               "coverage": {str(shot["number"]): shot.get("camera") for shot in batch}}
    digest = hashlib.sha256(json.dumps(details, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:20]
    directory = base / digest
    if not directory.exists():
        with TemporaryDirectory(dir=base, prefix=".layout-") as scratch:
            pending = Path(scratch) / "render"
            pending.mkdir()
            write(pending / "stage.json", details)
            blender_scene(blender, pending, checkpoint / "layout-preview.log")
            pending.rename(directory)
    observations = read(directory / "camera-observations.json")
    screen = read(directory / "screen-positions.json")
    for key, camera in observations.items():
        camera["projected_screen_centers"] = screen[key]
        with Image.open(directory / f"shot-{key}.png") as preview:
            camera["black_preview"] = preview.convert("L").getextrema()[1] < 8
    verified = {key: {"approved": True, "evidence": "Each planned visible subject projects inside the camera view."}
                for key, camera in observations.items()
                if camera.get("expected_subjects") and not camera["lens_intersects_set"] and not camera["black_preview"]
                and set(camera["expected_subjects"]) == set(camera["visible_subjects"])}
    unchecked = {key: camera for key, camera in observations.items() if key not in verified}
    if not unchecked:
        return verified, observations
    batch = [shot for shot in batch if str(shot["number"]) in unchecked]

    def with_images(query):
        message = query["messages"][-1]
        message["content"] = [{"type": "text", "text": message["content"]},
                              *[{"type": "image", "image": str(directory / f"shot-{shot['number']}.png")}
                                for shot in batch]]
        return complete(query)

    def verify(result):
        reviewed = result["shots"]
        if reviewed.keys() != unchecked.keys():
            raise ValueError("State whether each supplied shot is usable")
        decisions = {}
        for key, camera in unchecked.items():
            approved = reviewed[key]["approved"]
            if type(approved) is not bool:
                raise ValueError(f"State whether the blocking of shot {key} is usable")
            evidence = text(reviewed[key]["evidence"], "visible layout evidence", limit=420)
            if camera["lens_intersects_set"]:
                meshes = ", ".join(part["mesh"] for part in camera["lens_intersects_set"])
                evidence = f"Move the lens off {meshes}. {evidence}"
                approved = False
            if camera["black_preview"]:
                evidence = f"The rendered frame is black. Aim from a clear vantage point. {evidence}"
                approved = False
            decisions[key] = {"approved": approved, "evidence": evidence}
        return decisions

    decision = json_object({"approved": {"type": "boolean"}, "evidence": {"type": "string"}})
    reviewed = ask(with_images, f"layout review {digest}", (
        "Review the actual low-poly opening frames in the same order as the requested shots. Judge camera height, "
        "framing, starting actor positions, readable prop location, and physical contact with the set and other "
        "actors. Gray boxes and stand-ins are expected. Judge the arrangement and screen direction. DiT will "
        "supply realistic anatomy, fine grips, surfaces and lighting. Allow planned close-up crops, "
        "occlusion and offscreen cast. Flag floating standing actors, major misframing of the action, geometry "
        "blocking the main subject and angles that contradict the storyboard. Use camera_observations to locate "
        "lens contact and foreground obstructions; a center ray hit on the intended subject can be correct. "
        "Judge each shot independently. For a failing shot give an actionable change in camera position, aim, "
        "lens, or participant coordinates. Give one short visible reason per shot."
    ), {"shots_in_image_order": [{key: shot[key] for key in ("number", "framing", "start_state", "action")}
                                for shot in batch], "blocking": {key: layouts[key] for key in unchecked},
        "camera_observations": unchecked},
        140 * len(batch), verify, metrics, checkpoint,
        output_schema=json_object({"shots": json_object({key: decision for key in unchecked})}))
    return {**verified, **reviewed}, observations


def plan_geometry(complete, plan, metrics, checkpoint, progress=None, *, blender="blender", retries=0):
    """Ask Qwen for real primitive meshes and meter-scale framing in bounded requests."""
    from .stage3d_human import humanoid_parts, humanoid_schema

    bible = plan["story"]
    catalog = {}
    asset_total = sum(len(bible[key]) for key in ("cast", "props", "locations"))
    if progress:
        write(progress, {"phase": "blocking", "step": 0, "steps": asset_total + len(plan["shots"])})
    for kind, cards in (("character", bible["cast"]), ("prop", bible["props"]), ("location", bible["locations"])):
        entries = list(cards.items())
        if kind == "character":
            schema, normalize, budget = humanoid_schema(), humanoid_parts, 325
            direction = (
                "Give each actor a simple standing proxy. Set height in meters, broad proportions, dominant "
                "hair and wardrobe colors. Use the same proxy for the actor in all shots. "
                "Body proportions are fractions of total height; typical adult head .125 and legs .47. "
                "Face is skin color for a human and face plate color for a robot."
            )
        else:
            schema, normalize, budget = component_schema(kind), lambda raw: asset_components(raw, kind), 540
            direction = (
                "Use only the primitives needed to preserve an asset's silhouette and orientation. Use meters, "
                "Z up and -Y as front. Give XYZ center, full XYZ dimensions, and rotation in degrees. "
                "A prop usually needs one body with an optional major attachment and its supporting point at the origin. "
                "Use a torus if the opening defines the prop. A set needs only its walkable floor, large boundaries "
                "and the fixed landmarks seen in the shots. Use horizontal surfaces for tables or counters. "
                "Leave room for actors, props and cameras. Place each tracked object separately. "
                "Leave fine surface, ornament and lighting to the video model."
            )
        for start in range(0, len(entries), 3):
            batch = {f"{kind}-{key}": card for key, card in entries[start:start + 3]}

            def verify_assets(raw):
                if raw.keys() != batch.keys():
                    raise ValueError("Return each requested proxy by its existing asset ID")
                return {name: normalize(spec) for name, spec in raw.items()}

            designs = ask(complete, f"proxy {next(iter(batch))}", direction,
                          {"kind": kind, "assets": batch, "style": bible["style"],
                           "tracked_objects": [prop["name"] for prop in bible["props"].values()]},
                          budget * len(batch), verify_assets, metrics, checkpoint,
                          output_schema=json_object(dict.fromkeys(batch, schema)))
            catalog.update(designs)
            if progress:
                write(progress, {"phase": "blocking", "step": len(catalog), "steps": asset_total + len(plan["shots"])})
    layouts = {}
    shots = plan["shots"]
    handoffs = shared_cut_placements(shots)
    for begin in range(0, len(shots), 3):
        batch = shots[begin:begin + 3]
        places = {shot["location"] for shot in batch}
        subset = {key: catalog[f"location-{key}"] for key in sorted(places)}
        actors = {key: bible["cast"][key]["name"] for shot in batch for key in shot["cast"]}
        props = {key: bible["props"][key]["name"] for shot in batch for key in participants(shot, "prop")}
        previous = layouts.get(str(shots[begin - 1]["number"])) if begin else None
        previous_camera = (shots[begin - 1].get("camera"), previous["camera"]) if previous else None
        direction = (
            "Block each shot's first frame with rough placements and a camera. Refined appearance comes later. "
            "Use the same meter scale and character identity across cuts. Place every in-frame participant or prop "
            "once by its specified ID. Set an assigned but truly off-camera ID to null, including an off-screen voice "
            "whose body is absent. A placement is {at:[x,y,z],yaw:degrees}. Use the physical start state for each prop. "
            "Keep mounted props on the stated host surface and hand-held props near their owner's starting grasp. "
            "Use the floor height for each standing proxy's origin when the actor is on the floor or sitting "
            "on normal furniture. The DiT still will render the described actual posture. "
            "Use the camera position and focal length to achieve framing. For an insert, move close to the subject "
            "and aim at the exact action point. Use the planned camera height and angle for each new setup. "
            "Choose camera target in meters and distance from it. Azimuth 0 is toward the front of the set "
            "(negative Y), 90 is right (positive X), and 180 is behind. Positive elevation raises the camera. "
            "Elevation 90 is straight down. Respect planned framing, screen direction, the action's "
            "starting positions, prop custody, and established scene landmarks. Close-ups can hide parts of the cast "
            "outside the composition. Keep the lens clear of solid set geometry and aim at exposed surfaces. "
            "When reworking a shot, change the affected coordinates, zoom or angle to resolve the supplied "
            "camera observations and visible corrections. Keep already approved neighboring layouts fixed. "
            "For each closing placement requested, use that shot's physical end state in the same meter coordinates. "
            "Change the camera for new coverage, while carrying the closing placements into the next shot. "
            "Use only the named participants and return the requested layout schema. "
            "Keep match cuts at the established camera axis."
        )
        remaining = batch
        accepted, feedback, fixed_endings = {}, {}, {}
        for attempt in range(1, 4 + retries):
            inputs = {"locations": subset, "cast": actors, "props": props,
                      "previous_layout": previous, "approved_neighbors": accepted, "corrections": feedback,
                      "continuous_cut_ids": {key: handoffs[key] for shot in remaining
                                             if (key := str(shot["number"])) in handoffs},
                      "saved_cut_positions": fixed_endings,
                      "shots": [
                          {key: s[key] for key in ("number", "cast", "location", "camera", "framing", "action",
                                                   "start_state", "end_state", "dialogue", "transition") if key in s}
                          | {"props": participants(s, "prop"), "prop_states": s.get("prop_states", {})}
                          for s in remaining]}

            def validate(raw):
                drafted = raw["shots"]
                if drafted.keys() != {str(shot["number"]) for shot in remaining}:
                    raise ValueError("Return only the shots that still require blocking")
                drafted = {key: {**row, **({"closing": fixed_endings[key]} if key in fixed_endings else {})}
                           for key, row in drafted.items()}
                return validate_layout({"shots": {**accepted, **drafted}}, batch, previous_camera,
                                       handoffs=handoffs, previous_layout=previous)

            proposal = ask(complete, f"blocking {batch[0]['number']} attempt {attempt}", direction + (
                " When the schema supplies closing, place each listed ID at its world coordinates at the end "
                "of this shot, after the described action. The next shot inherits those coordinates, with its own "
                "camera and visibility. Use saved_cut_positions when choosing a revised angle. Use null in an "
                "opening to keep a subject outside the frame. Give closing coordinates even for offscreen subjects "
                "when their world position is known. Actors absent from a reverse angle keep their last position. "
                "Respect the inherited positions even for a new camera angle."
            ), inputs, 2400, validate, metrics, checkpoint,
                output_schema=layout_schema(remaining, {key: value for key, value in handoffs.items()
                                                       if key not in fixed_endings}))
            if checkpoint is None:
                break
            fixed_endings.update({key: row["closing"] for key, row in proposal.items() if "closing" in row})
            candidates = {str(shot["number"]): proposal[str(shot["number"])] for shot in remaining}
            decisions, camera = layout_review(complete, candidates, catalog, remaining, metrics, checkpoint, blender)
            for key, observation in camera.items():
                if observation.get("reframed_camera") and decisions[key]["approved"]:
                    candidates[key]["camera"] = observation["reframed_camera"]
            accepted.update({key: candidates[key] for key, review in decisions.items() if review["approved"]})
            remaining = [shot for shot in remaining if str(shot["number"]) not in accepted]
            if not remaining:
                break
            feedback = {key: {"last_layout": candidates[key], "review": review["evidence"],
                              "camera_observations": camera[key]} for key, review in decisions.items()
                        if not review["approved"]}
        else:
            numbers = ", ".join(str(shot["number"]) for shot in remaining)
            raise ValueError(f"Shots {numbers} still need usable camera blocking after visual review")
        layouts.update(proposal)
        if progress:
            write(progress, {"phase": "blocking", "step": asset_total + len(layouts), "steps": asset_total + len(shots)})
    from .voice_reference import rehearsal_lines

    voices = rehearsal_lines(complete, plan, metrics, checkpoint)
    return {"assets": catalog, "shots": layouts, "voices": voices, "shared_cut_placements": True}


def render_geometry(setting, root, plan, height):
    directory = root / "stage3d"
    record = directory / "stage.json"
    details = {**plan[MODE], "height": height,
               "locations": {str(shot["number"]): shot["location"] for shot in plan["shots"]}}
    if record.exists():
        if read(record) != details:
            raise ValueError("The saved 3D blocking differs from the authored storyboard")
        return directory
    blender = shutil.which(setting.get("blender", "blender"))
    if blender is None:
        raise ValueError("Install Blender or configure a local Blender executable for 3D staging")
    with TemporaryDirectory(dir=root, prefix=".stage3d-") as scratch:
        work = Path(scratch) / "render"
        work.mkdir()
        write(work / record.name, details)
        blender_scene(blender, work, root / "stage3d.log")
        from PIL import Image

        for key in details["assets"]:
            if key.startswith("location-"):
                (work / f"{key}-1.png").rename(work / f"{key}.png")
                continue
            sheet = Image.new("RGB", (720, 256), "white")
            for index in range(3):
                with Image.open(work / f"{key}-{index+1}.png") as view:
                    view = view.convert("RGBA")
                    sheet.paste(view, (240 * index, 0), view)
            sheet.save(work / f"{key}.png")
        expected = [work / f"shot-{key}.png" for key in details["shots"]]
        expected.extend(work / f"{key}.{ext}" for key in details["assets"] for ext in ("png", "glb"))
        if any(not path.is_file() or not path.stat().st_size for path in expected):
            raise ValueError("The 3D render is missing a framing image or mesh")
        work.rename(directory)
    return directory
