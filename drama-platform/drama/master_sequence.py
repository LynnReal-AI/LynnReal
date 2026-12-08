"""Build one continuous model take from neighboring editorial beats."""

import re

from .creation import asset_names, linked_opening, prop_motion_caption, prop_state_description
from .dialogue import (SPOKEN_AUDIO_DIRECTION, dialogue_visual_text, environmental_sound, remove_repeated_spoken_words,
                       speaker_ids, spoken_cues)
from .stage3d import json_object


def carries_prop_action(before, after):
    """Detect an ongoing prop action that crosses an editorial cut."""
    incoming = after.get("prop_states", {})
    for key, outgoing in before.get("prop_states", {}).items():
        arriving = incoming.get(key)
        if arriving and outgoing["end"] == arriving["start"] and (
                outgoing["start"] != outgoing["end"] or arriving["start"] != arriving["end"]):
            return True
    return False


def cut_continuity(plan, before, after):
    """Rate how much movement or prop continuity would cross a take boundary."""
    if not linked_opening(plan, after, before):
        return None
    if after["transition"] == "match":
        return 6
    prior, following = before.get("scene_blocking"), after.get("scene_blocking")
    if (prior and following and after["transition"] == "cut"
            and (before["camera"] != after["camera"] or prior["full_view"] != following["full_view"])):
        # Generate the new viewpoint from its own checked opening.
        return None
    incoming = after.get("prop_states", {})
    continuing_cast = set(before.get("cast", ())) & set(after.get("cast", ()))
    weight = 0
    for key, outgoing in before.get("prop_states", {}).items():
        arriving = incoming.get(key)
        if not arriving or outgoing["end"] != arriving["start"]:
            continue
        changes = int(outgoing["start"] != outgoing["end"]) + int(arriving["start"] != arriving["end"])
        if changes:
            # Preserve a boundary that falls between two stages of the same manipulation first.
            weight += 2 * changes
        elif outgoing["end"].get("owner") in continuing_cast:
            weight += 1
    return weight or None


def performance_groups(plan, *, separate_wide_returns=False):
    """Place native take boundaries between physical actions where the duration allows."""
    shots = plan["shots"]
    # Index each boundary by the shot on its left. None denotes a required split.
    continuity = [
        None if (separate_wide_returns and left["camera"] in {"detail", "reaction"}
                 and right["transition"] == "cut" and right["camera"] == "wide" and right.get("reuse_wide_camera"))
        else cut_continuity(plan, left, right)
        for left, right in zip(shots, shots[1:])
    ]
    continuity.append(None)
    scores = [(0, 0)] * (len(shots) + 1)
    endpoints = [0] * len(shots)
    for start in range(len(shots) - 1, -1, -1):
        choices = []
        seconds = 0
        for end in range(start, min(start + 3, len(shots))):
            if end > start and continuity[end - 1] is None:
                break
            seconds += shots[end]["seconds"]
            if end > start and seconds > 15:
                break
            remaining_cost, remaining_takes = scores[end + 1]
            choices.append((remaining_cost + (continuity[end] or 0), remaining_takes + 1, -end))
        cost, count, chosen = min(choices)
        scores[start] = cost, count
        endpoints[start] = -chosen + 1
    groups = []
    start = 0
    while start < len(shots):
        end = endpoints[start]
        groups.append(shots[start:end])
        start = end
    return groups


