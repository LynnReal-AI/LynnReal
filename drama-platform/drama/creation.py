"""Adapt the configured story harness to the workspace's local model queues."""

from contextlib import contextmanager, nullcontext
from concurrent.futures import ThreadPoolExecutor
import errno
from importlib.util import module_from_spec, spec_from_file_location
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Lock
from time import monotonic
from types import SimpleNamespace

from .dialogue import (SPOKEN_AUDIO_DIRECTION, dialogue_visual_text, environmental_sound, remove_repeated_spoken_words,
                       speaker_ids, spoken_cues, spoken_direction)
from .production import ReviewPending
from .state import MODEL, Store, read, video_profile, write


def harness_paths(settings):
    options = settings.get("harness", {})
    if not options.get("root"):
        return None
    root = Path(options["root"]).resolve()
    director = Path(options.get("director", root.parent / "code/drama.py")).resolve()
    story = root / "story_render.py"
    return (root, director, story) if director.is_file() and story.is_file() else None


@contextmanager
def harness(settings):
    paths = harness_paths(settings)
    if paths is None:
        raise ValueError("The configured story harness is unavailable")
    root, director, story = paths
    saved_path = sys.path[:]
    package = sys.modules["drama"]

    def load(name, filename):
        spec = spec_from_file_location(name, filename)
        module = module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    try:
        sys.path[:0] = [str(director.parent), str(root)]
        planner = load("_story_director", director)
        # The upstream renderer imports its sibling drama.py as a top-level module.
        sys.modules["drama"] = planner
        renderer = load("_story_renderer", story)
    finally:
        sys.path[:] = saved_path
        sys.modules["drama"] = package
    yield planner, renderer


def image_provider(settings):
    command = settings.get("harness", {}).get("image_command", [])
    if not isinstance(command, list) or not command or not all(isinstance(value, str) for value in command):
        return None
    return command if shutil.which(command[0]) else None


def legacy_opening_reply(complete, brief, seconds, memory, metrics, checkpoint):
    from .story_plan import StoryPlanError, ask, text

    def verify(document):
        keys = ("story", "camera", "continuity")
        reply = {key: text(document[key], f"creative reply {key}", limit=220) for key in keys}
        if any(re.search(r"</?(?:think|analysis|reasoning)\b", value, flags=re.I) for value in reply.values()):
            raise ValueError("Return only the three public production notes")
        return reply

    try:
        return ask(complete, "creative reply", (
            "Write a brief director's proposal addressed to the creator, in the language of their brief. "
            "Explain the intended story turn, what the audience will see and hear, and which character, "
            "location or prop details will carry across shots. Use concrete details from the brief. "
            "Honor the stated genre, events, dialogue and timing. Do not add characters or props just "
            "to fill a field. Write one or two short sentences per field. Return only a JSON object with "
            "story, camera and continuity. Put only the public proposal in those three fields."
        ), {"brief": brief, "total_seconds": seconds, "continuity": memory, "shape": {
            "story": "story arc and visible payoff", "camera": "framing, performance and sound",
            "continuity": "concrete details retained across cuts",
        }}, 420, verify, metrics, checkpoint, attempts=2)
    except StoryPlanError:
        return None


REPLY_TAG_NAMES = ("think", "analysis", "reasoning", "tool_call", "tool_response")
REPLY_TAG = re.compile(r"<\s*(/?)\s*(" + "|".join(REPLY_TAG_NAMES) + r")\b[^<>]*>|<\|[^<>]*\|>", re.I)


def public_reply_text(raw):
    """Extract public text, including when a control tag is split across updates."""
    start_tag = raw.rfind("<")
    if start_tag > raw.rfind(">"):
        suffix = raw[start_tag + 1:]
        name = suffix.lstrip().removeprefix("/").lstrip().casefold()
        if suffix.startswith("|") or any(tag.startswith(name) or re.match(fr"{tag}\b", name) for tag in REPLY_TAG_NAMES):
            raw = raw[:start_tag]
    parts, hidden, start = [], [], 0
    for tag in REPLY_TAG.finditer(raw):
        if not hidden:
            parts.append(raw[start:tag.start()])
        if tag[2]:
            name = tag[2].lower()
            if not tag[1]:
                hidden.append(name)
            elif hidden and hidden[-1] == name:
                hidden.pop()
        start = tag.end()
    if not hidden:
        parts.append(raw[start:])
    return "".join(parts).strip()


def reply_writer(path, **metadata):
    previous, published = ("", ""), 0

    def publish(raw, *, reasoning="", finished=False):
        nonlocal previous, published
        text = public_reply_text(raw)
        reasoning = public_reply_text(reasoning)
        update = text, reasoning
        now = monotonic()
        if finished or (update != previous and now - published >= .08):
            fields = {"reasoning": reasoning} if reasoning else {}
            write(path, {**metadata, **fields, "text": text, "finished": finished})
            previous, published = update, now
        return text

    return publish


def stream_planning(complete, folder, review_queue=None):
    replies = folder / "qwen-output"
    replies.mkdir(mode=0o700, exist_ok=True)
    number = max((int(path.stem) for path in replies.glob("[0-9]*.json")), default=0)

    def generate(request):
        nonlocal number
        if review_queue is not None:
            from .production import defer_planning_for_review

            defer_planning_for_review(review_queue)
        number += 1
        publish = reply_writer(replies / f"{number}.json", stage=request["stage"])
        partial = ""

        def update(raw):
            nonlocal partial
            partial = raw
            publish(raw)

        try:
            result, receipt = complete(request, on_text=update)
        except (OSError, RuntimeError, ValueError):
            publish(partial, finished=True)
            raise
        text = publish(result["text"], finished=True)
        return {**result, "text": text}, receipt

    return generate


def opening_reply(complete, brief, seconds, memory, metrics, folder):
    path = folder / "qwen-reply.json"
    try:
        saved = read(path)
    except FileNotFoundError:
        pass
    else:
        if saved["finished"]:
            return saved["text"] or None
        # Restart an interrupted reply from its first token.
        write(path, {"text": "", "finished": False})

    publish = reply_writer(path)
    reasoning = ""

    def update_reasoning(raw):
        nonlocal reasoning
        reasoning = raw

    request = {
        "messages": [
            {"role": "system", "content": (
                "You are a film director replying to the creator in the language of their brief. "
                "Write two short plain-text sections titled Creative approach and Production proposal "
                "(use 创作思路 and 创作方案 for Chinese briefs). Explain the intended audience experience "
                "and why the proposed framing, actions and sounds support it. Describe the story turn, "
                "dialogue if requested, and concrete visual details that will carry across shots. "
                "Respect the brief and its duration. Address the creator directly and provide only the "
                "public-facing explanation and proposal. Keep the full reply under 300 words. "
                "Choose a direction briefly and leave enough room for the reply."
            )},
            {"role": "user", "content": json.dumps(
                {"brief": brief, "total_seconds": seconds, "continuity": memory}, ensure_ascii=False)},
        ],
        "max_tokens": 1500,
    }

    def update_text(raw):
        publish(raw, reasoning=reasoning)

    result, receipt = complete(request, on_text=update_text, on_reasoning=update_reasoning)
    metrics.append({"stage": "creative reply", **receipt})
    if not public_reply_text(result["text"]):
        result, receipt = complete({**request, "max_tokens": 760}, on_text=update_text)
        metrics.append({"stage": "creative reply", **receipt})
    return publish(result["text"], reasoning=reasoning, finished=True) or None