def scene_take_groups(plan, *, separate_wide_returns=False, separate_inserts=False, separate_cuts=False,
                      keep_prop_actions=False, prefer_action_boundaries=False):
    """Keep a continuous action together within the sampler's native duration."""
    if prefer_action_boundaries:
        return performance_groups(plan, separate_wide_returns=separate_wide_returns)
    shots = plan["shots"]
    editorial_cuts = set()
    if separate_cuts:
        editorial_cuts = {shot["number"] for before, shot in zip(shots, shots[1:])
                          if shot["transition"] == "cut" and not (
                              keep_prop_actions and carries_prop_action(before, shot))}
    if separate_inserts:
        previous, wide, initial_insert = None, None, None
        for shot in shots:
            if not linked_opening(plan, shot, previous):
                wide, initial_insert = None, None
            if shot["camera"] in {"wide", "reverse"}:
                if wide is not None and initial_insert is not None and shot["transition"] == "cut":
                    editorial_cuts.update((initial_insert["number"], shot["number"]))
                wide = shot if shot["camera"] == "wide" else None
                initial_insert = None
            elif shot["camera"] in {"detail", "reaction"} and shot["transition"] == "cut":
                initial_insert = initial_insert or shot
            else:
                wide, initial_insert = None, None
            previous = shot
    groups = []
    for shot in shots:
        if not groups or not linked_opening(plan, shot, groups[-1][-1]):
            groups.append([shot])
        elif shot["number"] in editorial_cuts:
            groups.append([shot])
        elif (separate_wide_returns and shot["transition"] == "cut" and shot.get("camera") == "wide"
              and groups[-1][-1].get("camera") in ("detail", "reaction")
              and any(earlier.get("camera") == "wide" for earlier in groups[-1])):
            editorial_cuts.add(shot["number"])
            groups.append([shot])
        elif len(groups[-1]) == 3 or sum(beat["seconds"] for beat in groups[-1]) + shot["seconds"] > 15:
            groups.append([shot])
        else:
            groups[-1].append(shot)
    for first, next_group in zip(groups, groups[1:]):
        if (len(first) == 3 and len(next_group) == 1 and next_group[0]["number"] not in editorial_cuts
                and linked_opening(plan, next_group[0], first[-1])
                and first[-1]["seconds"] + next_group[0]["seconds"] <= 15):
            next_group.insert(0, first.pop())
    return groups