def planned_story(settings, request, folder=None, *, session=None, defer_between_stages=False):
    from .long_story import LONG_CREATION_SECONDS, divide, plan_long_story
    from .planner import chat_session
    from .story_plan import plan_story

    stage_plan = None
    method = (request.get("delivery") or {}).get("profile", {}).get("reference_mode")
    native_cuts = method == "omni" and bool(settings.get("harness", {}).get("native_scene_takes"))
    if method == "stage3d":
        from .stage3d import plan_geometry

        stage_plan = plan_geometry
    started = monotonic()
    checkpoint = None
    reply = None
    stages = []
    if folder is not None:
        checkpoint = folder / "planning"
        checkpoint.mkdir(mode=0o700, exist_ok=True)
        try:
            previous = read(folder / "progress.json")
        except FileNotFoundError:
            previous = {}
        write(folder / "progress.json", {**previous, "phase": "loading_model"})
    engine = nullcontext(session) if session is not None else chat_session(settings["llm"])
    with harness(settings) as (director, renderer), engine as complete:
        seconds, brief, memory = request["seconds"], request["prompt"], request.get("memory")
        if checkpoint is not None:
            old_plan = (checkpoint / "film.json").is_file() or (checkpoint / "story.json").is_file()
            if (checkpoint / "creative-reply.json").is_file():
                write(folder / "progress.json", {"phase": "writing_reply"})
                reply = legacy_opening_reply(complete, brief, seconds, memory, stages, checkpoint)
                if reply:
                    write(folder / "creative-reply.json", reply)
            elif not old_plan or (folder / "qwen-reply.json").is_file():
                write(folder / "progress.json", {"phase": "writing_reply"})
                reply = opening_reply(complete, brief, seconds, memory, stages, folder)
            complete = stream_planning(complete, folder, Store(settings["state"]) if defer_between_stages else None)
        if seconds >= LONG_CREATION_SECONDS:
            result, planning = plan_long_story(complete, brief, seconds, memory, folder, creative_reply=reply,
                                               continuous=method == "omni", native_cuts=native_cuts)
        else:
            durations = director.shot_seconds(seconds)
            if method == "omni":
                typical = 6 if seconds < 60 else 8
                count = max(1, min(seconds // 4, (seconds + typical - 1) // typical))
                durations = divide(seconds, count)
            result, planning = plan_story(complete, brief, durations, memory, folder,
                                          creative_reply=reply, staged=stage_plan is not None, continuous=method == "omni",
                                          native_cuts=native_cuts)
            if seconds >= 60:
                renderer.verify_plan(result)
        if stage_plan is not None:
            retries = read(folder / "state.json").get("recoveries_at_step", 0) if folder is not None else 0
            result["stage3d"] = stage_plan(complete, result, planning, checkpoint,
                                           folder / "progress.json" if folder is not None else None,
                                           blender=settings.get("harness", {}).get("blender", "blender"), retries=retries)
        if native_cuts and settings.get("harness", {}).get("native_joint_prop_actions"):
            from .dialogue import prepare_production_visuals

            prepare_production_visuals(complete, result, planning, checkpoint,
                                       physical_support=settings["harness"].get("native_contact_direction", False))
            if settings["harness"].get("native_contact_direction") and len(result["shots"]) > 1:
                from .scene_blocking import plan_blocking

                if folder is not None:
                    write(folder / "progress.json", {"phase": "blocking"})
                plan_blocking(complete, result, planning, checkpoint)
    stages.extend(planning)
    return result, dict(engine=stages[-1]["engine"], adapter_verified=all(s["adapter_verified"] for s in stages),
                        tokens=sum(s.get("tokens") or 0 for s in stages), elapsed=monotonic()-started, stages=stages)


def media_hash(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def pad_opening_frame(source, target, height):
    from PIL import Image, ImageOps

    from .video_worker import frame_sizes

    size, native = frame_sizes(height, "16:9")
    with Image.open(source) as opened:
        image = ImageOps.exif_transpose(opened).convert("RGB")
    if image.size != size:
        image = ImageOps.fit(image, size, method=Image.Resampling.BICUBIC)
    width, height = size
    left, top = (native[0] - width) // 2, (native[1] - height) // 2
    right, bottom = native[0] - width - left, native[1] - height - top
    padded = Image.new("RGB", native)
    padded.paste(image, (left, top))
    if left:
        padded.paste(image.crop((0, 0, 1, height)).resize((left, height), Image.Resampling.NEAREST), (0, top))
    if right:
        padded.paste(image.crop((width-1, 0, width, height)).resize((right, height), Image.Resampling.NEAREST),
                     (left + width, top))
    if top:
        padded.paste(padded.crop((0, top, native[0], top+1)).resize((native[0], top), Image.Resampling.NEAREST))
    if bottom:
        padded.paste(padded.crop((0, top+height-1, native[0], top+height))
                     .resize((native[0], bottom), Image.Resampling.NEAREST), (0, top+height))
    with TemporaryDirectory(dir=target.parent, prefix=".opening-pad-") as scratch:
        pending = Path(scratch) / target.name
        padded.save(pending)
        pending.replace(target)
    return target


def extract_still(ffmpeg, clip, target, seconds, *, ending=False, opening=False, choose=None, guided=False):
    from PIL import Image, ImageFilter, ImageStat

    with TemporaryDirectory(dir=target.parent, prefix=".stills-") as scratch:
        options = []
        fractions = (.92, .96, .98) if ending else (.35, .50, .65)
        if opening:
            fractions = (.05, .15, .25)
        if choose is not None:
            fractions = (.68, .8, .9, .96) if ending else (.08, .32, .61, .9)
        if guided:
            # Let the denoised preview replace the projected guide before using
            # any of its frames as the opening image for the motion take.
            fractions = (.35, .49, .66, .90)
        for index, fraction in enumerate(fractions):
            frame = Path(scratch) / f"{index}.png"
            subprocess.run([ffmpeg, "-nostdin", "-loglevel", "error", "-ss", str(seconds * fraction),
                            "-i", str(clip), "-frames:v", "1", "-threads", "1", str(frame)],
                           check=True, timeout=45)
            if frame.is_file():
                with Image.open(frame) as image:
                    gray = image.convert("L")
                    gray.thumbnail((256, 256))
                    if min(gray.size) >= 32 and ImageStat.Stat(gray).stddev[0] > 5:
                        score = ImageStat.Stat(gray.filter(ImageFilter.FIND_EDGES)).stddev[0]
                        options.append((score, frame))
        if not options:
            raise ValueError("The storyboard renderer produced no visible frame")
        selected = choose(options) if choose is not None else None
        (selected or max(options)[1]).replace(target)


def extract_last_frame(ffmpeg, clip, target, seconds):
    last = round(seconds * 24) - 1
    with TemporaryDirectory(dir=target.parent, prefix=".closing-") as folder:
        frame = Path(folder) / "last.png"
        subprocess.run([ffmpeg, "-nostdin", "-loglevel", "error", "-i", str(clip),
                        "-vf", f"select=eq(n\\,{last})", "-frames:v", "1", "-threads", "1", str(frame)],
                       check=True, timeout=45)
        if not frame.is_file():
            raise ValueError("The previous shot has no frame at the planned cut")
        frame.replace(target)


def visual_context(plan, shot, *, opening_only=False):
    story = plan["story"]
    location = story["locations"][shot["location"]]
    actors = shot.get("opening_cast", shot["cast"]) if opening_only else shot["cast"]
    cast = [story["cast"][key] for key in actors]
    props = [story["props"][key] for key in shot["props"]]
    elements = [
        story["style"],
        f"{location['name']}: {location['layout']}. Lighting: {location['light']}.",
        *(f"{person['name']}: {person['look']}. Established wardrobe: {person['wardrobe']}." for person in cast),
        *(f"{prop['name']}: {prop['look']}." for prop in props),
    ]
    if shot.get("scene_blocking"):
        from .scene_blocking import blocking_direction

        elements.append(blocking_direction(plan, shot, opening=opening_only))
    return " ".join(elements)


def offscreen_eyelines(description, visible, cast):
    for actor in cast.values():
        name = actor["name"]
        if name != visible:
            description = re.sub(rf"\b(towards?|looking at|speaking to|facing)\s+{re.escape(name)}\b",
                                 r"\1 a point beyond the frame", description)
    return description


def asset_names(plan, description):
    story = plan["story"]
    assets = {**story["cast"], **story["locations"], **story["props"]}
    return re.sub(r"(?<![A-Za-z0-9_])[CLP][1-9][0-9]?(?![A-Za-z0-9_])",
                  lambda match: assets.get(match[0], {}).get("name", match[0]), description)


def prop_state_description(shot, point):
    states = shot.get("prop_states", {})
    if not states:
        return ""
    descriptions = [
        f"{key}: {pair[point]['state']} (continuity owner: {pair[point]['owner']})."
        for key, pair in states.items()
    ]
    return " ".join([*descriptions, "Use the stated physical state and action to depict the attachment, grip or resting position."])


def shot_caption(plan, shot, numbering=None, *, production_direction=False, authored_opening=False,
                 focus_speakers=False, keep_camera_move=False, single_dialogue_cue=False):
    if single_dialogue_cue and shot.get("sampling_visual"):
        shot = {**shot, **shot["sampling_visual"]}
    if "story" in plan:
        location = plan["story"]["locations"][shot["location"]]
        continuous = production_direction and plan.get("continuous_coverage")
        beat = plan["story"]["beats"][shot["number"] - 1]
        dialogue = shot.get("dialogue", beat.get("dialogue", ""))
        inline_speech = continuous and isinstance(dialogue, list)

        def describe(value):
            if inline_speech:
                value = remove_repeated_spoken_words(value, dialogue)
                if single_dialogue_cue:
                    value = dialogue_visual_text(value, dialogue)
            return asset_names(plan, value)

        composition = shot["framing"]
        camera = shot["camera_move"]
        starting_state = shot["start_state"]
        if continuous and not authored_opening and shot["number"] > 1:
            preceding = plan["shots"][shot["number"] - 2]
            if linked_opening(plan, shot, preceding):
                composition = "Begin on the supplied frame, with the same screen positions, distances and framing."
                if not keep_camera_move:
                    camera = "one fixed master view for this entire segment"
                if not (single_dialogue_cue and shot.get("sampling_visual")):
                    starting_state = preceding["end_state"]
        timeline = [(part["start"], describe(f"{part['start']:.2f}–{part['end']:.2f} s: {part['description']}"))
                    for part in shot["motion"]]
        if isinstance(dialogue, list) and numbering is None:
            numbering = speaker_ids(plan["shots"])
        if inline_speech:
            timeline.extend(spoken_cues({**shot, "dialogue": dialogue}, plan["story"]["cast"], numbering))
            timeline.sort(key=lambda part: part[0])
        motion = " ".join(description for _, description in timeline)
        opening_props = prop_state_description(shot, "start")
        closing_props = prop_state_description(shot, "end")
        action = motion
        if not continuous:
            main = describe(f"Main action: {shot['action']}")
            result = describe(f"Story event: {beat['event']} Visible consequence: {beat['result']}")
            action = f"{main} {motion} {result}"
        beginning = describe(
            f"integrated_multimodal_description: [Shot 1] 0.00–{shot['seconds']:.2f} seconds. "
            f"{visual_context(plan, shot)} {composition} Camera: {camera}. "
            f"Opening state: {starting_state}{' ' + opening_props if opening_props else ''}"
        )
        ending = describe(
            f"Closing state: {shot['end_state']}{' ' + closing_props if closing_props else ''}"
        )
        picture = f"{beginning} {action} {ending}"
        if production_direction:
            picture += (
                " Real-time playback. Make each contact, weight transfer and reaction distinct. "
                "Complete the gesture at its natural speed, then let the next action or reaction fill the shot. "
                "Keep subjects and the story object readable in focus, with material texture and natural motion blur. "
                "Keep the established medium, faces, costume, landmarks, and the original object's silhouette, "
                "scale, color and distinguishing mark throughout."
            )
        if focus_speakers:
            picture += " Keep each speaking face and the acting hands in the same frame during the conversation."
        if continuous:
            picture += (
                " Begin the physical action promptly and do it once at everyday speed. "
                + ("Carry the established set, light and exposure through the specified camera movement."
                   if authored_opening else
                   "Keep the camera stationary and carry the established set, light and exposure through the whole action.")
            )
        sound = asset_names(plan, f"{location['ambience']} {shot['sound']}")
        if isinstance(dialogue, list):
            if inline_speech:
                sound = environmental_sound(sound)
                spoken = f" {SPOKEN_AUDIO_DIRECTION}" if dialogue else ""
            else:
                spoken = spoken_direction({**shot, "dialogue": dialogue}, plan["story"]["cast"], numbering)
            spoken = spoken or " Nobody speaks in this shot."
            script = ""
        else:
            spoken = ""
            script = f" Verbatim dialogue: {dialogue}" if dialogue else ""
        return (
            f"{picture}{spoken}\n\n"
            f"overall_soundscape: {sound}{script}\n\n"
            f"non_diegetic_music: {plan['story'].get('music', 'None')}"
        )
    return (
        f"integrated_multimodal_description: [Shot 1] {shot['seconds']} seconds. {plan['identity']} "
        f"{plan['room']} {shot['framing']} At the opening: {shot['start_state']} "
        f"Action: {shot['action']} At the end: {shot['end_state']} Maintain the described identity and prop custody.\n\n"
        f"overall_soundscape: {shot['sound']}"
    )


def storyboard_references(plan, shot, scene_images, cast_images, previous, style_image=None, prop_images=None, *,
                          prioritize_assets=False):
    references = {}
    if style_image is not None:
        references[style_image] = ["preserve the established rendering style, character stylization and shading"]
    if scene := scene_images.get(shot["location"]):
        references.setdefault(scene, []).append("match the fixed set layout, landmarks and lighting")
    if previous is not None and shot["transition"] == "cut" and not prioritize_assets:
        references.setdefault(previous, []).append("match the prior closing positions, gaze and prop custody")
    for actor in shot["cast"]:
        if image := cast_images.get(actor):
            name = plan["story"]["cast"][actor]["name"]
            references.setdefault(image, []).append(f"match {name}'s face, hair, build and wardrobe")
    props = shot.get("prop_states", shot.get("props", {}) if prioritize_assets else {})
    for prop in props:
        if image := (prop_images or {}).get(prop):
            name = plan["story"]["props"][prop]["name"]
            references.setdefault(image, []).append(
                f"match {name}'s shape, finish and distinctive details. Show it in the opening composition, "
                "with holder and physical state taken from the written shot"
            )
    if previous is not None and shot["transition"] == "cut" and prioritize_assets:
        references.setdefault(previous, []).append(
            "match the prior closing positions, gaze and prop custody for the subjects assigned to this shot"
        )
    return [(path, ". ".join(roles)) for path, roles in list(references.items())[:9]]


def prop_cards_for_cut(shot, previous_shot, cards):
    if previous_shot is None or shot["transition"] != "cut":
        return cards
    carried = previous_shot.get("prop_states", {})
    return {key: cards[key] for key, state in shot.get("prop_states", {}).items()
            if key in cards and (key not in carried or carried[key]["end"] != state["start"]
                                 or carried[key].get("start", carried[key]["end"]) != carried[key]["end"])}


def measure_geometry(kind, ffmpeg, *values, python=None):
    try:
        from .geometry_review import master_cut_track, master_view_track
    except ImportError:
        if not python:
            raise
        output = subprocess.check_output(
            [python, "-m", "drama.geometry_review", kind, ffmpeg, *map(str, values)],
            cwd=Path(__file__).resolve().parents[1], stderr=subprocess.PIPE, timeout=100)
        return json.loads(output)
    return {"take": master_view_track, "cut": master_cut_track}[kind](ffmpeg, *values)


def cut_review(ffmpeg, root, plan, *, geometry_python=None, coverage=()):
    def frame(shot, seconds):
        path = shot_path(shot)
        raw = subprocess.check_output([ffmpeg, "-nostdin", "-loglevel", "error", "-ss", str(seconds),
                                       "-i", str(path), "-vf", "scale=64:36", "-frames:v", "1",
                                       "-pix_fmt", "rgb24", "-f", "rawvideo", "-threads", "1", "-"], timeout=40)
        if len(raw) != 64 * 36 * 3:
            raise ValueError("A continuity review frame is missing")
        return raw

    def shot_path(shot):
        return root / f"shot{shot['number']:02d}" / "video.mp4"

    cuts = []
    for left, right in zip(plan["shots"], plan["shots"][1:]):
        closing, opening = frame(left, left["seconds"] - .125), frame(right, .125)
        result = {"cut": left["number"], "camera": right["camera"],
                  "matched_planned_state": left["last"] == right["first"],
                  "boundary_rgb_mae": sum(abs(a-b) for a, b in zip(closing, opening, strict=True))/len(closing)}
        if "story" in plan:
            result.update(transition=right["transition"], cut_reason=right["cut_reason"],
                          same_location=left["location"] == right["location"])
            anchor = root / f"shot{right['number']:02d}/storyboard.png"
            prior = root / f"shot{left['number']:02d}/closing.png"
            if linked_opening(plan, right, left) and anchor.is_file() and prior.is_file():
                result["shared_boundary_frame"] = media_hash(anchor) == media_hash(prior)
                if plan.get("continuous_coverage"):
                    result["screen_coverage"] = "master_crop" if right["number"] - 1 in coverage else "master"
                    try:
                        result["set_registration"] = measure_geometry(
                            "cut", ffmpeg, shot_path(left), left["seconds"] * 24, shot_path(right),
                            right["seconds"] * 24, python=geometry_python)
                    except (ImportError, OSError, ValueError, subprocess.SubprocessError):
                        result["set_registration"] = {"status": "unverified",
                                                      "reason": "Static landmarks could not be measured"}
        if "scene" in right:
            result.update(scene_from=left["scene"], scene_to=right["scene"],
                          carried_props={key: pair["start"] for key, pair in right["prop_states"].items()})
        cuts.append(result)
    return cuts


def asset_card_prompt(plan, kind, key, *, isolate=False, turnaround=False, neutral_state=False, treatment=None):
    bible = plan["story"]
    catalog = {"character": "cast", "location": "locations", "prop": "props"}
    card = bible[catalog[kind]][key]
    if kind == "character":
        image = (
            f"One person. Full unobstructed head and upper body in a three-quarter view. "
            f"{card['name']}: {card['look']}. Established wardrobe: {card['wardrobe']}. "
            "Use a plain neutral studio background. The person stands with empty hands lowered naturally "
            "and wears only the specified clothing and personal accessories."
        )
    elif kind == "prop":
        image = (
            f"One {card['name']} fully visible. {card['look']}. "
            "Show the entire silhouette and characteristic details at a readable three-quarter angle. "
            "Leave visible studio background beyond every edge of the object. "
            "Use a plain neutral studio background. No people or hands in frame."
        )
        if isolate:
            image += " Put the object on a simple surface with its physical edges visible and no graphic overlays."
        if neutral_state:
            image += (" Show the object in its unpowered resting state. "
                      "Reveal its shape, materials and permanent fittings with diffuse studio lighting.")
    else:
        image = (
            f"Empty architectural reference of {card['name']}. {card['layout']}. Lighting: {card['light']}. "
            "Show the full spatial layout and fixed landmarks in a wide view with clear foreground and frame edges."
        )
    prompt = (f"Static production reference still. {image} Apply this visual treatment to the listed subject and "
              f"its materials: {treatment or bible['style']}. The subject description defines what belongs in the frame. "
              "Keep only the lettering specified in the design. Keep composition still.")
    if not turnaround or kind == "location":
        return prompt
    direction = ("Production turnaround of one subject. "
                 "Use three equally sized separate views, front then right profile then back. "
                 "Repeat the same subject at the same scale, material, shape and wardrobe in all three views. "
                 "Plain pure white seamless background, with no background objects, floor pattern, letters or borders.")
    if kind == "character":
        prompt = prompt.replace("Full unobstructed head and upper body in a three-quarter view.",
                                "Full body with feet and head visible in all views.")
    else:
        prompt = prompt.replace("at a readable three-quarter angle", "in all three views")
    return f"{direction} {prompt}"


def reference_caption(description, anchors, retention, *, structured=False):
    if structured:
        identity = " ".join(f"<Picture {i}> is [image {i}] and defines how to {role}."
                            for i, (_, role) in enumerate(anchors, 1))
        bindings = " ".join(f"<Picture {i}>: reference - {role}."
                             for i, (_, role) in enumerate(anchors, 1))
        return (f"subject_definitions: {identity}\n\n"
                f"summary: Compose the locked opening of one shot.\n\n"
                f"retention_analysis: {bindings} {retention}\n\n"
                f"detailed_description: [Shot 1] {description}\n\n"
                "overall_soundscape: Quiet room tone.\n\nnon_diegetic_music: None")
    guidance = " ".join(f"[image {i}] is a reference to {role}." for i, (_, role) in enumerate(anchors, 1))
    return f"subject_definitions: {guidance}\n\nretention_analysis: {retention}\n\ndetailed_description: {description}"


def prop_motion_caption(caption, anchors, *, preserve_geometry=True, continuity="", voices=(), preserve_inventory=False):
    visual, audio = caption.split("\n\noverall_soundscape: ", 1)
    objects = " ".join(f"<Picture {index}> is [image {index}], {role}."
                       for index, (_, role) in enumerate(anchors[1:], 2))
    controls = " ".join(f"<Picture {index}>: reference - {role}."
                        for index, (_, role) in enumerate(anchors[1:], 2))
    voice_roles = " ".join(f"<Audio {index}> is the isolated recording of {role}."
                           for index, (_, role) in enumerate(voices, 1))
    voice_lock = ("Transfer only the listed speaker's voiceprint to that speaker's scripted lines. "
                  "Use the shot's timing and words, with its own soundscape." if voices else "")
    object_lock = ("Carry the opening's visible objects through the action." if preserve_inventory and not controls
                   else "Use the object references throughout the action, including any close view.")
    geometry = (
        "Keep the same physical object as its position, owner and condition follow the shot. "
        "Preserve the relative size and placement of its components as it turns. Change its structure only "
        "where the planned action explicitly changes it."
        if preserve_geometry else
        "Keep each object as one physical item while its position, owner and condition follow the shot."
    )
    return (
        "subject_definitions: <Picture 1> is [image 1], the intended first frame of [Shot 1]. "
        f"{objects} {voice_roles}\n\nsummary: Animate the opening composition and the stated real-time action.\n\n"
        "retention_analysis: <Picture 1> ([Shot 1] first frame): fully_preserved - "
        "use its composition, people, lighting and set as the opening. "
        f"{controls} {geometry} {continuity} {voice_lock}\n\n"
        f"detailed_description: {visual.removeprefix('integrated_multimodal_description: ')} "
        f"<Picture 1> sets the opening. {object_lock}\n\n"
        f"overall_soundscape: {audio}"
    )


def copy_cut_video(media, folder, shots, output):
    clips = [folder / f"shot{shot['number']:02d}" / shot.get("edited_file", "video.mp4") for shot in shots]
    fields = (
        "codec_name,width,height,pix_fmt,sample_aspect_ratio,color_space,color_range,color_transfer,color_primaries,"
        "time_base,r_frame_rate,start_time,nb_frames,extradata_hash"
    )
    common = None
    for shot, clip in zip(shots, clips, strict=True):
        info = subprocess.check_output([media["ffprobe"], "-v", "error", "-select_streams", "v:0",
                                        "-show_data_hash", "sha256", "-show_entries", f"stream={fields}",
                                        "-of", "json", str(clip)], timeout=15)
        stream, = json.loads(info)["streams"]
        if (stream.pop("nb_frames", None) != str(24 * shot["seconds"]) or stream["r_frame_rate"] != "24/1"
                or float(stream.get("start_time", -1)) != 0 or not stream.get("extradata_hash")):
            return False
        if common is not None and common != stream:
            return False
        common = stream

    listing = output.with_suffix(".ffconcat")
    listing.write_text("ffconcat version 1.0\n" + "".join(
        f"file '../{clip.relative_to(folder).as_posix()}'\nduration {shot['seconds']}\n"
        for shot, clip in zip(shots, clips, strict=True)))
    command = [media["ffmpeg"], "-nostdin", "-v", "error", "-y", "-filter_complex_threads", "2",
               "-f", "concat", "-safe", "0", "-i", str(listing)]
    filters = []
    for index, (shot, clip) in enumerate(zip(shots, clips, strict=True), 1):
        command.extend(("-threads", "1", "-i", str(clip)))
        filters.append(f"[{index}:a]apad,atrim=duration={shot['seconds']},asetpts=N/SR/TB[a{index}]")
    filters.append("".join(f"[a{index}]" for index in range(1, len(shots) + 1))
                   + f"concat=n={len(shots)}:v=0:a=1[a]")
    subprocess.run([*command, "-filter_complex", ";".join(filters), "-map", "0:v:0", "-map", "[a]",
                    "-c:v", "copy", "-c:a", "aac", "-movflags", "+faststart", str(output)], check=True, timeout=180)
    return True


def reviewed_omni(request):
    return request.get("reference_mode") == "omni" and bool(request.get("production_direction"))


def linked_opening(plan, shot, previous):
    if previous is None or shot["location"] != previous["location"] or shot["transition"] == "time_jump":
        return False
    if plan.get("continuous_coverage"):
        changed_group = (shot.get("scene") is not None and previous.get("scene") is not None
                         and shot["scene"] != previous["scene"]
                         and set(shot.get("cast", ())).isdisjoint(previous.get("cast", ())))
        return not changed_group
    return shot["transition"] == "match"


def retake_sequence(plan, number, method):
    """Include following shots whose openings inherit a revised performance."""
    previous = plan["shots"][number - 1]
    redo = {number}
    for shot in plan["shots"][number:]:
        if method == "direct":
            break
        follows = (linked_opening(plan, shot, previous) if "story" in plan and plan.get("continuous_coverage")
                   else shot.get("transition") == "match")
        if not follows:
            break
        redo.add(shot["number"])
        previous = shot
    return redo


def master_coverage(plan, first):
    required = []
    previous = first
    for shot in plan["shots"][first["number"]:]:
        if not linked_opening(plan, shot, previous):
            break
        required.append(asset_names(plan, shot["action"]))
        previous = shot
    return required


def master_conditioning(shots, shot, root, opening, target, detector, python, cast_count, *, device=None,
                        anchor=None, anchor_cast=None, alternate_views=()):
    """Use the first approved view to limit texture drift in a linked opening."""
    if anchor is None:
        index = shot["number"] - 1
        while index and linked_opening({"continuous_coverage": True}, shots[index], shots[index - 1]):
            index -= 1
        first_shot = shots[index]
        anchor = root / f"shot{first_shot['number']:02d}" / "storyboard.png"
        anchor_cast = len(first_shot.get("opening_cast", first_shot["cast"]))
    views = dict.fromkeys((path, count) for path, count in [(anchor, anchor_cast), *alternate_views]
                          if path != opening and path.is_file())
    if not views:
        return opening
    (anchor, anchor_cast), *alternate_views = views
    prepared = target.with_suffix(".png")
    stamp = {"texture_version": 4, "anchor_sha256": media_hash(anchor), "opening_sha256": media_hash(opening),
             "expected_cast": cast_count, "anchor_cast": anchor_cast}
    if alternate_views:
        stamp.update(texture_version=5, alternate_views=[[media_hash(path), count] for path, count in alternate_views])
    report = target.with_suffix(".json")
    if report.is_file():
        receipt = read(report)
        if all(receipt.get(key) == value for key, value in stamp.items()):
            if not receipt["applied"]:
                return opening
            if prepared.is_file() and media_hash(prepared) == receipt.get("prepared_sha256"):
                return prepared
    try:
        with TemporaryDirectory(prefix=".set-condition-", dir=target.parent) as temp:
            directory = Path(temp)
            candidate, measured = directory / "opening.png", directory / "measurement.json"
            environment = None if device is None else {**os.environ, "CUDA_VISIBLE_DEVICES": device}
            alternates = [field for path, count in alternate_views for field in
                          ("--alternate-view", str(path), str(count))]
            subprocess.run([python, "-m", "drama.set_texture", str(anchor), str(opening), str(candidate),
                            str(measured), str(detector), str(cast_count), "--reference-cast", str(anchor_cast),
                            *alternates],
                           cwd=Path(__file__).resolve().parents[1], env=environment,
                           timeout=60, check=True, capture_output=True)
            result = read(measured)
            if result["applied"]:
                result["prepared_sha256"] = media_hash(candidate)
                candidate.replace(prepared)
            write(report, {**stamp, **result})
    except (OSError, subprocess.SubprocessError):
        return opening
    return prepared if result["applied"] else opening


def finish_production(settings, root, request, plan, completed, assets=None, *, voices=None, cfg_path=None):
    from .alternate_coverage import prepare_angles

    media = settings["media"]
    immutable_cut = request["reference_mode"] == "stage3d" or reviewed_omni(request)
    alternate = prepare_angles(cfg_path, settings, root, plan, completed) if cfg_path and reviewed_omni(request) else {}
    tighter = {}
    if plan.get("continuous_coverage") and reviewed_omni(request):
        for index, row in enumerate(completed):
            take = row.get("adopted_take", {})
            if (index not in alternate and take.get("status") == "approved" and
                    take.get("sha256") == row["sha256"] and take.get("coverage")):
                tighter[index] = take["coverage"]

    def encode(command, **kwargs):
        if immutable_cut and not tighter:
            pending = Path(command[-1])
            try:
                if copy_cut_video(media, assembly, plan["shots"], pending):
                    director.short_duration(pending, plan["duration"])
                    return
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
        # Concat filters can advertise a variable frame rate; the harness delivers fixed 24 fps.
        if tighter:
            from .coverage import coverage_graph
            from .video_worker import frame_sizes

            (width, height), _ = frame_sizes(request["height"], request.get("aspect_ratio", "16:9"))
            graph_index = command.index("-filter_complex") + 1
            command[graph_index] = coverage_graph(command[graph_index], tighter, width, height)
        arguments = ["-filter_complex_threads", "2"]
        for value in command[1:-1]:
            if value == "-i":
                arguments.extend(("-threads", "1"))
            arguments.append(value)
        return subprocess.run([media["ffmpeg"], *arguments, "-r", "24", "-fps_mode", "cfr", command[-1]], **kwargs)

    def probe(command, **kwargs):
        return subprocess.check_output([media["ffprobe"], *command[1:]], **kwargs)

    assembly = root
    if immutable_cut:
        signature = "".join(row["sha256"] for row in completed)
        if tighter:
            signature += json.dumps(tighter, sort_keys=True)
        if alternate:
            signature += json.dumps({index: receipt for index, (_, receipt) in alternate.items()}, sort_keys=True)
        digest = hashlib.sha256(signature.encode()).hexdigest()[:24]
        assembly = root / "cuts" / digest
        assembly.mkdir(mode=0o700, parents=True, exist_ok=True)
        frozen = assembly / "SHOT_PLAN.json"
        if not frozen.is_file():
            os.link(root / frozen.name, frozen)
        for index, row in enumerate(completed):
            path = Path(f"shot{row['number']:02d}/video.mp4")
            (assembly / path).parent.mkdir(mode=0o700, exist_ok=True)
            if not (assembly / path).is_file():
                os.link(alternate[index][0] if index in alternate else root / path, assembly / path)
    if not immutable_cut or not (assembly / "short.mp4").is_file():
        with harness(settings) as (director, renderer):
            director.subprocess = SimpleNamespace(run=encode, check_output=probe)
            renderer.assemble(assembly, plan)
    output = root / "video.mp4"
    source = assembly / "short.mp4"
    if not output.is_file() or not os.path.samefile(source, output):
        with TemporaryDirectory(dir=root, prefix=".cut-") as temp:
            candidate = Path(temp) / "video.mp4"
            os.link(source, candidate)
            candidate.replace(output)
    write(root / "production.json", {
        "plan_id": request["plan_id"], "shots": completed, "reference_mode": request["reference_mode"],
        "continuity": cut_review(media["ffmpeg"], root, plan, geometry_python=settings["video"].get("python"),
                                 coverage=tighter),
        **({"coverage": {index + 1: cue for index, cue in tighter.items()}} if tighter else {}),
        **({"camera_inserts": {index + 1: cue for index, (_, cue) in alternate.items()}} if alternate else {}),
        **({"assets": assets} if assets is not None else {}),
        **({"voices": {key: media_hash(path) for key, path in voices.items()}} if voices else {}),
    })


def render(cfg, root, request, *, wait_for_reviews=True, conditioner=None):
    from contextlib import ExitStack
    from .state import config

    settings = config(cfg)
    with ExitStack() as resources:
        video = settings["video"]
        if (conditioner is None and (request["reference_mode"] == "stage3d" or reviewed_omni(request))
                and video.get("resident_conditioner")
                and video.get("warm_reference_conditioner")):
            from .conditioning_worker import ResidentConditioner

            conditioner = ResidentConditioner(cfg, root / "conditioner.log")
            resources.callback(conditioner.close)
        return render_production(cfg, root, request, conditioner=conditioner, wait_for_reviews=wait_for_reviews)


def render_production(cfg, root, request, *, conditioner=None, wait_for_reviews=True):
    from .models import discover
    from .production_workers import render_runs, scene_runs, worker_devices
    from .state import config
    from .worker import run_job

    settings = discover(config(cfg))
    store = Store(settings["state"])
    plan_job = store.folder(request["plan_id"])
    state = read(root / "state.json")
    frozen_plan = root / "SHOT_PLAN.json"
    if frozen_plan.is_file():
        plan = read(frozen_plan)
        if (plan_job / "plan.json").is_file() and read(plan_job / "plan.json") != plan:
            raise ValueError("Cannot resume rendering against a changed storyboard")
    else:
        if read(plan_job / "state.json")["owner"] != state["owner"]:
            raise ValueError("The storyboard belongs to a different workspace")
        plan = read(plan_job / "plan.json")
        write(frozen_plan, plan)
    if "scenes" in plan:
        from .long_story import verify_long_plan

        verify_long_plan(plan)
    if request.get("production_version", 0) >= 30:
        from .scene_blocking import apply_blocking

        plan = apply_blocking(plan)
    rendering = settings["video"]
    profile = video_profile(rendering, request["dit"], request.get("text_encoder", "bf16"))
    if request.get("model", MODEL) != MODEL:
        profile["model"] = request["model"]
    method = request["reference_mode"]
    staged = method == "stage3d"
    omni_review = reviewed_omni(request) and "story" in plan
    continuous = omni_review and plan.get("continuous_coverage", False)
    set_detector = settings.get("harness", {}).get("set_person_detector") if continuous else None
    prior_assets = None
    if omni_review and request.get("_reuse_asset_video_from"):
        prior_assets = store.folder(request["_reuse_asset_video_from"])
        if read(prior_assets / "state.json")["owner"] != state["owner"]:
            raise ValueError("Asset samples belong to a different workspace")
    shared_cut_placements = staged and plan["stage3d"].get("shared_cut_placements", False)
    defer = (staged or omni_review) and not wait_for_reviews
    retries = state.get("recoveries_at_step", 0) if staged or omni_review else 0
    staging = None
    screen_positions = {}
    closing_screen_positions = {}
    if staged:
        from .stage3d import render_geometry

        write(root / "progress.json", {"phase": "blocking"})
        staging = render_geometry(settings.get("harness", {}), root, plan, request["height"])
        if (staging / "screen-positions.json").is_file():
            screen_positions = read(staging / "screen-positions.json")
        if (staging / "closing-screen-positions.json").is_file():
            closing_screen_positions = read(staging / "closing-screen-positions.json")
    provider = image_provider(settings) if method == "image" else None
    if method == "image" and provider is None:
        raise ValueError("The local storyboard image provider is unavailable")
    ffmpeg = settings["media"]["ffmpeg"]
    production_direction = bool(request.get("production_direction"))
    version = request.get("production_version", 0)
    check_assets = version >= 2 or staged
    native_takes = continuous and settings.get("harness", {}).get("native_scene_takes")
    changing_props = {key for shot in plan["shots"] for key, pair in shot.get("prop_states", {}).items()
                      if pair["start"]["state"] != pair["end"]["state"]} if native_takes and version >= 6 else set()
    scene_images, cast_images, prop_images = {}, {}, {}
    prop_reference_ids = set(plan.get("prop_reference_ids", plan.get("story", {}).get("props", ()) if check_assets else ()))
    if staged:
        prop_reference_ids.update(key for shot in plan["shots"] for key in shot.get("prop_states", shot.get("props", {})))
    style_image = None
    has_reference_plan = bool(plan.get("scenes")) or (check_assets and "story" in plan)
    asset_hashes = {} if has_reference_plan and method != "direct" else None
    original = store.folder(request["retake_id"]) if request.get("retake_id") else None
    redo = set()
    if original is not None:
        receipt = read(original / "production.json")
        if read(original / "state.json")["owner"] != state["owner"] or receipt["plan_id"] != request["plan_id"]:
            raise ValueError("The retake does not belong to this storyboard")
        redo = retake_sequence(plan, request["retake_shot"], method)

    runs = scene_runs(plan["shots"]) if production_direction and "scenes" in plan and original is None else [plan["shots"]]
    devices = worker_devices(rendering, settings.get("harness", {}), len(runs))
    if len(devices) < 2 or staged or omni_review:
        devices = []

    def render_sample(folder, device, voices):
        video = folder / "video.mp4"
        metrics = folder / "metrics.json"
        if prior_assets is not None and not video.is_file() and not metrics.is_file():
            relative = folder.relative_to(root)
            source = prior_assets / relative
            payload = read(folder / "input.json")
            asset = relative.parts[0] == "asset-refs" and payload["mode"] == "t2v"
            master = continuous and relative.parts == ("shot01", "still")
            native = relative.parts[0] == "native-takes" and (
                len(relative.parts) == 2 or version >= 17 and relative.parts[2:] == ("opening", "still"))
            if ((asset or master or native)
                    and all((source / name).is_file() for name in ("input.json", "video.mp4", "metrics.json"))
                    and read(source / "input.json") == payload
                    and all((source / ref["name"]).is_file()
                            and media_hash(source / ref["name"]) == media_hash(folder / ref["name"])
                            for ref in payload["references"])):
                os.link(source / video.name, video)
                os.link(source / metrics.name, metrics)
        if not (video.is_file() and metrics.is_file()):
            local = rendering
            if device is not None:
                local = {**rendering, "env": {**rendering.get("env", {}), "CUDA_VISIBLE_DEVICES": device}}
            if not run_job(cfg, local, store, folder, "video", tracked=False,
                           conditioner=conditioner if device is None else None):
                raise ValueError(f"Shot generation failed in {folder.name}")
        if voices and read(metrics).get("reference_audio_rows", 0) <= 0:
            raise ValueError("The sampler did not encode the supplied voice references")
        return video

    def sample(folder, seconds, caption, seed, image=None, anchors=(), ending=None, device=None,
               pin_opening=False, voices=(), preserve_opening_pixels=False, preview_reference_edge=None,
               dialogue_window=None, set_anchor=None):
        if read(root / "state.json")["status"] == "canceled":
            raise ValueError("Production was canceled")
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        references = []
        if preserve_opening_pixels:
            first = image if image is not None else anchors[0][0]
            native_opening = pad_opening_frame(first, folder / "native-opening.png", request["height"])
            if image is not None:
                image = native_opening
                if ending is not None:
                    ending = pad_opening_frame(ending, folder / "native-ending.png", request["height"])
            else:
                anchors = [(native_opening, anchors[0][1]), *anchors[1:]]
        if image is not None:
            sources = [(image, "reference.png")]
            if ending is not None:
                sources.append((ending, "ending-reference.jpg"))
        else:
            sources = [(path, f"reference-{index}.png") for index, (path, _) in enumerate(anchors, 1)]
        sources.extend((path, f"voice-{i}.wav") for i, (path, _) in enumerate(voices, 1))
        for source, filename in sources:
            target = folder / filename
            if not target.exists():
                try:
                    os.link(source, target)
                except OSError as error:
                    if error.errno != errno.EXDEV:
                        raise
                    shutil.copyfile(source, target)
            elif media_hash(target) != media_hash(source):
                raise ValueError("A frozen shot reference changed")
            references.append({"kind": "audio" if target.suffix == ".wav" else "image", "name": target.name})
        mode = "fl2v" if ending is not None else "i2v" if image is not None else "ref2v" if anchors else "t2v"
        payload = dict(kind="video", mode=mode, height=request["height"],
                       seconds=seconds, prompt=caption, seed=seed, references=references, _precision_profile=profile)
        if pin_opening:
            payload["_pin_reference_start"] = True
        if preview_reference_edge is not None:
            payload["_preview_reference_edge"] = preview_reference_edge
        if dialogue_window is not None:
            payload["_dialogue_window"] = dialogue_window
        if set_anchor is not None:
            payload["_set_anchor"] = set_anchor
        input_path = folder / "input.json"
        if input_path.is_file() and read(input_path) != payload:
            raise ValueError("Existing shot inputs changed")
        if not input_path.is_file():
            write(input_path, payload)
        video = render_sample(folder, device, voices)
        if dialogue_window is not None and not read(folder / "metrics.json").get("dialogue_audio_rows"):
            raise ValueError("The sampler did not align the verified dialogue")
        return video

    def opening_from_preview(directory, preview, caption, seed, anchors, context, device, *, check_state=False,
                             preview_reference_edge=None, registered_view=None, angle_reference=None,
                             stationary_cast_count=None, camera_guide=None):
        reference = directory / "storyboard.png"
        closing = version >= 19 and context.get("frame_role") == "ending"
        independent_reviewer = store.ready("llm", requires="storyboard_choice") or (
            (request.get("_review_openings") or store.ready("video", requires="separate_llm")) and store.ready("llm")
        )
        review = omni_review or (plan.get("scenes") and plan.get("stage_opening_for_action")
                                and independent_reviewer)
        if staged and not (independent_reviewer or defer):
            raise ValueError("The visual reviewer is needed to approve a staged opening")
        if not (review or staged):
            extract_still(ffmpeg, preview, reference, 4, ending=closing, opening=not closing and "story" in plan)
            return
        from .film_review import camera_opening_options, select_storyboard

        if staged:
            from .take_review import opening_cast_inventory

            note = ""
            history = []
            for attempt in range(3 + retries):
                work = directory / f"opening-{attempt + 1}"
                work.mkdir(mode=0o700, exist_ok=True)
                candidate = work / "candidate.png"
                direction = caption + f" Correct this actual framing issue: {note}"
                people = context.get("visible_people", [])
                props_in_view = set(context.get("projected_screen_centers", {})) - set(people)
                if len(people) == 1:
                    direction = offscreen_eyelines(direction, people[0], plan["story"]["cast"])
                    direction += (f" Compose a solo medium shot of {people[0]}, with the full face in frame. "
                                  "Use an unobstructed view of the subject and empty furniture at both sides. "
                                  "Every other character stays completely beyond the camera crop.")
                if people and props_in_view and not context.get("allow_detail_crop"):
                    direction += (" Frame the speaking face, acting hands and required props together. "
                                  f"Keep {', '.join(sorted(props_in_view))} clearly visible in the same frame.")
                if (frozen := work / "input.json").is_file():
                    direction = read(frozen)["prompt"]
                source = preview if attempt == 0 else sample(
                    work, 4, direction,
                    (seed + 17471 * attempt) % 2**32, anchors=anchors, device=device)
                extract_still(ffmpeg, source, candidate, 4, opening=True, choose=lambda frames:
                    select_storyboard(store, work, state["owner"], context, frames, anchors, defer=defer))
                record = work / "opening-review.json"
                if not record.is_file() or not (decision := read(record)).get("job_id"):
                    raise ValueError("The refined opening is saved and waiting for the visual reviewer")
                if decision["approved"] and "visible_people" in context:
                    inventory = opening_cast_inventory(store, state["owner"], work, candidate, context, defer=defer)
                    count, expected = inventory["people_in_acting_space"], len(context["visible_people"])
                    detail_crop = context.get("allow_detail_crop") and count == 0 and expected > 0
                    decision["opening_cast"] = inventory
                    if count > expected or (count < expected and not detail_crop and not context.get("allow_missing_people")):
                        decision["approved"] = False
                        decision["evidence"] = (f"Show only the {expected} planned people. The separate count found {count}. "
                                                + inventory["evidence"])
                history.append(decision)
                if decision["approved"]:
                    write(directory / "opening-review.json", {**decision, "attempts": history})
                    candidate.replace(reference)
                    return
                note = decision["evidence"]
            raise ValueError("The refined opening still has visible issues after the reviewed candidates")

        draft = directory / ".opening.png"
        owner = state["owner"]
        def choose_scene_view(work, frames):
            same_camera = version >= 27 and registered_view is not None
            camera_reference = angle_reference or (registered_view if same_camera else None)
            heads = len(context.get("visible_people", ())) if version >= 32 and context.get("require_full_heads") else 0
            if camera_reference is not None or heads:
                frames = camera_opening_options(work, frames, camera_reference,
                                                settings.get("harness", {}).get("alternate_coverage", {}),
                                                rendering.get("python"), device,
                                                stationary_cast_count=stationary_cast_count,
                                                same_camera=same_camera, prefer_registered=version >= 32,
                                                headroom_count=heads,
                                                require_distinct=context.get("camera_change_required", False),
                                                camera_guide=camera_guide)
                if not frames:
                    write(work / "opening-review.json", {
                        "approved": False, "geometry_failed": True,
                        "evidence": ("Restore the established camera view and actor stations across the cut."
                                     if same_camera else
                                     "Use the translated camera while keeping the set and actor positions."
                                     if context.get("camera_change_required") else
                                     "Leave visible space above every actor's head." if camera_reference is None else
                                     "Keep the actor stations and their complete heads in the planned frame.")})
                    return None
            return select_storyboard(store, work, owner, context, frames, anchors, defer=defer,
                                     allow_unverified=omni_review, registered_view=registered_view)

        clean_guided_preview = version >= 34 and camera_guide is not None
        extract_still(ffmpeg, preview, draft, 4, ending=closing, opening=not closing,
                      guided=clean_guided_preview, choose=lambda frames: choose_scene_view(directory, frames))
        decision_path = directory / "opening-review.json"
        if decision_path.is_file():
            decision = read(decision_path)
            framing_failed = decision.get("heads_visible") is False or decision.get("set_visible") is False
            if not closing and (decision.get("geometry_failed") or (
                    decision.get("job_id") and not decision["approved"] and (check_state or not omni_review or framing_failed))):
                revision = directory / "still-corrected"
                corrected = revision / "candidate.png"
                note = f" Correct the visible opening-frame issue found in the first draft: {decision['evidence']}"
                correction = caption + note
                if check_state:
                    picture, separator, sound = caption.partition("\n\noverall_soundscape: ")
                    correction = f"{picture}{note}{separator}{sound}"
                try:
                    alternate = sample(revision, 4, correction, (seed + 17471) % 2**32, anchors=anchors,
                                       device=device, preview_reference_edge=preview_reference_edge,
                                       pin_opening=camera_guide is not None and len(anchors) > 1)
                    extract_still(ffmpeg, alternate, corrected, 4, opening=True, guided=clean_guided_preview,
                                  choose=lambda frames: choose_scene_view(revision, frames))
                except (OSError, subprocess.SubprocessError, ValueError) as error:
                    decision["retry"] = type(error).__name__
                else:
                    checked = revision / decision_path.name
                    if checked.is_file():
                        improvement = read(checked)
                        decision["retry"] = improvement
                        if improvement["approved"]:
                            corrected.replace(draft)
                            decision = {**improvement, "original": decision}
                write(decision_path, decision)
        draft.replace(reference)

    def individual_asset_views(kind, key, directory, image, seed, correction, device):
        from .film_review import select_storyboard
        from .stage3d import TURNTABLE_VIEWS, turnaround_sheet, white_background

        bible = plan["story"]
        card = bible["cast" if kind == "character" else "props"][key]
        design = f"{card['name']}: {card['look']}."
        if kind == "character":
            design += f" Fixed wardrobe: {card['wardrobe']}. Use a neutral stance with head and feet visible."
        medium = re.split(r"[,，]", bible["style"], maxsplit=1)[0] if shared_cut_placements else bible["style"]
        views = []
        pending = None
        for index, (view, camera) in enumerate(TURNTABLE_VIEWS, 1):
            work = directory / view
            work.mkdir(mode=0o700, parents=True, exist_ok=True)
            still = work / "view.png"
            approval = work / "labeled-view.json"
            needs_label = shared_cut_placements and index > 1
            accepted = still.is_file() and (
                not needs_label or approval.is_file() and read(approval)["sha256"] == media_hash(still)
            )
            if not accepted:
                geometry = work / "geometry.png"
                if not geometry.is_file():
                    white_background(staging / f"{kind}-{key}-{index}.png", geometry)
                anchors = [(geometry, "match the exact 3D view angle and silhouette")]
                if views:
                    anchors.append((views[0], "retain the subject identity, material and clothing colors from the front view"))
                if shared_cut_placements:
                    anchors = ([(views[0], "retain this finished subject, clothing and materials"),
                                (geometry, "use this view only for orientation and outer silhouette")] if views else [])
                context = {"framing": camera, "reference_view": view, "asset": design, "medium": medium,
                           "check_white_margin": shared_cut_placements}
                note = correction
                old = directory.parent / "revision" / view
                for attempt in range(3):
                    choice = work / f"view-choice-{attempt + 1}"
                    choice.mkdir(mode=0o700, exist_ok=True)
                    description = (
                        f"One full production reference view of a single subject, {camera}. {medium} "
                        f"{design} Center the entire refined subject with generous margins on pure white. Keep "
                        f"the camera static. Match the 3D orientation and finish the surface in the intended medium. "
                        f"Apply the visual review feedback for this view: {note}"
                    )
                    if shared_cut_placements:
                        description += (" Use a seamless, evenly lit white cyclorama and diffuse studio light. "
                                        "Keep all scene furniture, windows, floor seams and overlays outside the image.")
                    if anchors:
                        retention = ("Render one finished view." if shared_cut_placements else
                                     "Use the first reference for the camera angle. Render one finished view.")
                        caption = reference_caption(description, anchors, retention, structured=True)
                    else:
                        caption = (f"integrated_multimodal_description: [Shot 1] {description}\n\n"
                                   "overall_soundscape: Quiet room tone.\n\nnon_diegetic_music: None")
                    if (frozen := choice / "input.json").is_file():
                        caption = read(frozen)["prompt"]
                    if (attempt == 0 and (old / "video.mp4").is_file()
                            and (old == work or not (old / "view-choice-1" / "opening-review-job.json").exists())):
                        preview = old / "video.mp4"
                    else:
                        preview = sample(choice, 4, caption, (seed + index * 311 + attempt * 17389) % 2**32,
                                         anchors=anchors, device=device)
                    candidate = choice / "candidate.png"
                    try:
                        extract_still(ffmpeg, preview, candidate, 4, choose=lambda frames:
                            select_storyboard(store, choice, state["owner"], context, frames, anchors, defer=defer))
                    except ReviewPending as review:
                        if not views:
                            raise
                        pending = pending or review
                        break
                    verdict = read(choice / "opening-review.json")
                    if verdict["approved"]:
                        candidate.replace(still)
                        if needs_label:
                            write(approval, {"sha256": media_hash(still), "job_id": verdict["job_id"]})
                        accepted = True
                        break
                    if not (verdict.get("job_id") or verdict.get("background_failed")):
                        raise ValueError("The asset view is saved and waiting for visual review")
                    note = verdict["evidence"]
                else:
                    raise ValueError(f"The {view} view of {key} needs a visually approved reference")
            if accepted:
                views.append(still)
        if pending is not None:
            raise pending
        turnaround_sheet(views, image)

    def load_asset(kind, key, device=None, correction="", attempt=1):
        name = f"{kind}-{key}"
        directory = root / "asset-refs" / name
        if correction:
            directory = directory / ("revision" if attempt == 1 else f"revision-{attempt}")
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        isolated = staged and shared_cut_placements and correction and kind != "location"
        image = directory / ("card-isolated.png" if isolated else "card.png")
        approval = directory / "labeled-turnaround.json"
        needs_labeled_views = isolated and not provider
        if not image.is_file() or (needs_labeled_views and (
            not approval.is_file() or read(approval)["sha256"] != media_hash(image)
        )):
            if not correction and original is not None and name in receipt.get("assets", {}):
                source = original / "asset-refs" / name / "card.png"
                if media_hash(source) != receipt["assets"][name]:
                    raise ValueError("A reused asset card differs from its receipt")
                os.link(source, image)
            else:
                prompt = asset_card_prompt(plan, kind, key, isolate=version >= 4, turnaround=staged,
                                           neutral_state=key in changing_props,
                                           treatment=settings["harness"].get("asset_visual_treatment"))

                if correction:
                    prompt += " Correct this visible reference issue: " + correction
                    if omni_review and kind == "character":
                        prompt += (
                            " A locked eye-level head-and-shoulders portrait. The entire head, hairline, "
                            "eyes and chin are in frame from the first frame through the end. Keep the camera still."
                        )
                offset = {"character": 1000, "location": 1001, "prop": 1500}[kind]
                seed = (request["seed"] + offset + 2 * int(key[1:]) + (2309 * attempt if correction else 0)) % 2**32
                if provider:
                    pending = directory / ".card.png"
                    write(directory / "image-request.json", {"prompt": prompt, "seed": seed, "previous_frame": None})
                    subprocess.run([*provider, str(directory / "image-request.json"), str(pending)], check=True, timeout=600)
                    pending.replace(image)
                elif staged and correction and kind != "location":
                    views_dir = directory / "isolated" if isolated else directory
                    individual_asset_views(kind, key, views_dir, image, seed, correction, device)
                    if needs_labeled_views:
                        write(approval, {"sha256": media_hash(image)})
                else:
                    anchors = []
                    if staged:
                        role = "fixed geometry, materials and view angles"
                        retention = "Refine the geometry into the described medium. Preserve the separate view angles and common 3D shape."
                        if shared_cut_placements and correction:
                            role = "keep only the outer geometry, landmark positions and viewing angles"
                            retention = ("Replace proxy materials with the specified finished surfaces. "
                                         "Preserve the separate view angles and common 3D shape.")
                        anchors = [(staging / f"{name}.png", role)]
                        prompt = reference_caption(prompt, anchors, retention, structured=True)
                    elif version >= 4 and correction and kind == "location":
                        prior = directory.parent / "card-initial.png"
                        anchors = [(prior, "the established composition, geometry, material and colors")]
                        prompt = reference_caption(prompt, anchors,
                            "Keep the approved design details. Correct the specific issue described in the shot.",
                            structured=True)
                    if not staged and kind == "character" and cast_images and plan.get("stage_opening_for_action") and version < 4:
                        anchors = [(next(iter(cast_images.values())), "the established animation style and materials")]
                        prompt = reference_caption(prompt, anchors, "Match the medium and level of stylization. "
                                                   "Use the described new character’s own features, age, and outfit.",
                                                   structured=production_direction)
                    if (frozen := directory / "input.json").is_file():
                        prompt = read(frozen)["prompt"]
                    preview = sample(directory, 4, prompt, seed, anchors=anchors, device=device)
                    extract_still(ffmpeg, preview, image, 4)
        if not correction:
            asset_hashes[name] = media_hash(image)
        return image

    def card_candidates(kind, image):
        clip = image.with_name("video.mp4")
        if not omni_review or (kind != "character" and (kind != "location" or version < 14)) or not clip.is_file():
            return [image]
        candidates = [image]
        for index, at in enumerate((3.3, 3.9), 1):
            candidate = image.with_name(f"card-late-{index}.png")
            if not candidate.is_file():
                subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-ss", str(at), "-i", str(clip),
                                "-frames:v", "1", "-threads", "1", str(candidate)], check=True, timeout=30)
            if candidate.is_file() and media_hash(candidate) not in {media_hash(path) for path in candidates}:
                candidates.append(candidate)
        return candidates

    if asset_hashes is not None and production_direction:
        assets = list(dict.fromkeys(
            (kind, key)
            for shot in plan["shots"]
            for kind, keys in (("character", shot["cast"]), ("location", [shot["location"]]),
                               ("prop", [key for key in shot.get("prop_states", shot["props"]) if key in prop_reference_ids]))
            for key in keys
        ))
        catalogs = {"character": cast_images, "location": scene_images, "prop": prop_images}
        inventory = root / "asset-receipt.json"
        frozen_assets = read(inventory) if inventory.is_file() else None
        asset_lock = Lock()
        asset_count = 0
        write(root / "progress.json", {"step": 0, "steps": len(assets), "phase": "assets"})

        def prepare_cards(batch, device):
            nonlocal asset_count
            for kind, key in batch:
                catalogs[kind][key] = load_asset(kind, key, device)
                with asset_lock:
                    asset_count += 1
                    write(root / "progress.json", {"step": asset_count, "steps": len(assets), "phase": "assets"})

        if devices:
            # Later character cards use the first character's selected medium and materials.
            first = next((item for item in assets if item[0] == "character"), assets[0])
            prepare_cards([first], devices[0])
            remaining = [item for item in assets if item != first]
            with ThreadPoolExecutor(max_workers=len(devices)) as pool:
                tasks = [pool.submit(prepare_cards, remaining[i::len(devices)], device)
                         for i, device in enumerate(devices)]
                for task in tasks:
                    task.result()
        else:
            prepare_cards(assets, None)
        if frozen_assets is not None and frozen_assets != asset_hashes:
            raise ValueError("The character, set or prop reference changed after production started")
        if frozen_assets is None:
            if check_assets and original is None:
                from .asset_review import ask_about_assets

                cards = {}
                kinds = {}
                for kind, key in assets:
                    card = catalogs[kind][key]
                    initial = card.with_name("card-initial.png")
                    if not initial.is_file():
                        os.link(card, initial)
                    name = f"{kind}-{key}"
                    direction = asset_card_prompt(plan, kind, key, neutral_state=key in changing_props,
                                                  treatment=settings["harness"].get("asset_visual_treatment"))
                    if staged and kind != "location":
                        direction += (" This is a three-view turnaround of the same single identity on pure white. "
                                      "Assess silhouette, face or distinguishing details across front, side and rear.")
                    cards[name] = (direction, card_candidates(kind, initial))
                    kinds[name] = (kind, key)
                write(root / "progress.json", {"step": 0, "steps": len(assets), "phase": "asset_review"})
                brief = plan["case"]["brief"]
                approved = ask_about_assets(store, root, state["owner"], plan["story"]["style"], cards, "initial",
                                            brief=brief, turnaround=staged, defer=defer)
                if approved is not None:
                    candidates = cards.copy()
                    for attempt in range(1, (3 if version >= 5 else 2) + retries):
                        revised = {}
                        pending = None
                        for name, result in approved.items():
                            kind, key = kinds[name]
                            if result["approved"] or (attempt > 1 and kind != "prop" and not (staged or omni_review)):
                                continue
                            direction, options = candidates[name]
                            try:
                                alternative = load_asset(kind, key, devices[0] if devices else None,
                                                         result["correction"], attempt)
                            except ReviewPending as review:
                                pending = pending or review
                                continue
                            revised[name] = (direction, [*options, *card_candidates(kind, alternative)])
                        if pending is not None:
                            raise pending
                        if not revised:
                            break
                        label = "revised" if attempt == 1 else f"revised-{attempt}"
                        if staged and shared_cut_placements and not provider:
                            label += "-labeled"
                        verdict = ask_about_assets(store, root, state["owner"], plan["story"]["style"],
                            revised, label,
                            brief=brief, turnaround=staged, defer=defer)
                        if verdict is None:
                            break
                        candidates.update(revised)
                        approved.update(verdict)

                    for name, result in approved.items():
                        kind, key = kinds[name]
                        canonical = catalogs[kind][key]
                        source = candidates[name][1][int(result["selected"].rsplit("-", 1)[1].split(".")[0]) - 1]
                        if media_hash(source) == media_hash(canonical):
                            continue
                        with TemporaryDirectory(dir=canonical.parent, prefix=".card-selection-") as scratch:
                            pending = Path(scratch) / "card.png"
                            os.link(source, pending)
                            pending.replace(canonical)
                        asset_hashes[name] = media_hash(canonical)
                write(root / "asset-review.json", {"assets": approved, "reviewed": approved is not None})
                if staged and (approved is None or any(not item["approved"] for item in approved.values())):
                    raise ValueError("The 3D reference cards need visual approval before shot generation")
            write(inventory, asset_hashes)
        review_path = (original or root) / "asset-review.json"
        if version >= 5 and review_path.is_file():
            for name, decision in (read(review_path).get("assets") or {}).items():
                if name.startswith("prop-") and not decision["approved"]:
                    prop_images.pop(name.removeprefix("prop-"), None)
        style_image = next(iter(cast_images.values()), next(iter(scene_images.values())))

    total = len(plan["shots"])
    numbering = speaker_ids(plan["shots"])
    progress_lock = Lock()
    finished_count = 0
    initial_prop_states = {}
    if omni_review:
        for shot in plan["shots"]:
            for key, pair in shot.get("prop_states", {}).items():
                initial_prop_states.setdefault(key, pair["start"]["state"])
    master_cast = {}
    if continuous:
        prior = None
        for shot in plan["shots"]:
            present = master_cast[prior["number"]] if linked_opening(plan, shot, prior) else ()
            master_cast[shot["number"]] = tuple(dict.fromkeys((*present, *shot["cast"])))
            prior = shot

    def continuity_prop_cards(shot, previous_shot):
        if previous_shot is None:
            return prop_images
        previous_states = previous_shot.get("prop_states", {})
        shot_states = shot.get("prop_states", {})
        changed = {key for key, pair in shot_states.items()
                   if pair["start"]["state"] != initial_prop_states[key]
                   and previous_states.get(key, {}).get("end") == pair["start"]}
        # The preceding closing frame carries state changes such as an opened lid.
        return {key: card for key, card in prop_images.items() if key not in changed}

    def report(phase, scene, *, finished=False):
        nonlocal finished_count
        with progress_lock:
            finished_count += int(finished)
            write(root / "progress.json", {"step": finished_count, "steps": total, "phase": phase, "scene": scene})

    timed_dialogue = all(not shot.get("dialogue") or isinstance(shot["dialogue"], list) for shot in plan["shots"])
    if native_takes and scene_images and original is None and timed_dialogue:
        from .native_production import carried_prop_changes, fixed_prop_changes, render_native_production
        from .take_review import review_cut

        freeze_opening_state = version == 22
        carryovers = None
        if repaired := request.get("_native_first_scope_from"):
            repaired_root = store.folder(repaired)
            keys = ("model", "dit", "text_encoder", "height", "seed", "seconds", "aspect_ratio")
            for source in (repaired_root, prior_assets):
                if source is None or read(source / "state.json")["owner"] != state["owner"]:
                    raise ValueError("A frozen set of scene takes belongs to a different workspace")
                source_state = read(source / "state.json")
                source_request = read(source / "input.json")
                if (source_state["status"] != "done" or read(source / "SHOT_PLAN.json") != plan
                        or any(source_request.get(key) != request.get(key) for key in keys)):
                    raise ValueError("The preserved scene takes differ from the completed storyboard and sampling profile")
            carryovers = (repaired_root, prior_assets)

        def prepare_scene_opening(folder, shot, anchors, seed, device=None, *, registered_view=None,
                                  angle_reference=None, stationary_cast_count=None, joint_action=False,
                                  require_distinct=False, camera_guide=None):
            opening_shot = shot
            if version >= 24 and shot.get("sampling_visual"):
                shot = {**shot, **shot["sampling_visual"]}
            reference = folder / "storyboard.png"
            if reference.is_file():
                return reference
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            opening_version = 7 if joint_action else version
            if (not freeze_opening_state and opening_version < 9 and prior_assets is not None
                    and (prior_assets / "SHOT_PLAN.json").is_file()
                    and read(prior_assets / "SHOT_PLAN.json") == plan):
                prior_opening = prior_assets / folder.relative_to(root)
                prior_still = prior_opening / "storyboard.png"
                prior_review = prior_opening / "opening-review.json"
                prior_take = prior_opening.parent / "take.json"
                same_start = not joint_action or (
                    prior_take.is_file() and read(prior_take)["shots"][0] == shot["number"])
                if same_start and prior_still.is_file() and prior_review.is_file() and read(prior_review).get("approved"):
                    os.link(prior_still, reference)
                    write(folder / "opening-review.json", read(prior_review))
                    return reference
                saved = prior_assets / f"shot{shot['number']:02d}"
                still, review, adopted = (saved / name for name in
                                          ("storyboard.png", "opening-review.json", "adopted-take.json"))
                if (still.is_file() and review.is_file() and adopted.is_file() and read(review).get("approved")
                        and media_hash(still) == read(adopted).get("opening_sha256")):
                    os.link(still, reference)
                    write(folder / "opening-review.json", read(review))
                    return reference
            catalog = plan["story"]
            location = catalog["locations"][shot["location"]]
            visible = [catalog["cast"][key]["name"] for key in shot.get("opening_cast", shot["cast"])]
            arrivals = ([catalog["cast"][key]["name"] for key in shot["cast"]
                         if key not in shot.get("opening_cast", shot["cast"])] if version >= 28 else [])
            composition = opening_shot if arrivals else shot
            opening = asset_names(plan, composition["start_state"])
            framing = asset_names(plan, composition["framing"])
            physical_props = asset_names(plan, prop_state_description(shot, "start"))
            action = asset_names(plan, shot["action"])
            if version >= 24 and shot.get("dialogue"):
                opening, framing, action = (dialogue_visual_text(value, shot["dialogue"])
                                            for value in (opening, framing, action))
            changes = fixed_prop_changes(shot) if opening_version >= 18 else {}
            speaking = opening_version >= 11 and any(not line["offscreen"] for line in shot.get("dialogue", ()))
            if speaking:
                framing += " Frame the speaking faces together with the acting hands and the story object."
            needed_view = "Frame the faces, the places to move, and the objects needed for this action"
            if opening_version >= 14 and visible and shot["camera"] in {"wide", "reverse"}:
                needed_view = ("Establish the full acting area before movement begins. Keep the planned actors' "
                               "complete heads and the space they will move through in frame. Show the objects "
                               "and the route used in this action")
            if opening_version >= 14 and shot["camera"] == "detail" and shot.get("props") and not shot.get("dialogue"):
                needed_view = ("Frame only the necessary hand, attached sleeve, object and the surface they touch. "
                               "Keep the object at its actual scale against the fingers. Crop out surrounding figures. "
                               "Show the opening before this action")
            layout_detail = (" Maintain one physical instance of each fixed landmark and carry its layout across this cut."
                             if opening_version >= 8 else "")
            if (version >= 32 and shot["camera"] == "wide" and not angle_reference and registered_view is None
                    and shot.get("scene_blocking")):
                layout_detail += (
                    " Give each resident a distinct, readable position with enough room for hands and the next "
                    "action. Include the existing workpieces and fixed supports at their established stations, "
                    "with the current prop state. Place each visible story object once in its stated opening "
                    "position. Keep the way clear for later movement."
                )
            if require_distinct:
                layout_detail += (
                    " Begin immediately in the new camera view. Show the established set from a different side, "
                    "with the foreground and background changing their relative positions in perspective. "
                    "Keep all furniture, support surfaces, actors and lighting in the same physical positions."
                )
            if camera_guide is not None:
                layout_detail += (
                    " Use the translated camera guide for the exact viewing direction and screen placements. "
                    "Restore full, clean people and architecture using the appearance references."
                )
            if (not freeze_opening_state and opening_version >= 10 and shot.get("first")
                    and shot["first"] != shot["start_state"]):
                carried_state = asset_names(plan, shot["first"])
                layout_detail += (f" The physical checkpoint at the preceding cut was {carried_state} "
                                  "Preserve that position and condition for each object visible from this camera.")
            instant = f"{needed_view}: {action}. "
            if changes:
                instant = ("Freeze the visible state immediately before movement. Frame the actors and the relevant "
                           "hand and object contact clearly at that instant. Keep the same composition throughout. ")
            if freeze_opening_state or version >= 31:
                instant = (f"{needed_view.rstrip('.。')}. Hold this opening pose and object state "
                           "throughout the still preview. Keep the camera locked. ")
            if version >= 31 and shot["camera"] in {"reverse", "reaction"} and shot.get("scene_blocking"):
                if set(shot["scene_blocking"]["before"]) - set(shot.get("opening_cast", shot["cast"])):
                    instant = ("Hold the planned selective camera view and opening pose. Frame the performing actor, "
                               "their hands and the relevant part of the set. Keep the other resident stations "
                               "beyond the framing throughout the still preview.")
            if arrivals:
                instant = (f"Hold the composition just before {', '.join(arrivals)} enters. "
                           f"Show only {', '.join(visible) or 'the empty set'} at this instant. "
                           "Keep the route for the later action open.")
            caption = reference_caption(
                "One cinematic opening still before the action begins. "
                f"{visual_context(plan, shot, opening_only=freeze_opening_state or bool(shot.get('scene_blocking')))} "
                f"{framing} {opening} {physical_props} {instant}"
                f"Preserve the exact location and lighting.{layout_detail}",
                anchors, "Use the set as the fixed physical location and the appearance cards for their named assets.",
                structured=True)
            report("reference", shot.get("scene"))
            preview_edge = settings.get("harness", {}).get("native_reference_edge") if version >= 7 else None
            preview = sample(folder / "still", 4, caption, seed, anchors=anchors, device=device,
                             preview_reference_edge=preview_edge, pin_opening=camera_guide is not None and len(anchors) > 1)
            detail_crop = shot["camera"] == "detail" or (version < 32 and bool(changes))
            context = {"framing": framing, "opening": opening, "action": action, "props": physical_props,
                       "visible_people": visible, "require_full_heads": bool(visible) and (speaking or not detail_crop),
                       "allow_detail_crop": not speaking and detail_crop,
                       "required_set": f"{location['name']}. {location['layout']}. {location['light']}."}
            if require_distinct:
                context["camera_change_required"] = True
            if arrivals:
                context["later_arrivals"] = arrivals
            if shot.get("scene_blocking"):
                from .scene_blocking import blocking_direction

                context["physical_stations"] = blocking_direction(plan, shot, opening=True)
                context["opening"] = f"{context['physical_stations']} {opening}".strip()
                context["check_landmark_design"] = True
                if version >= 32 and shot["scene_blocking"]["full_view"]:
                    from .take_review import posture

                    expected = {}
                    for key in shot.get("opening_cast", shot["cast"]):
                        station = shot["scene_blocking"]["before"].get(key, {})
                        if pose := posture(station.get("pose") or ""):
                            expected[catalog["cast"][key]["name"]] = pose
                    context["expected_postures"] = expected
            checkpoints = changes
            if version >= 35 or (version >= 29 and shot["camera"] == "detail"):
                checkpoints = {key: states for key, states in shot.get("prop_states", {}).items()
                               if key in shot.get("props", {})}
            if version >= 31 and shot["number"] > 1:
                prior = plan["shots"][shot["number"] - 2]
                if linked_opening(plan, shot, prior):
                    checkpoints = {**checkpoints, **{key: pair for key, pair in carried_prop_changes(prior, shot).items()
                                                     if key in shot.get("props", {})}}
            if checkpoints:
                context["prop_checkpoint"] = asset_names(
                    plan, prop_state_description({"prop_states": checkpoints}, "start"))
            opening_from_preview(folder, preview, caption, seed, anchors, context, device,
                                 check_state=version >= 6, preview_reference_edge=preview_edge,
                                 registered_view=registered_view, angle_reference=angle_reference,
                                 stationary_cast_count=stationary_cast_count, camera_guide=camera_guide)
            return reference

        def prepare_scene_ending(folder, shot, anchors, opening, seed, device, *, changes):
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            reference = folder / "storyboard.png"
            finish = asset_names(plan, shot["end_state"])
            checkpoint = asset_names(plan, prop_state_description({"prop_states": changes}, "end"))
            if not reference.is_file():
                visible = [plan["story"]["cast"][key]["name"] for key in shot["cast"]]
                framing = "The camera, frame boundaries and focal length are exactly those of the opening image."
                preview_edge = settings.get("harness", {}).get("native_reference_edge")
                report("reference", shot.get("scene"))
                if version >= 19:
                    action = asset_names(plan, shot["action"])
                    prompt = (
                        "For the target video, at 0.00 seconds into the target video, <Picture 1> "
                        "(from [Shot 1]) is fully referenced.\n\n"
                        f"integrated_multimodal_description: [Shot 1] {framing} {action}. "
                        f"Complete that action in the first two seconds, then hold its visible result. {finish} {checkpoint} "
                        "Keep the same background, positions of stationary people, prop scale, lighting and focus.\n\n"
                        "overall_soundscape: Only the sounds of the action and its surroundings.\n\n"
                        "non_diegetic_music: N/A"
                    )
                    preview = sample(folder / "still", 4, prompt, seed, image=opening,
                                     preserve_opening_pixels=True, device=device)
                else:
                    prompt = reference_caption(
                        f"One motionless closing frame at the end of the action. {framing} {finish} {checkpoint} "
                        "Preserve fixed landmarks, the positions of stationary people and objects, costume and light. "
                        "Show the resulting visible contact with the prop at its original scale.",
                        anchors, "Retain the opening camera and surfaces. Change the actor gesture and prop state "
                        "only as required by this closing frame.", structured=True)
                    preview = sample(folder / "still", 4, prompt, seed, anchors=anchors, device=device,
                                     preview_reference_edge=preview_edge)
                context = {"framing": framing, "opening": finish, "frame_role": "ending", "prop_checkpoint": checkpoint,
                           "visible_people": visible, "allow_detail_crop": True}
                opening_from_preview(folder, preview, prompt, seed, anchors, context, device,
                                     preview_reference_edge=preview_edge, registered_view=opening)
            verdict = folder / "opening-review.json"
            registration = folder / "opening-registration.json"
            if verdict.is_file() and registration.is_file() and read(verdict).get("approved"):
                digest = media_hash(reference)
                if any(row["candidate_sha256"] == digest and row["status"] == "confirmed"
                       for row in read(registration)["candidates"]):
                    return reference
            return None

        def prepare_scene_speech(folder, shot):
            from .voice_reference import verified_dialogue_reference, verified_dialogue_take

            if version >= 29:
                return verified_dialogue_take(prior_assets, shot, folder / "speech.wav", ffmpeg,
                                              cast=plan["story"]["cast"])
            return verified_dialogue_reference(prior_assets, shot, folder / "speech.wav", ffmpeg,
                                               cast=plan["story"]["cast"])

        def review_native_take(shot, canonical_set, opening, preceding, witness, folder, clip):
            from .scene_blocking import blocking_direction
            from .take_review import take_decision

            if not defer and not store.ready("llm"):
                return None
            layout = plan["story"]["locations"][shot["location"]]["layout"]
            last_beat = (shot.get("window_beats") or [shot])[-1]
            scope = {**shot, "native_scene_review": {
                "physical_stations": blocking_direction(plan, shot),
                "layout": layout,
                "characters": {key: row["name"] for key, row in plan["story"]["cast"].items()},
                "opening_prop_states": asset_names(plan, prop_state_description(shot, "start")),
                "closing_prop_states": asset_names(plan, prop_state_description(last_beat, "end")),
                "objects": {key: plan["story"]["props"][key]
                            for key in shot.get("prop_states", shot.get("props", {}))
                            if key in plan["story"]["props"]},
            }}
            if version >= 32:
                from .scene_blocking import intentional_hold

                scope["native_scene_review"].update(one_view="window_beats" not in shot,
                                                    intentional_hold=intentional_hold(shot))
            refs = [(canonical_set, "the physical set from its established reference camera")]
            if opening is not None:
                refs.append((opening, "this shot's opening composition"))
            if preceding is not None and preceding != opening:
                refs.append((preceding, "the previous take's last in-set frame"))
            if witness is not None and witness not in {opening, preceding}:
                refs.append((witness, "the established wide view with the current residents at their physical stations"))
            return take_decision(store, state["owner"], root, folder, clip, scope, ffmpeg, refs, defer=defer)

        render_native_production(settings, root, request, plan, asset_hashes, scene_images, cast_images,
                                 prop_images, sample, report, prepare_scene_opening, carryovers=carryovers,
                                 prepare_ending=prepare_scene_ending if 18 <= version < 20 else None,
                                 prepare_speech=prepare_scene_speech if version >= 18 and prior_assets is not None else None,
                                 allow_parallel=not defer, review_take=review_native_take if version >= 31 else None)
        report("cut_review", None)
        verdict = review_cut(store, state["owner"], root, plan, defer=defer, allow_unverified=True)
        approved = not verdict["changes"] and verdict.get("status") != "unverified"
        if version >= 32:
            takes = read(root / "production.json")["native_takes"]
            approved = approved and all(take.get("shot_quality", {}).get("approved", True)
                                        and take.get("authored_camera_cut", {}).get("status", "verified") == "verified"
                                        for take in takes)
        write(root / ("accepted-cut-review.json" if approved else "draft-cut-review.json"), verdict)
        return

    def single_view(card):
        from PIL import Image

        target = card.with_name("front.png")
        if not target.is_file():
            with Image.open(card) as image:
                image.crop((0, 0, image.width // 3, image.height)).save(target)
        return target

    voice_paths = {}
    if staged:
        from .voice_reference import extract_reference, rehearsal_prompt, revise_rehearsal

        rehearsals = plan["stage3d"].get("voices", {})
        write(root / "progress.json", {"phase": "voices", "step": 0, "steps": len(rehearsals)})
        for index, (key, script) in enumerate(rehearsals.items(), 1):
            voice = root / "asset-refs" / f"character-{key}" / "voice.wav"
            voice.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            previous_voice = original / "asset-refs" / f"character-{key}" / "voice.wav" if original else None
            if not voice.is_file() and previous_voice is not None and previous_voice.is_file():
                if media_hash(previous_voice) != receipt.get("voices", {}).get(key):
                    raise ValueError("The reused voice differs from the approved cast recording")
                os.link(previous_voice, voice)
            if not voice.is_file():
                card = single_view(cast_images[key]) if key in cast_images else None
                actor = plan["story"]["cast"][key]
                prompt = rehearsal_prompt(actor, script)
                extended = "sample_seconds" in script
                revised_script = None
                for attempt in range((7 + retries) if extended else 1):
                    seed = (request["seed"] + 2467 + int(key[1:]) + attempt * 17389) % 2**32
                    repair = attempt >= 3
                    rewrite = attempt >= 5
                    if rewrite and revised_script is None:
                        revised_script = revise_rehearsal(store, voice.parent, state["owner"], actor, script, defer=defer)
                    if rewrite:
                        revision = hashlib.sha256(revised_script["line"].encode()).hexdigest()[:10]
                        dirname = f"voice-synthesis-revised-{revision}-{attempt - 4}"
                    elif repair:
                        dirname = f"voice-synthesis-close-{attempt - 2}"
                    else:
                        dirname = "voice-synthesis" if attempt == 0 else f"voice-synthesis-{attempt + 1}"
                    directory = voice.parent / dirname
                    rehearsal = rehearsal_prompt(actor, revised_script) if rewrite else prompt
                    anchors = []
                    if repair:
                        rehearsal = rehearsal.replace(
                            "A single locked portrait against a white studio wall.",
                            "A shoulders-up portrait against a white studio wall. Keep the speaker's mouth clearly "
                            "visible. Speak the entire sentence audibly at an even conversational pace, allowing "
                            "natural pauses for punctuation. Sustain at least two seconds of actual speech."
                        )
                        if card is not None:
                            anchors = [(card, "the appearance and clothing of the only speaker in the close portrait")]
                            visual, sound = rehearsal.split("\n\noverall_soundscape: ", 1)
                            visual = visual.removeprefix("integrated_multimodal_description: [Shot 1] ")
                            visual = reference_caption(visual, anchors, "Frame the face close enough to see each word.",
                                                       structured=True)
                            rehearsal = visual.split("\n\noverall_soundscape: ", 1)[0] + "\n\noverall_soundscape: " + sound
                    if (frozen := directory / "input.json").is_file():
                        rehearsal = read(frozen)["prompt"]
                    clip = sample(directory, script.get("sample_seconds", 4), rehearsal, seed,
                                  image=None if repair else card, anchors=anchors)
                    try:
                        extract_reference(ffmpeg, clip, voice, extended=extended)
                    except ValueError as error:
                        write(directory / "voice-check.json", {"accepted": False, "reason": str(error)})
                        continue
                    write(directory / "voice-check.json", {"accepted": True, "sha256": media_hash(voice)})
                    write(voice.parent / "voice-synthesis.json", {"source": directory.name, "seed": seed,
                                                                   "sha256": media_hash(voice)})
                    break
                else:
                    raise ValueError(f"The rehearsal for {key} needs a usable voice recording")
            voice_paths[key] = voice
            write(root / "progress.json", {"phase": "voices", "step": index, "steps": len(rehearsals)})

    def staged_take(directory, shot, reference, previous, prior_shot, caption, seed, device, *,
                    correction="", cut_revision=None, require_ending=False):
        from .take_review import audit_prop_ending, ending_requirements, opening_corrections, promote_take, take_decision
        from .voice_reference import voice_bindings

        catalog = plan["story"]
        layout = plan["stage3d"]["shots"][str(shot["number"])]
        # Subjects visible in the refined opening are already anchored by that frame.
        cast = [(single_view(cast_images[key]), f"exactly one {catalog['cast'][key]['name']}, with established face and wardrobe")
                for key in shot["cast"] if key in cast_images
                and (not shared_cut_placements or layout["cast"].get(key) is None)]
        props = [(single_view(prop_images[key]), f"the same physical {catalog['props'][key]['name']} and its distinctive geometry")
                 for key in shot.get("prop_states", shot.get("props", {})) if key in prop_images
                 and (not shared_cut_placements or layout["props"].get(key) is None)]
        voices = voice_bindings(plan, shot, voice_paths, numbering)
        attachments = (cast + props)[:8]
        prefix = "take" if cut_revision is None else f"retake-{cut_revision[:12]}"
        active_opening = reference
        if shot["transition"] != "match":
            frozen_opening = directory / f"{prefix}-original-opening.png"
            if not frozen_opening.is_file():
                os.link(reference, frozen_opening)
            active_opening = frozen_opening
        visible = [catalog["cast"][key]["name"] for key, placement in layout["cast"].items() if placement is not None]
        continuity = (f"Only the scripted participants appear. At the opening these are {', '.join(visible) or 'no people'}. "
                      "Preserve one instance of every visible character. Preserve hand ownership and the prop count. "
                      "Use planned entrances, exits and occlusion. Maintain a single camera take.")
        names = {key: card["name"] for group in ("cast", "props") for key, card in catalog[group].items()}
        if shared_cut_placements:
            continuity += (" Use the approved first frame to establish the physical inventory. Keep an object from "
                           "an earlier shot offscreen unless the current shot lists it or explicitly brings it "
                           "into view. Keep natural skin, hair and clothing edges and consistent texture. "
                           "Use natural motion blur for moving edges. Preserve the opening's contrast and lighting.")
            fixed_camera = re.fullmatch(
                r"(?:fixed|static|locked(?:[- ]off)?|stationary)(?: (?:shot|frame|camera|framing))?"
                r"|(?:固定|静止)(?:机位|镜头)?", shot.get("camera_move", "").strip().lower().rstrip(".。"))
            if fixed_camera:
                end_centers = closing_screen_positions.get(str(shot["number"]), {})
                positions = ", ".join(f"{names[key]} near {x:.0%} across the image" for key, (x, _) in end_centers.items())
                if positions:
                    continuity += f" At the end of the camera take, stage {positions} for the following cut."
        review = {key: shot[key] for key in ("number", "seconds", "action", "start_state", "end_state", "motion",
                                            "transition", "framing") if key in shot}
        review.update(opening_people=visible, cast=[catalog["cast"][key]["name"] for key in shot["cast"]],
                      cast_catalog={key: {field: catalog["cast"][key][field] for field in ("name", "look", "wardrobe")}
                                    for key in shot["cast"]},
                      prop_catalog={key: catalog["props"][key] for key in shot.get("prop_states", shot.get("props", {}))},
                      prop_states=prop_state_description(shot, "start") + " -> " + prop_state_description(shot, "end"))
        if shared_cut_placements:
            location = catalog["locations"][shot["location"]]
            review["cast_scope"] = {
                "acting_space": f"{location['name']}: {location['layout']}",
                "brief": plan["case"]["brief"],
                "acceptance": (
                    "Compare the planned cast against people in the acting space. Count a duplicate of a named actor "
                    "or an extra person in this space as a blocker. Incidental distant people outside this physical "
                    "space, visible through a window or open doorway, may be part of its surroundings. They are a "
                    "blocker if they enter the acting space, interact with the cast, look like an extra copy of any "
                    "actor, create an inconsistent cut, or the brief bars them."
                ),
            }
        layout_reference = staging / f"shot-{shot['number']}.png"
        refs = [(layout_reference, "the authored layout and person count")]
        if previous is not None and prior_shot is not None:
            refs.append((previous, "the preceding accepted take's actual closing frame"))
            review["preceding_shot"] = {"same_location": prior_shot["location"] == shot["location"],
                                        "ending": prior_shot["end_state"], "cut_reason": shot.get("cut_reason")}
        baseline = correction
        variant_seed = seed if cut_revision is None else (seed + int(cut_revision[:8], 16)) % 2**32
        repair_opening = []
        repair_ending = [correction] if require_ending else []
        for index in range(1, 4 + retries):
            take = directory / f"{prefix}-{index:02}"
            has_frozen_motion = (take / "input.json").is_file()
            has_saved_opening = (take / "opening/storyboard.png").is_file()
            if repair_opening and shot["transition"] != "match" and (not has_frozen_motion or has_saved_opening):
                report("reference", shot.get("scene"))
                repair = take / "opening"
                repaired = repair / "storyboard.png"
                if not repaired.is_file():
                    locked_cards = [*[(single_view(cast_images[key]), f"the design of {catalog['cast'][key]['name']}")
                                      for key, instance in layout["cast"].items() if instance is not None and key in cast_images],
                                    *[(single_view(prop_images[key]), f"the design of {catalog['props'][key]['name']}")
                                      for key, instance in layout["props"].items() if instance is not None and key in prop_images]]
                    repair_refs = [(layout_reference, "the authored camera and positions"),
                                   (scene_images[shot["location"]], "the set geometry and lighting"), *locked_cards[:7]]
                    repair_prompt = reference_caption(
                        f"A single finished opening frame. {visual_context(plan, shot)} {shot['framing']} "
                        f"Before the action: {shot['start_state']}. {' '.join(repair_opening)} {continuity}",
                        repair_refs, "Keep the authorized inventory, staging, identity and physical prop state.",
                        structured=True,
                    )
                    opening_seed = (variant_seed + index * 8971) % 2**32
                    preview = sample(repair / "preview", 4, repair_prompt, opening_seed,
                                     anchors=repair_refs, device=device)
                    context = {"framing": shot["framing"], "opening": shot["start_state"], "action": shot["action"],
                               "visible_people": visible, "props": prop_state_description(shot, "start")}
                    if shared_cut_placements:
                        context["allow_detail_crop"] = shot["camera"] == "detail"
                        context["projected_screen_centers"] = {
                            names[key]: point for key, point in screen_positions.get(str(shot["number"]), {}).items()
                            if point is not None
                        }
                    opening_from_preview(repair, preview, repair_prompt, opening_seed, repair_refs, context, device)
                active_opening = repaired
            ending = None
            end_positions = closing_screen_positions.get(str(shot["number"]), {})
            if repair_ending and not has_frozen_motion:
                work = take / "ending"
                ending = work / "storyboard.png"
                if not ending.is_file():
                    end_refs = [(active_opening, "keep the existing camera, location, characters and props"),
                                *[(single_view(cast_images[key]), f"the established look of {names[key]}")
                                  for key in layout["cast"] if key in cast_images],
                                *[(single_view(prop_images[key]), f"the physical design of {names[key]}")
                                  for key in layout["props"] if key in prop_images]][:9]
                    end_state = f"{shot['end_state']}. {prop_state_description(shot, 'end')}"
                    planned_people = [names[key] for key in layout["cast"]]
                    framing = shot["framing"]
                    if len(planned_people) == 1:
                        end_state = offscreen_eyelines(end_state, planned_people[0], catalog["cast"])
                        framing = offscreen_eyelines(framing, planned_people[0], catalog["cast"])
                        end_state += f" Frame {planned_people[0]} alone in an unobstructed solo composition."
                    ending_caption = reference_caption(
                        f"A static final frame after the action. {framing} {end_state} "
                        f"{ending_requirements(shot)} {' '.join(repair_ending)} "
                        "Keep the fixed set geometry, appearance and screen direction.",
                        end_refs, "Show the planned final state while retaining the existing set and subject identity.",
                        structured=True)
                    ending_seed = (variant_seed + index * 37861) % 2**32
                    preview = sample(work / "preview", 4, ending_caption, ending_seed, anchors=end_refs, device=device)
                    context = {"framing": framing, "opening": end_state, "frame_role": "ending",
                               "visible_people": planned_people, "allow_missing_people": not bool(end_positions),
                               "allow_detail_crop": shot["camera"] == "detail"}
                    if end_positions:
                        context["visible_people"] = [names[key] for key in layout["cast"] if key in end_positions]
                        context["projected_screen_centers"] = {names[key]: point for key, point in end_positions.items()
                                                               if point is not None}
                    opening_from_preview(work, preview, ending_caption, ending_seed, end_refs, context, device)
            elif (take / "ending/storyboard.png").is_file():
                ending = take / "ending/storyboard.png"
            anchors = [(active_opening, "the approved first frame, including the cast count and positions"), *attachments]
            added = continuity + (" Address these frame-level findings: " + correction if correction else "")
            report("motion", shot.get("scene"))
            if has_frozen_motion:
                frozen = read(take / "input.json")
                if frozen["seconds"] != shot["seconds"] or frozen["height"] != request["height"]:
                    raise ValueError("The frozen take differs from the requested duration or resolution")
                stills = [take / item["name"] for item in frozen["references"] if item["kind"] == "image"]
                if any(not (take / item["name"]).is_file() for item in frozen["references"]):
                    raise ValueError("A frozen take reference is missing")
                clip = render_sample(take, device, voices)
                candidates = [(stills[0], "the first frame used to condition this take"), *attachments]
                if frozen["mode"] == "fl2v":
                    candidates.append((stills[1], "the last frame used to condition this take"))
            elif ending is not None and not voices:
                visual, remainder = caption.split("\n\n", 1)
                clip = sample(take, shot["seconds"], f"{visual} {added}\n\n{remainder}",
                              (variant_seed + (index - 1) * 18181) % 2**32, image=active_opening, ending=ending,
                              device=device, preserve_opening_pixels=shared_cut_placements)
                candidates = [*anchors, (ending, "the approved closing frame")]
            elif attachments or voices:
                if ending is not None:
                    anchors = [anchors[0], (ending, "the required framing and physical state in the last frame"), *anchors[1:]]
                    added += " Carry the action continuously from Picture 1 to the final state shown in Picture 2."
                prompt = prop_motion_caption(caption, anchors, continuity=added, voices=voices,
                                             preserve_inventory=shared_cut_placements)
                clip = sample(take, shot["seconds"], prompt, (variant_seed + (index - 1) * 18181) % 2**32,
                              anchors=anchors, pin_opening=True, device=device, voices=voices,
                              preserve_opening_pixels=shared_cut_placements)
                candidates = anchors
            else:
                visual, remainder = caption.split("\n\n", 1)
                clip = sample(take, shot["seconds"], f"{visual} {added}\n\n{remainder}",
                              (variant_seed + (index - 1) * 18181) % 2**32, image=active_opening, device=device,
                              preserve_opening_pixels=shared_cut_placements)
                candidates = anchors
            report("take_review", shot.get("scene"))
            ending_review = None
            if shot.get("prop_states"):
                ending_review = audit_prop_ending(store, state["owner"], directory, clip, shot,
                    f"{shot['end_state']}. {prop_state_description(shot, 'end')}", ffmpeg, defer=defer)
            if ending_review is not None and not ending_review["approved"]:
                issue = f"Show the required final state. {ending_review['evidence']}"
                too_tight = re.search(r"not visible|not shown|off[- ]screen|out of (?:the )?frame|cropped|看不见|未入镜",
                                      ending_review["evidence"], re.I)
                if too_tight:
                    issue += " Frame the assigned cast and the tracked object together for the entire planned action."
                decision = {"approved": False, "issues": [{"kind": "prop", "seconds": 0 if too_tight else shot["seconds"] - 1 / 24,
                                                            "correction": issue}]}
            else:
                decision = take_decision(store, state["owner"], root, take, clip, review, ffmpeg,
                                         [*candidates, *refs], defer=defer)
                if ending_review is not None:
                    decision["ending_review"] = ending_review
            if decision["approved"]:
                promote_take(directory, take, decision,
                             opening=active_opening if not os.path.samefile(active_opening, reference) else None)
                return directory / "video.mp4"
            repair_opening = opening_corrections(decision)
            repair_ending = [issue["correction"] for issue in decision["issues"]
                             if issue["kind"] in ("prop", "action")]
            correction = " ".join([baseline, *(issue["correction"] for issue in decision["issues"])]).strip()
        raise ValueError(f"Shot {shot['number']} still has visible issues after the reviewed takes")

    def omni_take(directory, shot, reference, previous, previous_shot, caption, seed, device, *,
                  correction="", cut_revision=None):
        from .take_review import inherited_handoff_corrections, opening_corrections, promote_take, take_decision

        catalog = plan["story"]
        visible_cast = master_cast.get(shot["number"], shot["cast"])
        names = [catalog["cast"][key]["name"] for key in visible_cast]
        match = previous is not None and linked_opening(plan, shot, previous_shot)
        same_scene = match if continuous else previous is not None and previous_shot["location"] == shot["location"]
        consistent_props = continuity_prop_cards(shot, previous_shot if same_scene else None)
        props = [(consistent_props[key], f"the fixed shape and finish of {catalog['props'][key]['name']}")
                 for key in shot.get("prop_states", shot["props"]) if key in consistent_props]
        cards = storyboard_references(plan, shot, scene_images, cast_images,
                                      previous if same_scene else None, prop_images=consistent_props,
                                      prioritize_assets=True)
        context = {"framing": shot["framing"], "opening": asset_names(plan, shot["start_state"]),
                   "visible_people": names, "action": asset_names(plan, shot["action"]),
                   "props": asset_names(plan, prop_state_description(shot, "start")),
                   "allow_detail_crop": shot["camera"] == "detail",
                   "require_full_heads": bool(names) and shot["camera"] != "detail"}
        review = {key: shot[key] for key in ("number", "seconds", "action", "start_state", "end_state",
                                            "motion", "transition", "framing", "dialogue") if key in shot}
        review.update(cast=names, prop_states=prop_state_description(shot, "start") + " -> "
                      + prop_state_description(shot, "end"),
                      cast_scope={"acting_space": catalog["locations"][shot["location"]]["layout"]})
        if same_scene:
            review["preceding_shot"] = {"ending": previous_shot["end_state"], "framing": previous_shot["framing"],
                                        "cut_reason": shot["cut_reason"]}
        if continuous:
            review["master_view"] = match or bool(master_coverage(plan, shot))
            if match and shot["camera"] in {"reaction", "detail"}:
                review["editorial_framing"] = {key: shot[key] for key in ("camera", "framing", "cut_reason")}
            if match:
                review["start_state"] = previous_shot["end_state"]
                context["opening"] = asset_names(plan, previous_shot["end_state"])
                review["framing"] = ("The exact master viewpoint of the preceding closing image. "
                                     "Preserve its screen geography and camera height.")
            if shot["number"] < len(plan["shots"]):
                following = plan["shots"][shot["number"]]
                if linked_opening(plan, following, shot):
                    review["following_action"] = {
                        "start": asset_names(plan, shot["end_state"]),
                        "first_motion": asset_names(plan, following["motion"][0]["description"]),
                        "action": asset_names(plan, following["action"]),
                    }
        continuity = (
            f"Keep the planned cast in this take: {', '.join(names) or 'empty set'}. "
            "Each cast member is one physical person; show only the scripted entrances and exits. "
            "Every visible hand belongs to its actor. Preserve screen direction and carry each tracked object "
            "in its scripted physical state. Keep natural hair and skin edges, local contrast, and motion blur."
        )
        prefix = "take" if cut_revision is None else f"retake-{cut_revision[:16]}"
        original_opening = directory / f"{prefix}-opening.png"
        if not original_opening.is_file():
            os.link(previous if match else reference, original_opening)
        opening = original_opening
        baseline = correction
        opening_notes = correction
        rejected = []
        for index in range(1, 3 + retries):
            take = directory / f"{prefix}-{index}"
            take.mkdir(mode=0o700, exist_ok=True)
            if opening_notes and not match:
                opening = take / "storyboard.png"
                if not opening.is_file():
                    anchors = [(original_opening, "the established shot composition and lighting"), *cards][:9]
                    prompt = reference_caption(
                        f"A single cinematic opening frame. {visual_context(plan, shot)} {context['framing']} "
                        f"{context['opening']} {context['props']} Show the instant before {context['action']}. "
                        f"Apply the visual review correction: {opening_notes} {continuity}",
                        anchors, "Keep the established style, set and identity while applying the correction.",
                        structured=True)
                    still = sample(take / "still", 4, prompt, (seed + index * 17471) % 2**32, anchors=anchors,
                                   device=device)
                    opening_from_preview(take, still, prompt, seed, anchors, context, device)
            conditioning = opening
            saved = take / "input.json"
            if saved.is_file() and (take / "conditioning-opening.json").is_file():
                prepared = take / "conditioning-opening.png"
                receipt = read(take / "conditioning-opening.json")
                if receipt.get("applied") and prepared.is_file():
                    if media_hash(prepared) != receipt.get("prepared_sha256"):
                        raise ValueError("The frozen set conditioning frame changed")
                    conditioning = prepared
            elif continuous and match and set_detector and not saved.is_file():
                conditioning = master_conditioning(plan["shots"], shot, root, opening, take / "conditioning-opening",
                                                   set_detector, rendering["python"], len(master_cast[previous_shot["number"]]))
            report("motion", shot.get("scene"))
            variant = (seed + (index - 1) * 18181 + (int(cut_revision[:8], 16) if cut_revision else 0)) % 2**32
            direction = continuity + (" Reviewer correction: " + correction if correction else "")
            entrances = []
            if continuous and match:
                prior_cast = master_cast[previous_shot["number"]]
                entrances = [
                    (cast_images[key], f"the appearance and clothes of {catalog['cast'][key]['name']} when entering")
                    for key in shot["cast"] if key not in prior_cast and key in cast_images
                ]
                direction += (" Continue the physical action from the supplied last frame. Keep every door, window, "
                              "furniture edge, actor and prop at its established place on screen until moved by the action. "
                              "Start the next action at the current positions and preserve changes completed in the preceding shot. "
                              "Keep each existing person visible in the master view until the script shows an exit or occlusion.")
            if entrances or props and not match:
                anchors = [(conditioning, "the shot opening"), *props[:8]]
                if entrances:
                    anchors = [(conditioning, "the preceding last composition and fixed master viewpoint"), *entrances[:8]]
                prompt = prop_motion_caption(caption, anchors, continuity=direction)
                if saved.is_file():
                    prompt = read(saved)["prompt"]
                clip = sample(take, shot["seconds"], prompt, variant, anchors=anchors, device=device,
                              pin_opening=continuous or shot["camera"] != "detail",
                              preserve_opening_pixels=bool(continuous))
            else:
                visual, audio = caption.split("\n\n", 1)
                prompt = f"{visual} {direction}\n\n{audio}"
                if continuous:
                    prompt = ("For the target video, at 0.00 seconds into the target video, "
                              "<Picture 1> (from [Shot 1]) is fully referenced.\n\n" + prompt)
                if saved.is_file():
                    prompt = read(saved)["prompt"]
                clip = sample(take, shot["seconds"], prompt, variant, conditioning,
                              device=device, preserve_opening_pixels=conditioning != opening)
            report("take_review", shot.get("scene"))
            decision = take_decision(store, state["owner"], root, take, clip, review, ffmpeg,
                                     [(conditioning, "the conditioning opening frame"), *cards], defer=defer,
                                     geometry_python=rendering["python"])
            if decision["approved"]:
                promote_take(directory, take, decision, opening=opening, revision=cut_revision)
                return directory / "video.mp4"
            rejected.append((take, decision, opening))
            if match and continuous and inherited_handoff_corrections(decision):
                # An inherited opening is fixed until the preceding take changes.
                break
            repairs = {}
            for issue in sorted(decision["issues"], key=lambda item: item["seconds"]):
                repairs.setdefault(issue["correction"], f"At {issue['seconds']:.2f}s: {issue['correction']}")
            correction = " ".join(filter(None, (baseline, *repairs.values())))
            opening_notes = " ".join(opening_corrections(decision))
        if cut_revision is not None and (directory / "adopted-take.json").is_file():
            # Keep the prior edit available when the replacement has more documented issues.
            adopted = read(directory / "adopted-take.json")
            old = read(directory / adopted["take"] / "shot-review-cast-scope.json")
            if not match:
                rejected.insert(0, (directory / adopted["take"], old, reference))
        # Complete a draft for sequence review even when every candidate has recorded findings.
        take, decision, opening = min(rejected, key=lambda item: len({
            (issue["kind"], issue["correction"]) for issue in item[1]["issues"]
        }))
        promote_take(directory, take, decision, opening=opening, revision=cut_revision, allow_draft=True)
        return directory / "video.mp4"

    def closing_frame(directory, clip, shot):
        target = directory / "closing.png"
        if not omni_review:
            if not target.is_file():
                if "story" in plan:
                    extract_last_frame(ffmpeg, clip, target, shot["seconds"])
                else:
                    extract_still(ffmpeg, clip, target, shot["seconds"], ending=True)
            return target
        signature = directory / "closing-source.json"
        digest = media_hash(clip)
        if not target.is_file() or not signature.is_file() or read(signature)["sha256"] != digest:
            extract_last_frame(ffmpeg, clip, target, shot["seconds"])
            write(signature, {"sha256": digest})
        return target

    def render_batch(shots, device):
        previous = previous_shot = None
        batch_style = style_image
        detail_images = set()
        completed = []
        for shot in shots:
            number = shot["number"]
            if asset_hashes is not None and not production_direction:
                report("assets", shot["scene"])
                for key in shot["cast"]:
                    if key not in cast_images:
                        cast_images[key] = load_asset("character", key)
                if shot["location"] not in scene_images:
                    scene_images[shot["location"]] = load_asset("location", shot["location"])
                for key in shot.get("prop_states", {}):
                    if key in prop_reference_ids and key not in prop_images:
                        prop_images[key] = load_asset("prop", key)
                if batch_style is None:
                    batch_style = next(iter(cast_images.values()), scene_images[shot["location"]])
            directory = root / f"shot{number:02d}"
            directory.mkdir(mode=0o700, exist_ok=True)
            seed = (request["seed"] + number - 1) % 2**32
            caption = shot_caption(plan, shot, numbering, production_direction=production_direction)
            direction = request.get("retake_direction", "").strip() if number == request.get("retake_shot") else ""
            if direction:
                description, remainder = caption.split("\n\n", 1)
                caption = f"{description} Direct this retake with the following correction: {direction}\n\n{remainder}"
            reference = directory / "storyboard.png" if method != "direct" else None
            ending = root / "retake-ending.jpg" if request.get("retake_ending") and number == request.get("retake_shot") else None
            if ending is not None and (original is None or reference is None or not ending.is_file()):
                raise ValueError("A keyframe retake requires a frozen opening storyboard and ending image")
            adoption = directory / "adopted-take.json"
            locked = "story" in plan
            same_scene = bool(locked and previous_shot and previous_shot["location"] == shot["location"])
            opening_source = "none" if reference is None else "storyboard"
            if original is not None and number not in redo:
                old = original / directory.name / "video.mp4"
                if media_hash(old) != receipt["shots"][number - 1]["sha256"]:
                    raise ValueError("A reused shot differs from its delivery receipt")
                clip = directory / "video.mp4"
                if not clip.exists():
                    os.link(old, clip)
                old_image = old.with_name("storyboard.png")
                if old_image.is_file() and not (directory / old_image.name).exists():
                    os.link(old_image, directory / old_image.name)
                opening_source = receipt["shots"][number - 1].get("opening_source", opening_source)
            else:
                match = bool(locked and previous is not None and linked_opening(plan, shot, previous_shot))
                if match and reference is not None:
                    opening_source = "previous_closing_frame"
                if ending is not None and not match:
                    frozen_opening = original / directory.name / "storyboard.png"
                    if not frozen_opening.is_file():
                        raise ValueError("The original shot has no opening storyboard")
                    if not reference.is_file():
                        shutil.copyfile(frozen_opening, reference)
                    elif media_hash(reference) != media_hash(frozen_opening):
                        raise ValueError("The original shot opening changed during a keyframe retake")
                    opening_source = "original_storyboard"
                if reference is not None and not reference.is_file():
                    visual = visual_context(plan, shot) if locked else f"{plan['identity']} {plan['room']}"
                    report("reference", shot.get("scene"))
                    opening_props = prop_state_description(shot, "start")
                    space_for_action = (
                        f"Compose the full area required for this upcoming action: {shot['action']}. "
                        "Keep the necessary hands, feet, objects or visible destination in frame. Show the instant before it starts. "
                        if plan.get("stage_opening_for_action") else ""
                    )
                    if production_direction:
                        space_for_action += ("Use a readable natural starting pose with clear contact points, "
                                             "consistent screen direction and the exact prop silhouette. ")
                    if omni_review:
                        people = [plan["story"]["cast"][key]["name"] for key in shot["cast"]]
                        space_for_action += (
                            f"Only {', '.join(people) if people else 'the empty set'} is in this shot. "
                            "Use the previous shot for physical continuity. Keep offscreen people outside this crop. "
                        )
                        if people and shot["camera"] != "detail":
                            space_for_action += (
                                "Frame each actor's entire head with headroom, the acting hands and the story prop "
                                "in the same image. Leave enough room for the full action to stay in this composition. "
                            )
                    required_coverage = master_coverage(plan, shot) if continuous and not match else []
                    if required_coverage:
                        actions = " ".join(required_coverage)
                        space_for_action += (
                            "This image establishes a single master view. Frame widely enough to keep the doors, "
                            "walkable paths and destinations used by the upcoming actions inside the image. "
                            f"Reserve empty space for these later actions: {actions} "
                            "The establishing frame shows only the opening cast and physical state. "
                        )
                    image_prompt = (f"Clean cinematic storyboard still, {visual} "
                                    f"{shot['framing']} Show the opening state: {shot['start_state']}. "
                                    f"{opening_props + ' ' if opening_props else ''}"
                                    f"{space_for_action}"
                                    "A single stable composition, no intentional motion, no lettering.")
                    if shared_cut_placements:
                        image_prompt += " Keep natural local contrast and clean, unaccentuated subject edges."
                    if direction:
                        image_prompt += f" Correct the following visible problem in the opening still where applicable: {direction}"
                    if locked:
                        image_prompt = asset_names(plan, image_prompt)
                    anchors = []
                    if locked and not match:
                        source = previous if same_scene and not shared_cut_placements and not continuous else None
                        if omni_review:
                            prop_cards = continuity_prop_cards(shot, previous_shot if source is not None else None)
                        elif production_direction:
                            prop_cards = prop_images
                        else:
                            prop_cards = prop_cards_for_cut(shot, previous_shot if source is not None else None, prop_images)
                        style_reference = scene_images.get(shot["location"]) if production_direction else batch_style
                        opening_cast = cast_images
                        if staged:
                            layout = plan["stage3d"]["shots"][str(number)]
                            opening_cast = {key: card for key, card in cast_images.items()
                                            if layout["cast"].get(key) is not None}
                            prop_cards = {key: card for key, card in prop_cards.items()
                                          if layout["props"].get(key) is not None}
                            if shared_cut_placements:
                                opening_cast = {key: single_view(card) for key, card in opening_cast.items()}
                                prop_cards = {key: single_view(card) for key, card in prop_cards.items()}
                        anchors = storyboard_references(plan, shot, scene_images, opening_cast, source,
                                                        style_reference, prop_cards, prioritize_assets=check_assets)
                        if same_scene and shot.get("prop_states") and not prop_cards:
                            anchors.sort(key=lambda pair: pair[0] != previous)
                    if staged and not match:
                        anchors = [(staging / f"shot-{number}.png", "the camera geometry, actor count and object positions"),
                                   *anchors[:8]]
                        layout = plan["stage3d"]["shots"][str(number)]
                        visible = [plan["story"]["cast"][key]["name"] for key, actor in layout["cast"].items()
                                   if actor is not None]
                        names = {key: value["name"] for group in ("cast", "props")
                                 for key, value in plan["story"][group].items()}
                        positions = {names[key]: point for key, point in screen_positions.get(str(number), {}).items()
                                     if point is not None}
                        marks = ", ".join(f"{name} at {x:.0%} across and {y:.0%} down the screen"
                                          for name, (x, y) in positions.items())
                        image_prompt += (f" The only people in frame are: {', '.join(visible) if visible else 'none'}. "
                                         "Use the gray 3D layout for camera and composition. Apply the reference "
                                         "appearance and look; never show proxy geometry or turnaround panels.")
                        if marks:
                            image_prompt += f" Match the authored screen positions: {marks}."
                    if match:
                        shutil.copyfile(previous, reference)
                    elif provider:
                        pending = directory / ".storyboard.png"
                        write(directory / "image-request.json", {"prompt": image_prompt, "seed": seed,
                                                                "previous_frame": str(previous) if previous and
                                                                (not locked or same_scene) else None,
                                                                "references": [{"image": str(path), "role": role}
                                                                               for path, role in anchors]})
                        subprocess.run([*provider, str(directory / "image-request.json"), str(pending)],
                                       check=True, timeout=600)
                        from PIL import Image, ImageStat

                        with Image.open(pending) as image:
                            gray = image.convert("L")
                            gray.thumbnail((256, 256))
                            if min(gray.size) < 32 or ImageStat.Stat(gray).stddev[0] <= 5:
                                raise ValueError("The image provider returned a blank storyboard frame")
                        pending.replace(reference)
                    else:
                        if locked:
                            if anchors:
                                image_prompt = reference_caption(image_prompt, anchors,
                                    "Keep the established visual medium and stylization. Follow the target shot's framing "
                                    "and opening pose. Use each image only for the roles assigned above.",
                                    structured=production_direction)
                            if continuous and (saved := directory / "still" / "input.json").is_file():
                                image_prompt = read(saved)["prompt"]
                            preview = sample(directory / "still", 4, image_prompt, seed, anchors=anchors, device=device)
                        else:
                            preview = sample(directory / "still", 4, image_prompt, seed, previous, device=device)
                        context = {"framing": shot["framing"], "opening": shot["start_state"], "action": shot["action"],
                                   "visual_context": visual, "props": opening_props}
                        if omni_review:
                            context.update(visible_people=people, allow_detail_crop=shot["camera"] == "detail",
                                           require_full_heads=bool(people) and shot["camera"] != "detail")
                        if required_coverage:
                            context.update(master_coverage=required_coverage, allow_detail_crop=False,
                                           require_full_heads=bool(people))
                        if staged:
                            context["visible_people"] = visible
                            if shared_cut_placements and shot["camera"] == "detail":
                                context["allow_detail_crop"] = True
                            if positions:
                                context["projected_screen_centers"] = positions
                        if handoff := shot.get("handoff"):
                            context["opening_owner"] = plan["story"]["cast"][handoff["giver"]]["name"]
                        opening_from_preview(directory, preview, image_prompt, seed, anchors, context, device)
                report("motion", shot.get("scene"))
                if staged and ending is not None:
                    raise ValueError("A hand-selected ending cannot bypass the 3D shot approval loop")
                if adoption.is_file():
                    clip = directory / "video.mp4"
                    taken = read(adoption)
                    if (read(directory / "metrics.json")["frames"] != shot["seconds"] * 24
                            or media_hash(clip) != taken["sha256"]):
                        raise ValueError("The adopted take differs from its recorded frames or checksum")
                    if taken.get("opening_sha256") and media_hash(reference) != taken["opening_sha256"]:
                        raise ValueError("The adopted take differs from its reviewed opening")
                    opening_source = "adopted_take"
                    if staged and shot.get("prop_states") and not taken.get("validated_ending_review"):
                        from .take_review import audit_prop_ending

                        verdict = audit_prop_ending(store, state["owner"], directory, clip, shot,
                            f"{shot['end_state']}. {prop_state_description(shot, 'end')}", ffmpeg, defer=defer)
                        if verdict["approved"]:
                            write(adoption, {**taken, "validated_ending_review": verdict["job_id"]})
                        else:
                            direction = f"Restore the specified final state. The failed take showed: {verdict['evidence']}"
                            clip = staged_take(directory, shot, reference, previous, previous_shot, caption, seed,
                                               device, correction=direction, cut_revision=taken["sha256"],
                                               require_ending=True)
                            extract_last_frame(ffmpeg, clip, directory / "closing.png", shot["seconds"])
                            opening_source = "reviewed_3d_retake"
                elif staged and ending is None:
                    clip = staged_take(directory, shot, reference, previous, previous_shot, caption, seed, device)
                    opening_source = "reviewed_3d_take"
                elif omni_review and ending is None:
                    clip = omni_take(directory, shot, reference, previous, previous_shot, caption, seed, device)
                    opening_source = "reviewed_omni_take"
                else:
                    objects = []
                    for key in shot.get("prop_states", shot.get("props", {})):
                        if key in prop_images:
                            prop = plan["story"]["props"][key]
                            role = (f"the unchanged design of {prop['name']}. {prop['look']}" if version >= 4 else
                                    f"the exact geometry, material and distinctive details of {prop['name']}")
                            objects.append((prop_images[key], role))
                    if version >= 3 and reference is not None and ending is None and shot["transition"] != "match" and objects:
                        anchors = [(reference, "the approved opening"), *objects[:8]]
                        prompt = prop_motion_caption(caption, anchors, preserve_geometry=version >= 4)
                        clip = sample(directory, shot["seconds"], prompt, seed,
                                      anchors=anchors, device=device, pin_opening=version >= 4 and shot["camera"] != "detail")
                    else:
                        clip = sample(directory, shot["seconds"], caption, seed, reference, ending=ending, device=device)
            if asset_hashes is None and locked and reference is not None and reference.is_file():
                if batch_style is None:
                    batch_style = reference
                if shot["camera"] == "detail":
                    detail_images.add(reference)
                for catalog, keys in ((scene_images, (shot["location"],)), (cast_images, shot["cast"])):
                    for key in keys:
                        old = catalog.setdefault(key, reference)
                        if old in detail_images and reference not in detail_images:
                            catalog[key] = reference
            previous = closing_frame(directory, clip, shot) if method != "direct" else None
            previous_shot = shot
            completed.append({"number": number, "sha256": media_hash(clip), "opening_source": opening_source})
            if adoption.is_file():
                taken = read(adoption)
                completed[-1]["adopted_take"] = {key: taken[key] for key in
                                                   ("sha256", "status", "evidence", "review_job", "take", "opening_sha256", "coverage")
                                                   if key in taken}
            elif original is not None and number not in redo and "adopted_take" in receipt["shots"][number - 1]:
                completed[-1]["adopted_take"] = receipt["shots"][number - 1]["adopted_take"]
            if (directory / "opening-review.json").is_file():
                completed[-1]["opening_review"] = read(directory / "opening-review.json")
            elif original is not None and number not in redo and "opening_review" in receipt["shots"][number - 1]:
                completed[-1]["opening_review"] = receipt["shots"][number - 1]["opening_review"]
            if ending is not None:
                completed[-1]["ending_reference_sha256"] = media_hash(ending)
            elif original is not None and number not in redo:
                old_ending = receipt["shots"][number - 1].get("ending_reference_sha256")
                if old_ending is not None:
                    completed[-1]["ending_reference_sha256"] = old_ending
            report("motion", shot.get("scene"), finished=True)
        return completed

    completed = render_runs(runs, devices, render_batch)
    write(root / "progress.json", {"step": total, "steps": total, "phase": "assembly"})
    finish_production(settings, root, request, plan, completed, asset_hashes, voices=voice_paths, cfg_path=cfg)
    if omni_review:
        from .take_review import review_cut

        for revision in range(3):
            write(root / "progress.json", {"step": total, "steps": total, "phase": "cut_review"})
            journal = root / f"omni-cut-pair-review-{revision}.json"
            if journal.is_file():
                verdict = read(journal)
            else:
                verdict = review_cut(store, state["owner"], root, plan, defer=defer, allow_unverified=True)
                verdict["changes"] = {str(number): notes for number, notes in verdict["changes"].items()}
                write(journal, verdict)
            if verdict.get("status") == "unverified":
                write(root / "draft-cut-review.json", verdict)
                break
            if not verdict["changes"]:
                write(root / "accepted-cut-review.json", verdict)
                break
            if revision == 2:
                write(root / "draft-cut-review.json", verdict)
                break
            revision_key = hashlib.sha256(f"{verdict['sha256']}:{revision}".encode()).hexdigest()
            changes = {int(key): list(notes) for key, notes in verdict["changes"].items()}
            for index, shot in enumerate(plan["shots"]):
                number = shot["number"]
                previous_shot = plan["shots"][index - 1] if index else None
                if linked_opening(plan, shot, previous_shot) and number - 1 in changes:
                    changes.setdefault(number, []).append("Continue directly from the replaced preceding shot.")
                if number not in changes:
                    continue
                directory = root / f"shot{number:02d}"
                adoption = directory / "adopted-take.json"
                previous = root / f"shot{number - 1:02d}" / "closing.png" if index else None
                if not adoption.is_file() or read(adoption).get("revision") != revision_key:
                    seed = (request["seed"] + index) % 2**32
                    caption = shot_caption(plan, shot, numbering, production_direction=True)
                    clip = omni_take(directory, shot, directory / "storyboard.png", previous, previous_shot,
                                     caption, seed, None, correction=" ".join(changes[number]),
                                     cut_revision=revision_key)
                else:
                    clip = directory / "video.mp4"
                closing_frame(directory, clip, shot)
                completed[index].update(sha256=media_hash(clip), opening_source="reviewed_omni_retake",
                                        adopted_take=read(adoption))
            finish_production(settings, root, request, plan, completed, asset_hashes, voices=voice_paths, cfg_path=cfg)
    if staged:
        from .take_review import review_cut

        for revision in range(3):
            write(root / "progress.json", {"step": total, "steps": total, "phase": "cut_review"})
            verdict = review_cut(store, state["owner"], root, plan, defer=defer)
            if not verdict["changes"]:
                write(root / "accepted-cut-review.json", verdict)
                break
            if revision == 2:
                raise ValueError("The assembled cut still has significant issues requiring further reviewed takes")
            changes = verdict["changes"]
            for shot in plan["shots"]:
                number = shot["number"]
                previous_shot = plan["shots"][number - 2] if number > 1 else None
                if number not in changes and not (shot["transition"] == "match" and number - 1 in changes):
                    continue
                if number not in changes:
                    changes[number] = ["Continue directly from the new previous shot without a jump in action."]
                directory = root / f"shot{number:02d}"
                previous = root / f"shot{number - 1:02d}" / "closing.png" if number > 1 else None
                reference = directory / "storyboard.png"
                if shot["transition"] == "match" and previous is not None:
                    with TemporaryDirectory(dir=directory, prefix=".match-") as temp:
                        pending = Path(temp) / reference.name
                        shutil.copyfile(previous, pending)
                        pending.replace(reference)
                seed = (request["seed"] + number - 1) % 2**32
                caption = shot_caption(plan, shot, numbering, production_direction=True)
                clip = staged_take(directory, shot, reference, previous, previous_shot, caption, seed, None,
                                   correction=" ".join(changes[number]), cut_revision=verdict["sha256"])
                extract_last_frame(ffmpeg, clip, directory / "closing.png", shot["seconds"])
                completed[number - 1].update(sha256=media_hash(clip), opening_source="reviewed_3d_retake",
                                             adopted_take=read(directory / "adopted-take.json"))
            finish_production(settings, root, request, plan, completed, asset_hashes, voices=voice_paths, cfg_path=cfg)