def cut_caption(plan, shots, references, *, inherited_opening=False, previous_view=False, scoped_references=False,
                timed_actions=False, keep_closing_camera_move=False, single_dialogue_cue=False,
                physical_support=False, camera_pictures=None, dialogue_audio=False, dialogue_start=0.):
    """Translate a directed sequence into an ordered audiovisual sampling prompt."""
    specification, _ = sequence_direction(plan, shots)
    story = plan["story"]
    speakers = speaker_ids(plan["shots"])
    timed_lines = [line for shot in plan["shots"] if isinstance(shot.get("dialogue"), list)
                   for line in shot["dialogue"]] if single_dialogue_cue else []
    camera_pictures = camera_pictures or {}
    cuts = {shot["number"] for shot in shots[1:] if shot["transition"] == "cut"}
    if camera_pictures.keys() - cuts or any(type(index) is not int or not 1 < index <= len(references)
                                           for index in camera_pictures.values()):
        raise ValueError("A camera picture must identify a later hard cut and an existing reference image")
    view_pictures = set(camera_pictures.values())

    def visual(description):
        return asset_names(plan, dialogue_visual_text(description, timed_lines))

    definitions = "\n".join(f"<Picture {number}> {role}." for number, (_, role) in enumerate(references, 1))
    bindings = ""
    summary_type = ""
    if scoped_references:
        definitions, retention = [], []
        subject = 0
        summary_type = "[reference generation] "
        for number, (_, role) in enumerate(references, 1):
            picture = f"<Picture {number}>"
            if number == 1 and (inherited_opening or previous_view):
                view = "the first frame of [Shot 1]" if inherited_opening else "the preceding camera view"
                definitions.append(f"{picture} shows {view}.")
                retained = ("fully_preserved - Begin on this exact composition." if inherited_opening
                            else "attribute_transfer - Carry the actors' positions, eyelines and prop state "
                                 "into the newly specified composition.")
                retention.append(f"{picture} ([Shot 1]): {retained}")
            elif number in view_pictures:
                definitions.append(f"{picture} {role}.")
                retention.append(f"{picture}: partially_copy - Preserve the specified camera axis, set landmarks "
                                 "and spatial blocking where this view begins.")
            else:
                subject += 1
                label = f"<Subject {subject}>"
                definitions.append(f"{label} takes {role.removeprefix('sets ')} from {picture}.")
                retention.append(f"{label}: attribute_transfer - Carry those physical details into the staged action.")
        definitions = "\n".join(definitions)
        bindings = "\n".join(retention) + "\n"
    continuity = (
        "Use one consistent physical set. Preserve the positions, scale and surface details of doors, windows "
        "and furniture from the set reference at every camera angle. Preserve the content of fixed pictures. "
        "Keep the established exposure and color through the action and between cameras. If the action explicitly "
        "changes a light source, start that visible change on the scripted cue. "
        "The same characters and objects carry through each cut at the same moment, "
        "unless the scheduled action moves them. Show each character and story object only once. Use the "
        "actors' distance, eyelines and prop contact to keep the screen direction readable. When an insert hides "
        "a performer, keep their position in the room and show them again at that position when the wider view returns."
    )
    if inherited_opening:
        continuity = ("Begin on <Picture 1> and continue the action from those exact positions and object states. "
                      + continuity)
    if scoped_references:
        continuity += (" Compose every shot inside the scripted location, with its set visible around the action. "
                       "Use the current action to determine the props' operating state.")
    cast = " ".join(
        f"{person['name']} has {person['look']} and wears {person['wardrobe']}."
        for person in specification["cast"].values())
    location = specification["location"]
    setting = (f"{specification['medium']} {location['name']}. {location['layout']}. "
               f"Lighting: {location['light']}. {cast}")
    if scoped_references and specification["props"]:
        props = " ".join(f"{prop['name']} has this established design: {prop['look'].rstrip('.。')}."
                         for prop in specification["props"].values())
        setting = f"{setting} {props}"
    index = shots[0]["number"] - 1
    scene_start = index
    while scene_start and linked_opening(plan, plan["shots"][scene_start], plan["shots"][scene_start - 1]):
        scene_start -= 1
    established_cast = dict.fromkeys(actor for earlier in plan["shots"][scene_start:index] for actor in earlier["cast"])
    elapsed, camera_shot, timeline = 0, 0, []
    for index, shot in enumerate(shots):
        if single_dialogue_cue and shot.get("sampling_visual"):
            shot = {**shot, **shot["sampling_visual"]}
        support = shot.get("support") if physical_support else None
        lines = shot.get("dialogue") or []
        first = index == 0
        new_view = first or shot["transition"] == "cut"
        if new_view:
            camera_shot += 1
            minute, second = divmod(elapsed, 60)
            cut = "" if first else f"At {minute:02}:{second:02}.000, hard cut in the same physical set. "
            framing = shot["framing"]
            if first and inherited_opening:
                framing = "Begin at the composition and physical state of <Picture 1>."
            if timed_actions and shot.get("camera_move"):
                framing = f"{framing.rstrip('.。')}. Camera: {shot['camera_move']}."
            if picture := camera_pictures.get(shot["number"]):
                framing += (f" Use the lens and set layout from <Picture {picture}> for [Shot {camera_shot}]. "
                            "Continue the physical action from the preceding instant through this cut.")
            timeline.append(f"[Shot {camera_shot}] {cut}{visual(framing)}")
        if keep_closing_camera_move and shot["number"] == plan["shots"][-1]["number"] and not new_view:
            move = visual(shot["camera_move"])
            timeline.append(f"From {elapsed:.2f} seconds, continue the preceding camera view. {move}")
        continuing = [story["cast"][key]["name"] for key in established_cast if key not in shot["cast"]]
        if shot.get("scene_blocking"):
            from .scene_blocking import blocking_direction

            timeline.append(blocking_direction(plan, shot))
        elif continuing and shot["camera"] == "wide":
            names = ", ".join(continuing)
            timeline.append(f"{names} remain at their last established stations in this space until a shown exit. "
                            "When the wide frame includes a station, show its continuing occupant there.")
        shifted = [{**line, "start": line["start"] + elapsed, "end": line["end"] + elapsed} for line in lines]
        speech = spoken_cues({**shot, "seconds": specification["duration"], "dialogue": shifted},
                             story["cast"], speakers)
        if support:
            timeline.append(visual(support))
            if new_view and not (first and inherited_opening):
                timeline.append(f"Open on {visual(shot['start_state'])}")
        elif (first and not inherited_opening) or (scoped_references and new_view):
            state = shot["start_state"]
            if scoped_references:
                state = f"{state} {prop_state_description(shot, 'start')}".strip()
            timeline.append(f"Open on {visual(state)}")
        if scoped_references and not support:
            for key, pair in shot.get("prop_states", {}).items():
                if pair["start"] == pair["end"]:
                    name = story["props"][key]["name"]
                    state = asset_names(plan, pair["start"]["state"])
                    timeline.append(f"Keep {name} {state} throughout this shot.")
        motion = [
            (elapsed + part["start"], (
                f"From {elapsed + part['start']:.2f} to {elapsed + part['end']:.2f} seconds, "
                if timed_actions else f"At {elapsed + part['start']:.2f} s, ") +
             visual(remove_repeated_spoken_words(part["description"], lines)))
            for part in shot["motion"]
        ]
        timeline.append(" ".join(text for _, text in sorted(motion + speech, key=lambda item: item[0])))
        props = "" if support else asset_names(plan, prop_state_description(shot, "end"))
        timeline.append(f"Reach this visible result: {visual(shot['end_state'])} {props}".rstrip())
        established_cast.update(dict.fromkeys(shot["cast"]))
        elapsed += shot["seconds"]
    sound = environmental_sound(" ".join(dict.fromkeys([location["ambience"], *(shot["sound"] for shot in shots)])))
    if dialogue_audio:
        definitions += "\n<Audio 1> contains the recorded dialogue."
        bindings += "<Audio 1>: partially_copy - Use the recorded voices and words for the corresponding actors.\n"
        audio_cue = f" starting at {dialogue_start:.2f} seconds" if dialogue_start else ""
        sound = f"Follow <Audio 1> for dialogue{audio_cue} and synchronize each speaker's mouth. {sound}"
    speech_direction = f" {SPOKEN_AUDIO_DIRECTION}" if any(shot.get("dialogue") for shot in shots) else ""
    description = " ".join(timeline)
    return (
        f"subject_definitions: {definitions}\n\n"
        f"summary: {summary_type}A finished {specification['duration']}-second scene with {camera_shot} camera shots.\n\n"
        f"retention_analysis: {bindings}{continuity}\n\n"
        f"detailed_description: {setting} {description} "
        "Begin each action on cue. Use everyday playback speed, visible contact and a brief reaction. "
        f"Let each gesture finish naturally.{speech_direction}\n\n"
        f"overall_soundscape: {sound}\n\n"
        f"non_diegetic_music: {story.get('music') or 'None'}"
    )


def keep_reference_framing(description):
    """Remove screen-edge directions inherited from a different shot composition."""
    description = re.sub(
        r"\b(?:at|near|on|along)\s+(?:the\s+)?(?:(?:far|extreme)\s+)?(?:left|right)\s+(?:edge|side)"
        r"(?:\s+of\s+(?:the\s+)?(?:frame|image|screen|picture)\b|(?!\s+of\b))",
        "in the established position", description, flags=re.IGNORECASE,
    )
    return re.sub(r"画面(?:的)?(?:最)?[左右](?:侧|边缘?)", "开场画面中的原位置", description)


def starting_set_props(plan, opening):
    """Find props already in the room when a continuous scene opens."""
    location = opening["location"]
    seen, present = set(), {}
    for shot in plan["shots"]:
        if shot["number"] < opening["number"]:
            continue
        if shot["location"] != location or (shot["number"] > opening["number"] and shot["transition"] == "time_jump"):
            break
        for key, uses in shot.get("prop_states", shot.get("props", {})).items():
            if key in seen:
                continue
            seen.add(key)
            owner = uses["start"]["owner"] if "start" in uses else uses["before"]
            if owner == location and key in plan["story"]["props"]:
                present[key] = plan["story"]["props"][key]
    return present


def sequence_direction(plan, shots):
    if not shots:
        raise ValueError("A take needs at least one beat")
    location = shots[0]["location"]
    duration = sum(shot["seconds"] for shot in shots)
    if (not 4 <= duration <= 15
            or any(shot["location"] != location for shot in shots)
            or any(shot["transition"] == "time_jump" for shot in shots[1:])
            or any(right["number"] != left["number"] + 1 for left, right in zip(shots, shots[1:]))):
        raise ValueError("Use consecutive, same-set beats of at most 15 seconds for one take")
    story = plan["story"]
    cast = list(dict.fromkeys(actor for shot in shots for actor in shot["cast"]))
    props = list(dict.fromkeys(prop for shot in shots for prop in shot.get("prop_states", shot.get("props", {}))))
    beats = []
    offset = 0
    for i, shot in enumerate(shots):
        starting = shots[i - 1]["end_state"] if i else shot["start_state"]
        beats.append({"shot": shot["number"], "starts_at": offset, "seconds": shot["seconds"],
                      "starting_state": asset_names(plan, starting),
                      "action": asset_names(plan, shot["action"]),
                      "stages": [{**step, "description": asset_names(plan, step["description"])}
                                 for step in shot["motion"]],
                      "closing_state": asset_names(plan, shot["end_state"]),
                      "props": asset_names(plan, prop_state_description(shot, "start") + " "
                                           + prop_state_description(shot, "end")),
                      "sound": shot["sound"]})
        offset += shot["seconds"]
    field = {"type": "string", "minLength": 1, "maxLength": 600}
    schema = json_object({
        "opening": field,
        "actions": json_object({str(shot["number"]): {
            "type": "array", "minItems": len(shot["motion"]), "maxItems": len(shot["motion"]), "items": field,
        } for shot in shots}),
        "sound": field,
    })
    return {
        "duration": duration, "medium": story["style"], "location": story["locations"][location],
        "starting_framing": shots[0]["framing"],
        "cast": {key: story["cast"][key] for key in cast},
        "props": {key: story["props"][key] for key in props},
        "starting_set_props": starting_set_props(plan, shots[0]) if "shots" in plan else {},
        "beats": beats,
    }, schema


def master_caption(plan, shots, direction, anchors, *, voices=(), ending=None, camera_direction=None,
                   dialogue_tags=True):
    specification, _ = sequence_direction(plan, shots)
    story = plan["story"]
    actor_names = {key[1:]: actor["name"] for key, actor in specification["cast"].items()}

    def visible_description(value):
        # Direction responses sometimes return "2's hand" for a known cast ID C2.
        return asset_names(plan, re.sub(r"(?<![\w.])([1-9]\d?)['’]s\b",
                                        lambda match: f"{actor_names[match[1]]}'s" if match[1] in actor_names else match[0],
                                        value.strip()))

    expected = {str(shot["number"]) for shot in shots}
    if not isinstance(direction, dict) or set(direction.get("actions", {})) != expected:
        raise ValueError("The continuous take needs one action list for each source beat")
    duration = specification["duration"]
    opening, sound = visible_description(direction["opening"]), direction["sound"].strip()
    if not opening or not sound:
        raise ValueError("The continuous take needs an opening and a soundscape")
    actions, dialogue = [], []
    elapsed = 0
    for shot in shots:
        stages = direction["actions"][str(shot["number"])]
        if not isinstance(stages, list) or len(stages) != len(shot["motion"]):
            raise ValueError("Keep the stage count and timing from the authored plan")
        lines = shot.get("dialogue") or []
        if not isinstance(lines, list):
            raise ValueError("Time older dialogue before combining beats into one take")
        for step, description in zip(shot["motion"], stages, strict=True):
            description = re.sub(r"^(?:At\s+)?\d+(?:\.\d+)?\s*[–-]\s*\d+(?:\.\d+)?\s*(?:s(?:econds)?)?\s*:\s*",
                                 "", description.strip(), flags=re.IGNORECASE)
            if not description or "<d>" in description:
                raise ValueError("Motion stages need visible action descriptions")
            start, end = elapsed + step["start"], elapsed + step["end"]
            description = remove_repeated_spoken_words(description, lines)
            actions.append((start, f"At {start:.2f}–{end:.2f} s, {visible_description(description)}"))
        for key, states in shot.get("prop_states", {}).items():
            before, after = states["start"], states["end"]
            end = elapsed + shot["seconds"]
            if before == after:
                condition = f"From {elapsed:.2f} to {end:.2f} s, keep the same {key} with {before['owner']}, {before['state']}."
            else:
                condition = (f"At {elapsed:.2f} s, {key} is with {before['owner']}, {before['state']}. "
                             f"At {end:.2f} s, that same {key} is with {after['owner']}, {after['state']}.")
            actions.append((elapsed, visible_description(condition)))
        dialogue.extend({**line, "start": line["start"] + elapsed, "end": line["end"] + elapsed} for line in lines)
        elapsed += shot["seconds"]
    dialogue_cues = spoken_cues({"seconds": duration, "dialogue": dialogue}, story["cast"], speaker_ids(shots),
                              tagged=dialogue_tags)
    timeline = " ".join(cue for _, cue in sorted([*actions, *dialogue_cues], key=lambda item: item[0]))
    speech_direction = f" {SPOKEN_AUDIO_DIRECTION}" if dialogue_cues else ""
    camera = camera_direction or "One continuous static camera take."
    cast = specification["cast"]
    wardrobe = " ".join(f"{cast[key]['name']} keeps the established wardrobe ({cast[key]['wardrobe']})."
                        for key in plan.get("continuing_cast", ()) if key in cast)
    caption = (
        f"integrated_multimodal_description: [Shot 1] {opening} "
        f"{camera} Maintain the established set, screen direction, scale and lighting. "
        f"{wardrobe + ' ' if wardrobe else ''}"
        "Start each physical action on cue and perform it at a natural speed with clear contact and follow-through. "
        f"{timeline}{speech_direction}\n\noverall_soundscape: {environmental_sound(sound)}\n\n"
        f"non_diegetic_music: {story.get('music', 'None')}"
    )
    if ending is not None:
        if anchors or voices or not ending.strip():
            raise ValueError("A first-and-last-frame take needs an ending description and exactly two images")
        align = (
            "How the reference pictures align with the target video — Picture 1 (from Shot 1) aligns with "
            f"the 0.00-second mark of the target video; Picture 2 (from Shot 1) aligns with the {duration:.2f}-second "
            "mark of the target video."
        )
        closing = (" Carry the action forward from the first picture until it reaches the second picture. "
                   f"In the last frame, {ending.strip()}")
        visual, audio = caption.split("\n\noverall_soundscape: ", 1)
        return f"{align}\n\n{visual}{closing}\n\noverall_soundscape: {audio}"
    if anchors:
        return prop_motion_caption(caption, anchors, voices=voices, preserve_inventory=True,
                                   continuity="Keep one physical instance of every actor and object. "
                                              "The same frame covers the action from beginning to end.")
    return ("For the target video, at 0.00 seconds into the target video, "
            "<Picture 1> (from [Shot 1]) is fully referenced.\n\n" + caption)
