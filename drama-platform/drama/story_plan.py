"""Plan causal beats, lock visual details, and validate an executable shot list."""

import hashlib
import json
import re

from .dialogue import DIALOGUE_DIRECTION, DIALOGUE_LINE, normalize_lines, silent_brief, verify_quoted_lines
from .state import read, write


STORY_SHAPE = {
    "title": "title", "style": "visual treatment", "music": None,
    "cast": [{"id": "C1", "name": "character", "look": "face, hair, build", "wardrobe": "fixed clothing",
              "voice": "stable pitch, timbre and speaking pace"}],
    "locations": [{"id": "L1", "name": "place", "layout": "landmarks and exits",
                   "light": "lighting and time of day", "ambience": "recurring room tone"}],
    "props": [{"id": "P1", "name": "object", "look": "shape, material and identifying detail"}],
    "beats": [{"cause": "preceding fact or choice", "event": "visible action or revelation",
               "result": "visible consequence by the end", "dialogue": [DIALOGUE_LINE], "cast": ["C1"],
               "prop_end": {"P1": "C1"}}],
}

SHOT_SHAPE = {
    "location": "L1", "cast": ["C1"], "camera": "wide | reverse | continuation | detail | reaction",
    "transition": "opening | cut | match | time_jump", "cut_reason": "",
    "framing": "shot size, camera side, eyelines and positions", "camera_move": "one move or fixed frame",
    "start_state": "visible opening state", "end_state": "visible closing state",
    "action": "main visible action", "motion": ["preparation", "contact or change", "settled result"],
    "sound": "room tone and timed effects", "story_function": "effect on the story",
    "props": [{"id": "P1", "before": "C1", "after": "L1", "change": "visible placement on the table"}],
}


def text(value, label, *, empty=False, limit=1200):
    if not isinstance(value, str) or (not empty and not value.strip()) or len(value.strip()) > limit:
        raise ValueError(f"Invalid {label}")
    return value.strip()


def cards(rows, prefix, fields, *, required=False):
    if not isinstance(rows, list) or (required and not rows):
        raise ValueError(f"Invalid {prefix} visual cards")
    catalog = {}
    for row in rows:
        key = row["id"]
        if not isinstance(key, str) or not re.fullmatch(fr"{prefix}[1-9][0-9]?", key) or key in catalog:
            raise ValueError(f"Invalid or duplicate asset ID {key!r}")
        catalog[key] = {field: text(row[field], f"{key} {field}", limit=420) for field in fields}
    return catalog


def visual_bible(document):
    music = document.get("music")
    music = text("" if music is None else music, "music", empty=True, limit=360) or "None"
    cast = cards(document["cast"], "C", ("name", "look", "wardrobe"))
    for row in document["cast"]:
        if row.get("voice"):
            cast[row["id"]]["voice"] = text(row["voice"], "character voice", limit=180)
    return {
        "title": text(document["title"], "title", limit=200),
        "style": text(document["style"], "visual style", limit=400),
        "music": music,
        "cast": cast,
        "locations": cards(document["locations"], "L", ("name", "layout", "light", "ambience"), required=True),
        "props": cards(document["props"], "P", ("name", "look")),
    }


def inherit_cast(bible, memory):
    """Keep actor IDs and visual cards from an approved preceding chapter."""
    established = memory.get("locked_cast", {}) if isinstance(memory, dict) else {}
    if not established:
        return
    names = {}
    for key, card in bible["cast"].items():
        name = card["name"].casefold()
        if name in names and (key in established or names[name] in established):
            raise ValueError(f"The established character {card['name']} must keep a single catalog ID")
        names[name] = key
    for key, card in established.items():
        supplied = bible["cast"].get(key, {})
        if supplied.get("name") != card["name"]:
            raise ValueError(f"Preserve preceding cast ID {key} for {card['name']} and retain its wardrobe")
        bible["cast"][key] = dict(card)


def inherit_carried_props(bible, memory):
    carried = memory.get("locked_carried_props", {}) if isinstance(memory, dict) else {}
    for key, prop in carried.items():
        if bible["props"].get(key, {}).get("name") != prop["name"]:
            raise ValueError(f"Carry the established {prop['name']} into the scene with prop ID {key}")
        bible["props"][key] = {field: prop[field] for field in ("name", "look")}


def normalize_beat(row, bible, seconds, *, silent=False, template=None):
    cast = bible["cast"]
    beat = {key: text(row[key], key, limit=500) for key in ("cause", "event", "result")}
    example = template or STORY_SHAPE["beats"][0]
    repeated = [key for key, value in beat.items() if value.casefold().rstrip(".") == example[key].casefold().rstrip(".")]
    if repeated:
        raise ValueError(f"Replace the template wording in {', '.join(repeated)} with concrete visible events and outcomes")
    if "location" in row:
        location = row["location"]
        if not isinstance(location, str) or location not in bible["locations"]:
            raise ValueError("A story beat lists an unknown location")
        beat["location"] = location
    visible = " ".join(beat[key] for key in ("event", "result"))
    actors = row.get("cast", [])
    if not isinstance(actors, list) or not set(actors) <= cast.keys():
        raise ValueError("A story beat lists an unknown actor")
    beat["cast"] = [key for key, card in cast.items()
                    if key in actors or card["name"] in visible or re.search(fr"(?<![A-Za-z0-9_]){key}(?![A-Za-z0-9_])", visible)]
    beat["dialogue"] = normalize_lines(row.get("dialogue"), seconds, cast, beat["cast"])
    if silent and beat["dialogue"]:
        raise ValueError("The brief calls for silence. Use empty dialogue arrays.")
    owners = cast.keys() | bible["locations"].keys() | {"offscreen"}
    prop_end = row.get("prop_end", {})
    if not isinstance(prop_end, dict) or not prop_end.keys() <= bible["props"].keys() or not set(prop_end.values()) <= owners:
        raise ValueError("A story beat lists unknown props or owners")
    beat["prop_end"] = prop_end
    return beat


def track_props(row, beat, props, eligible_owners):
    visible = row.get("visible_props", [])
    changes = row.get("prop_changes", {}) or {}
    if not isinstance(visible, list) or not isinstance(changes, dict) or not (set(visible) | changes.keys()) <= props.keys():
        raise ValueError("Use only locked property IDs in visible_props and prop_changes")
    states, handoffs = {}, []
    for key in dict.fromkeys((*visible, *changes)):
        before = after = props[key]
        action = ""
        if key in changes:
            update = changes[key]
            owner = update.get("owner", before["owner"])
            if owner != before["owner"] and owner not in eligible_owners:
                raise ValueError(f"Show who takes {key} within this scene")
            after = {"owner": owner, "state": text(update["state"], f"{key} end state", limit=220)}
            if after != before:
                action = text(update.get("action", beat["event"] if len(changes) == 1 else None),
                              f"prop_changes.{key}.action (the visible cause of the change)",
                              limit=320)
        states[key] = {"start": before, "end": after}
        handoffs.append({"id": key, "before": before["owner"], "after": after["owner"], "change": action})
        props[key] = after
    beat.update(props=handoffs, prop_states=states, prop_end={key: pair["end"]["owner"] for key, pair in states.items()})


def verify_prop_location(states, location, locations):
    other_locations = locations.keys() - {location}
    for key, pair in states.items():
        for boundary, state in pair.items():
            if state["owner"] in other_locations:
                owner = state["owner"]
                raise ValueError(f"Move {key} on screen before showing it in {location}. "
                                 f"Its owner at the {boundary} of this beat is {owner}. "
                                 "Put the placement beat at its actual location or show the actor carrying the prop "
                                 "through the intervening beat.")


def normalize_story(document, durations, *, silent=False, tracked_props=False, memory=None):
    bible = visual_bible(document)
    inherit_cast(bible, memory)
    inherit_carried_props(bible, memory)
    rows = document["beats"]
    if not isinstance(rows, list) or len(rows) != len(durations):
        raise ValueError("The story needs one causal beat per shot")
    opening_cast = memory.get("locked_opening_cast") if isinstance(memory, dict) else None
    if opening_cast is not None and rows:
        # The inherited frame includes observers even when the author lists only the actor doing the action.
        first = {**rows[0], "cast": list(dict.fromkeys([*opening_cast, *rows[0].get("cast", [])]))}
        rows = [first, *rows[1:]]

    beats = [normalize_beat(row, bible, seconds, silent=silent)
             for row, seconds in zip(rows, durations, strict=True)]
    if opening_cast is not None and set(beats[0]["cast"]) != set(opening_cast):
        raise ValueError(f"The opening follows the actual last frame. Keep these visible actors: {', '.join(opening_cast)}")
    if tracked_props:
        places = set(bible["locations"]) | {"offscreen"}
        owners = set(bible["cast"]) | places
        initial = {}
        for row in document["props"]:
            key, owner = row["id"], row["owner"]
            if owner not in owners:
                raise ValueError(f"Unknown owner of {key} before the first beat")
            initial[key] = {"owner": owner, "state": text(row["state"], f"{key} opening state", limit=220)}
        current = initial.copy()
        for raw, beat in zip(rows, beats, strict=True):
            track_props(raw, beat, current, places | set(beat["cast"]))
            if location := beat.get("location"):
                verify_prop_location(beat["prop_states"], location, bible["locations"])
        bible["initial_props"] = initial
    return {**bible, "beats": beats}


def motion_timeline(rows, seconds):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 4:
        raise ValueError("A shot needs one to four stages of a single action")
    if all(isinstance(row, dict) for row in rows):
        timeline = []
        start = 0
        for row in rows:
            end = row.get("end")
            if type(end) not in (int, float) or not start < end <= seconds:
                raise ValueError("Use increasing motion end times within the shot length")
            timeline.append({"start": start, "end": end, "description": text(row["description"], "motion stage", limit=380)})
            start = end
        if start != seconds:
            raise ValueError("The last motion stage must end at the shot duration")
        return timeline
    proportions = {1: (), 2: (.72,), 3: (.20, .77), 4: (.17, .57, .81)}
    boundaries = (0., *(round(seconds * part, 2) for part in proportions[len(rows)]), seconds)
    return [{"start": start, "end": end, "description": text(row, "motion stage", limit=380)}
            for row, start, end in zip(rows, boundaries[:-1], boundaries[1:], strict=True)]


def verify_motion_progress(timeline):
    descriptions = [re.sub(r"[\W_]+", "", step["description"].casefold()) for step in timeline]
    if len(descriptions) != len(set(descriptions)):
        raise ValueError("Replace repeated motion stages with distinct preparation, contact, result or reaction.")


def prop_changes(rows, bible, current):
    if not isinstance(rows, list):
        raise ValueError("Invalid prop custody list")
    known_owners = set(bible["cast"]) | set(bible["locations"]) | {"offscreen"}
    changes = {}
    for row in rows:
        key, before, after = row["id"], row["before"], row["after"]
        if key not in bible["props"] or key in changes or before not in known_owners or after not in known_owners:
            raise ValueError(f"Unknown or duplicated prop custody entry {key!r}")
        if key in current and current[key] != before:
            raise ValueError(f"Prop {key} starts with {before} but was last left with {current[key]}")
        change = text(row["change"], f"prop {key} change", empty=before == after, limit=350)
        changes[key] = {"before": before, "after": after, "change": change}
        current[key] = after
    return changes


def describe_shot(row, number):
    shot = {key: text(row[key], key) for key in (
        "framing", "action", "sound", "start_state", "end_state", "camera", "story_function", "camera_move",
    )}
    copied = [key for key, value in shot.items() if value.casefold() == SHOT_SHAPE[key].casefold()]
    if copied:
        raise ValueError(f"Shot {number} copied template descriptions for {', '.join(copied)}. "
                         "Describe concrete on-screen action, framing and states from the story beat.")
    if row["motion"] == SHOT_SHAPE["motion"]:
        raise ValueError(f"Shot {number} needs actual body and prop movements in its motion stages")
    return shot


def normalize_shot(row, bible, seconds, number, previous, custody, *,
                   keep_cut_coverage=False, allow_shared_framing=False):
    shot = describe_shot(row, number)
    location, cast, transition = row["location"], row["cast"], row["transition"]
    if location not in bible["locations"] or not isinstance(cast, list) or (
        len(cast) != len(set(cast)) or not set(cast) <= set(bible["cast"])
    ):
        raise ValueError(f"Shot {number} references an unknown location or cast member")
    beat = bible["beats"][number - 1]
    if missing := set(beat["cast"]) - set(cast):
        raise ValueError(f"Shot {number} must show the actors in the beat: {', '.join(sorted(missing))}")
    if shot["camera"] not in {"wide", "reverse", "continuation", "detail", "reaction"}:
        raise ValueError(f"Shot {number} has an invalid camera")
    transitions = {"cut", "match", "time_jump"} if previous else {"opening"}
    if transition not in transitions:
        raise ValueError(f"Shot {number} has an invalid transition")
    same_location = previous is not None and previous["location"] == location
    if transition == "match" and (not same_location or shot["camera"] != "continuation"):
        transition = "cut"
    if transition == "match":
        shot["framing"] = previous["framing"]
    if (same_location and transition == "cut" and not allow_shared_framing
            and shot["framing"].casefold() == previous["framing"].casefold()):
        raise ValueError(f"Shot {number} repeats the previous framing; give this cut a distinct viewpoint")
    carried_state = previous["end_state"] if same_location and transition != "time_jump" else shot["start_state"]
    if not keep_cut_coverage or transition == "match":
        shot["start_state"] = carried_state
    cut_reason = text(row["cut_reason"], "cut reason", empty=previous is None, limit=460)
    updated_custody = custody.copy()
    shot_props = prop_changes(row["props"], bible, updated_custody)
    for key, owner in beat["prop_end"].items():
        if updated_custody.get(key) != owner:
            raise ValueError(f"Shot {number} must visibly leave prop {key} with {owner}")
    result = dict(shot, index=number, number=number, seconds=seconds, location=location, cast=cast,
                  transition=transition, cut_reason=cut_reason, props=shot_props,
                  motion=motion_timeline(row["motion"], seconds), dialogue=beat["dialogue"],
                  first=carried_state, last=shot["end_state"], prompt=shot["action"])
    return result, updated_custody


class StoryPlanError(ValueError):
    pass


def ask(complete, stage, system, input_data, max_tokens, validate, metrics, checkpoint=None, *, attempts=3,
        output_schema=None):
    prompt = json.dumps(input_data, ensure_ascii=False)
    signature = [system, prompt, max_tokens]
    if output_schema:
        signature.append(output_schema)
    key = hashlib.sha256(json.dumps(signature).encode()).hexdigest()
    problems, repair_round, repair_file = [], 0, None
    if checkpoint is not None:
        filename = checkpoint / (stage.replace(" ", "-") + ".json")
        try:
            cached = read(filename)
            if cached["request"] == key:
                result = validate(cached["response"])
                metrics.append({**cached["receipt"], "reused": True})
                return result
        except (OSError, ValueError, KeyError, AttributeError, TypeError):
            pass
        repair_file = filename.with_suffix(".repair.json")
        try:
            recovery = read(repair_file)
            if recovery["request"] == key:
                problems = recovery["problems"]
                repair_round = recovery["round"]
        except FileNotFoundError:
            pass
    for _ in range(attempts):
        feedback = (" Fix these validation errors before answering: " + " | ".join(problems[-4:])) if problems else ""
        if repair_round:
            feedback += (
                f" This is recovery round {repair_round}. Rebuild the affected output from its source evidence. "
                "Address the quoted failure explicitly and preserve the supplied timing, mandatory dialogue, "
                "and opening and closing continuity states. Use the requested output shape."
            )
        result, receipt = complete({
            "messages": [{"role": "system", "content": system + feedback}, {"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "stage": stage,
            **({"output_schema": output_schema} if output_schema else {}),
        })
        receipt = {"stage": stage, **receipt}
        metrics.append(receipt)
        try:
            raw = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", result["text"].strip(), flags=re.I)
            document = json.loads(raw)
            verified = validate(document)
        except (ValueError, KeyError, AttributeError, TypeError) as error:
            problem = str(error)[:620]
            if problem not in problems:
                problems.append(problem)
                if repair_file is not None:
                    write(repair_file, {"request": key, "round": repair_round, "problems": problems[-4:]})
            continue
        if checkpoint is not None:
            write(filename, {"request": key, "response": document, "receipt": receipt})
            repair_file.unlink(missing_ok=True)
        return verified
    if repair_file is not None:
        write(repair_file, {"request": key, "round": repair_round + 1, "problems": problems[-4:]})
    raise StoryPlanError(f"The {stage} stage did not return a valid story plan. {' | '.join(problems[-4:])}")


def requested_shots(brief):
    words = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
             "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen",
             "eighteen", "nineteen", "twenty")
    chinese = "零一二三四五六七八九"
    counts = set()
    english_count = r"(?:" + "|".join(words) + r"|[1-9][0-9]{0,2})"
    for match in re.finditer(rf"\b(?:exactly |in |split (?:it |this )?into )({english_count})[ -]+shots?\b",
                             brief.casefold()):
        token = match[1]
        counts.add(int(token) if token.isdecimal() else words.index(token) + 1)
    for match in re.finditer(r"(?<![0-9一二三四五六七八九十两第])([1-9][0-9]{0,2}|[一二三四五六七八九十两]{1,3})"
                             r"\s*(?:(?:个|段)\s*(?:\d+(?:\.\d+)?|[一二三四五六七八九十两]+)\s*秒\s*(?:的)?\s*)?"
                             r"(?:个|段)?\s*(?:分镜|镜头|镜(?![头片面架]))(?!\s*(?:左右|上下|以内|以上|以下))",
                             brief):
        if re.search(r"[0-9一二三四五六七八九十两]\s*(?:个\s*)?(?:到|至|[-–—~～])\s*$", brief[:match.start()]):
            continue
        token = match[1].replace("两", "二")
        if token.isdecimal():
            counts.add(int(token))
        elif "十" in token and token.count("十") == 1:
            tens, units = token.split("十")
            if len(tens) <= 1 and len(units) <= 1:
                counts.add(10 * chinese.index(tens or "一") + chinese.index(units or "零"))
        elif len(token) == 1:
            counts.add(chinese.index(token))
    return next(iter(counts)) if len(counts) == 1 else None


def timed_story_schema(count):
    from .stage3d import json_object

    prose = {"type": "string", "minLength": 1, "maxLength": 360}
    cue = json_object({"speaker": prose, "language": prose, "text": prose, "start": {"type": "number"},
                       "end": {"type": "number"}, "delivery": {"type": "string"}, "offscreen": {"type": "boolean"}})
    change = json_object({"owner": prose, "state": prose, "action": prose})
    beat = json_object({**dict.fromkeys(("location", "cause", "event", "result"), prose),
                        "dialogue": {"type": "array", "items": cue},
                        "cast": {"type": "array", "items": prose},
                        "visible_props": {"type": "array", "items": prose},
                        "prop_changes": {"type": "object", "additionalProperties": change}})
    cards = {key: {"type": "array", "items": json_object(dict.fromkeys(fields, prose))}
             for key, fields in (("cast", ("id", "name", "look", "wardrobe", "voice")),
                                 ("locations", ("id", "name", "layout", "light", "ambience")),
                                 ("props", ("id", "name", "look", "owner", "state")))}
    return json_object({"title": prose, "style": prose, "music": {"type": ["string", "null"]}, **cards,
                        "beats": {"type": "array", "items": beat, "minItems": count, "maxItems": count}})


def plan_story(complete, brief, durations, memory, folder=None, *, creative_reply=None, staged=False,
               continuous=False, fixed_count=None, shot_locations=None, native_cuts=False):
    metrics = []
    checkpoint = folder / "planning" if folder is not None else None
    if checkpoint is not None:
        checkpoint.mkdir(mode=0o700, exist_ok=True)
    seconds = sum(durations)
    count = fixed_count if shot_locations else requested_shots(brief) or fixed_count
    if count and 4 * count <= seconds <= 15 * count:
        if not (fixed_count == count and len(durations) == count and all(4 <= span <= 15 for span in durations)):
            length, extra = divmod(seconds, count)
            durations = [length + (index < extra) for index in range(count)]
    else:
        count = None
    if shot_locations and len(shot_locations) != count:
        raise ValueError("A locked scene schedule needs one location per shot")
    opening_owners = memory.get("locked_opening_prop_owners", {}) if isinstance(memory, dict) else {}

    def verify(raw):
        chosen = raw.get("shot_seconds", durations)
        if not isinstance(chosen, list) or any(type(value) is not int or not 4 <= value <= 15 for value in chosen):
            raise ValueError("Set shot_seconds to an array of integer clip lengths from 4 to 15")
        if sum(chosen) != seconds:
            raise ValueError(f"The shot lengths must sum to {seconds} seconds")
        if count and len(chosen) != count:
            raise ValueError(f"The brief requires exactly {count} shots")
        bible = normalize_story(raw, chosen, silent=silent_brief(brief), tracked_props=True, memory=memory)
        if shot_locations and [beat.get("location") for beat in bible["beats"]] != list(shot_locations):
            raise ValueError(f"Honor the locked location for each beat in this exact order: {', '.join(shot_locations)}")
        for key, owner in opening_owners.items():
            observed = bible["initial_props"].get(key, {}).get("owner")
            if observed != owner:
                raise ValueError(f"{key} starts with {owner} in the approved preceding scene")
        verify_quoted_lines(brief, bible["beats"], bible["cast"])
        if count and count > 1:
            from .long_story import check_plot, verify_distinct_beats

            verify_distinct_beats(bible["beats"])
            problems = check_plot(complete, "shot order", {"brief": brief, "shot_seconds": chosen,
                "cast_ids": {key: card["name"] for key, card in bible["cast"].items()},
                "prop_ids": {key: card["name"] for key, card in bible["props"].items()},
                "opening_prop_states": bible["initial_props"], "planned_beats": bible["beats"]}, metrics, checkpoint)
            if problems:
                raise ValueError(" ".join(problems))
        return bible, chosen

    beat_shape = {**{key: value for key, value in STORY_SHAPE["beats"][0].items() if key != "prop_end"},
                  "location": "L1"}
    shape = {**STORY_SHAPE, "shot_seconds": durations,
             "props": [{**STORY_SHAPE["props"][0], "owner": "C1", "state": "visible condition before the first shot"}],
             "beats": [{**beat_shape, "visible_props": ["P1"],
                        "prop_changes": {"P1": {"owner": "C1", "state": "visible ending condition",
                                                 "action": "what changed its state or owner on screen"}}}]}
    rhythm = (
        "Begin with a visible action that establishes the character's immediate objective. Each beat changes a "
        "physical state, gives another person a reason to act, or changes what the audience knows. Combine adjacent "
        "gestures that tell the same thing. Keep short movements at ordinary speed. Use the remaining time for a "
        "concrete action or a motivated reaction. Avoid long waits, suspended reaching gestures and repeated reactions. "
        "Stage the first visible complication early. Use a closer view to make an important contact or outcome "
        "legible and a wider view to show travel and screen geography. When an action moves to another connected "
        "place, carry a recognizable object, movement or sound through the transition. "
        "Keep visible cast members in the blocking after they enter until they visibly leave. " +
        ("A coherent run in one room is one physical performance viewed from motivated camera positions. "
         if native_cuts else
         "A coherent run in one room shares one master performance, with optional coverage of its strongest actions. ")
        if continuous else ""
    )
    story_direction = (
        "Develop the brief into a short film with a visible hook, a chain of choices and consequences, "
        "and a resolution earned by the earlier actions. Each beat advances the next; do not repeat an event "
        "or explain a key turn that the camera could show. Set shot_seconds to the clip lengths you choose "
        "and return one beat per chosen length. Honor a requested shot count or a single take when it fits "
        "the total time and each clip can run for 4 to 15 seconds. If the brief assigns a purpose to specific "
        "shots, preserve that allocation. An establishing shot can introduce the space and initial condition "
        "before a later shot makes the visible change. Otherwise start with suggested_shot_seconds "
        "and adjust the number or lengths when the story needs a distinct cut or a longer action. Preserve requested "
        "dialogue and facts. Lock distinguishable characters with concrete face shapes, silhouettes, hairstyles "
        "and fixed wardrobe. Lock repeatable room landmarks, lighting, "
        "room tone and recognizable props. Describe the visible layout inside each individual location. Represent "
        "a connection to another location by its physical doorway, hatch or path from the current side. Honor "
        "the requested medium, for example live action, Japanese animation, "
        "3D character animation or game CG, and describe its rendering, materials and texture. "
        "Write style as a visual treatment that can be reused for isolated portraits and empty sets. "
        "Keep the names and details of props, characters, weather and locations in their catalog cards. "
        "Set music to JSON null unless a score is requested. "
        f"{DIALOGUE_DIRECTION} For each important prop lock the exact body shape, scale, material, "
        "colors and visible parts specified in the brief. Record its owner and physical state at film opening. "
        "For each beat list every visible prop ID in visible_props and use prop_changes only when it moves "
        "between owners or changes physical state. Give the visible action causing that change. "
        "When an actor lets go of a prop, name the exact surface, hook, or other person supporting it afterward. "
        "Keep any operated fixture at its one established position in the set and show its changing part in place. "
        "Unchanged props retain their previous owner and state even after a cut. Use the location ID for "
        "props on a bench, in a slot or on the ground, and use empty lists and objects when none apply. "
        "Assign a catalog location ID to each beat and honor locked_beat_locations if supplied. Give intentionally different "
        "times of day separate location states. Keep scene changes meaningful. Carry forward prior "
        "story continuity where supplied. For continuity.locked_cast, preserve the exact catalog ID, "
        "character name, face, voice and complete wardrobe. When continuity.locked_carried_props is supplied, "
        "keep those prop IDs, names, designs and opening owners. "
        "Use the inherited IDs for their exact named roles in every beat. A camera or location change does "
        "not renumber people or their belongings. " + rhythm +
        "Use the brief's language. Return only compact JSON in the supplied shape."
    )
    evidence = {"brief": brief, "total_seconds": seconds, "required_shot_count": count,
        "suggested_shot_seconds": durations, "continuity": memory, "shape": shape,
        **({"locked_beat_locations": list(shot_locations)} if shot_locations else {}),
        **({"creative_proposal": creative_reply} if creative_reply else {})}
    token_budget = min(4800, 1150 + 285 * max(len(durations), seconds // 6))
    failure = None
    locked_schedule = bool(count and (fixed_count or native_cuts))
    if not locked_schedule:
        try:
            bible, durations = ask(complete, "story", story_direction, evidence, token_budget, verify, metrics, checkpoint)
        except StoryPlanError as error:
            if count is None:
                raise
            failure = str(error)[:1200]
    if locked_schedule or failure:
        fixed_evidence = {key: value for key, value in evidence.items() if key != "shape"}
        fixed_evidence["shot_schedule"] = [{"number": number, "seconds": span}
                                           for number, span in enumerate(durations, 1)]
        guidance = (
            "The supplied durations are locked. Return one causal beat for every supplied duration, in order, "
            "and omit shot_seconds. Each beat adds a distinct visible event or a consequence of the preceding "
            "one. Assign each line of dialogue to the beat in which it is spoken. Begin from the stated visible "
            "facts. Keep each prop in one place or one "
            "holder at a time. To reuse a prop that was left on something, make its pickup visible before use. "
            "Describe each transfer or state change once and carry the new state into later beats. "
            "Before moving a tracked prop to a different location, show an actor pick it up in the old location. "
            "The actor remains its owner across the cut until they visibly put it down in the destination. "
            "A placement beat belongs to the location where the object comes to rest. Its beat location and "
            "the resulting location owner must agree, even for adjacent rooms. "
        )
        bible, durations = ask(complete, "fixed-length story", guidance + story_direction,
                               {**fixed_evidence, **({"earlier_issues": failure} if failure else {})}, token_budget,
                               verify, metrics, checkpoint, output_schema=timed_story_schema(count))

    shots = []

    def publish_board(number):
        if folder is None:
            return
        write(folder / "workbench-plan.json", {
            "title": bible["title"], "duration": seconds, "story": bible, "shots": shots,
        })
        write(folder / "progress.json", {"step": number, "steps": len(durations), "phase": "storyboard"})

    publish_board(0)
    direct_shots(complete, bible, durations, memory, shots, {}, metrics, brief=brief,
                 checkpoint=checkpoint, on_shot=publish_board, staged=staged, continuous=continuous,
                 native_cuts=native_cuts)
    plan = assemble_plan(brief, bible, shots, memory=memory)
    if continuous:
        if native_cuts and requested_shots(brief) == len(shots) and len(shots) > 1:
            review_camera_directions(complete, plan, brief, metrics, checkpoint)
        pace_coverage(complete, plan, metrics, checkpoint, native_cuts=native_cuts)
        plan["continuous_coverage"] = True
    return plan, metrics


def review_camera_directions(complete, plan, brief, metrics, checkpoint=None):
    """Resolve explicit camera directions against the whole sequence before sampling."""
    from .stage3d import json_object

    shots = {shot["number"]: shot for shot in plan["shots"]}
    kinds = ("wide", "reverse", "continuation", "detail", "reaction")
    schema = json_object({"revisions": {"type": "array", "maxItems": len(shots), "items": json_object({
        "number": {"enum": list(shots)}, "camera": {"enum": list(kinds)},
        "framing": {"type": "string", "minLength": 1, "maxLength": 180},
        "reuse_wide_camera": {"type": "boolean"},
    })}})

    def verify(raw):
        revisions = {}
        for row in raw["revisions"]:
            number = row["number"]
            shot = shots[number]
            if number in revisions or row["camera"] not in kinds or type(row["reuse_wide_camera"]) is not bool:
                raise ValueError("Revise each shot at most once using the supplied camera choices")
            if (row["camera"] == "continuation") != (shot["transition"] == "match"):
                raise ValueError("Keep the approved editorial cuts and continuation beats")
            if row["reuse_wide_camera"] and (row["camera"] != "wide" or not any(
                    other["number"] < number and other["location"] == shot["location"] and other["camera"] == "wide"
                    for other in shots.values())):
                raise ValueError("Returning to a wide camera requires an established wide view of the same location")
            framing = text(row["framing"], "camera framing", limit=180)
            if not row["reuse_wide_camera"] and re.search(
                    r"画面(?:的)?[左右]|\bscreen[ -](?:left|right)\b|(?:left|right) of (?:the )?frame", framing, re.I):
                raise ValueError("Use only camera position and subjects. Delete screen-side labels from the new angle.")
            revisions[number] = {"camera": row["camera"], "framing": framing,
                                 "reuse_wide_camera": row["reuse_wide_camera"]}
        return revisions

    evidence = {"brief": brief, "locations": plan["story"]["locations"],
                "shots": [{key: shot[key] for key in ("number", "location", "transition", "camera", "framing",
                                                     "reuse_wide_camera", "start_state", "action", "dialogue")
                           if key in shot} for shot in shots.values()]}
    try:
        revisions = ask(complete, "camera directions", (
            "Compare the supplied storyboard with the creator's requested camera directions. Return only the "
            "shots whose framing conflicts with an explicit instruction in the brief. Check each camera side "
            "relative to the set, especially instructions to come from another side or return to an earlier "
            "wide view. Reframe from the requested side and write the new foreground and background order. A "
            "left-front to right-front move changes parallax and stays on the front side of the set. Keep the "
            "actual order of stations along one wall. Reverse screen direction only when the camera actually "
            "crosses the action axis. Describe the actors and landmarks in relation to the physical set. Leave "
            "screen-left and screen-right labels out of any revised new angle so they cannot move an actor or "
            "landmark away from its established station. "
            "Keep actors and props on the same physical stations, and keep the necessary hands, face or object "
            "visible. Keep each existing duration and cut. For a cut back to the exact established wide camera, "
            "set reuse_wide_camera true. Use false for a new position. Return an empty array if all views satisfy "
            "the brief or the brief leaves camera choice open. Use the storyboard's language."
        ), evidence, 1400, verify, metrics, checkpoint, attempts=2, output_schema=schema)
    except StoryPlanError:
        return
    for number, changes in revisions.items():
        shots[number].update(changes)


def pace_coverage(complete, plan, metrics, checkpoint=None, *, native_cuts=False):
    """Direct the timing within each beat while keeping its boundaries and dialogue fixed."""
    from .stage3d import json_object

    for offset in range(0, len(plan["shots"]), 2):
        shots = plan["shots"][offset:offset + 2]
        keys = [str(shot["number"]) for shot in shots]
        stage = json_object({"end": {"type": "number"}, "kind": {"enum": ["action", "reaction", "hold"]}})
        schema = json_object({key: {"type": "array", "items": stage,
                                    "minItems": len(shot["motion"]), "maxItems": len(shot["motion"])}
                              for key, shot in zip(keys, shots, strict=True)})
        usable = []

        def verify(raw):
            if raw.keys() != set(keys):
                raise ValueError("Return exactly the requested shot numbers")
            result = []
            penalties = []
            for key, shot in zip(keys, shots, strict=True):
                stages = raw[key]
                original = shot["motion"]
                if not isinstance(stages, list) or len(stages) != len(original) or not all(
                        isinstance(step, dict) and step.keys() == {"end", "kind"} for step in stages):
                    raise ValueError("Return an end time and kind for each existing stage, in its original order")
                locked = [{"end": timing["end"], "description": step["description"]}
                          for timing, step in zip(stages, original, strict=True)]
                locked[-1]["end"] = shot["seconds"]
                timeline = motion_timeline(locked, shot["seconds"])
                hold = 0
                for src, step in zip(stages, timeline, strict=True):
                    if src["kind"] not in ("action", "reaction", "hold"):
                        raise ValueError("Use action, reaction or hold")
                    description = step["description"]
                    absent = set(re.findall(r"\bC[1-9][0-9]?\b", description)) - set(shot["cast"])
                    if absent and not re.search(r"off[- ]?screen|outside (?:the )?frame|画外|不入镜", description, re.I):
                        raise ValueError(f"Shot {key} puts {', '.join(sorted(absent))} on screen before its planned entrance")
                    if src["kind"] == "hold":
                        hold += step["end"] - step["start"]
                    if src["kind"] == "reaction" and step["end"] - step["start"] > 3:
                        speaking = any(line["start"] < step["end"] and line["end"] > step["start"]
                                       for line in (shot.get("dialogue") or []))
                        if not speaking:
                            penalties.append((step["end"] - step["start"] - 3,
                                              f"Give shot {key}'s long silent reaction a visible follow-through"))
                if len(timeline) > 1 and stages[0]["kind"] == "action" and timeline[0]["end"] > 2.5:
                    penalties.append((timeline[0]["end"] - 2.5, f"Give shot {key} a shorter first action"))
                if hold > 1.51:
                    penalties.append((hold - 1.5, f"Keep passive holds in shot {key} to 1.5 seconds in total"))
                if stages[0]["kind"] == "hold":
                    penalties.append((timeline[0]["end"], f"Begin shot {key} with visible movement or a reaction"))
                result.append(timeline)
            if penalties:
                usable.append((sum(cost for cost, _ in penalties), result))
                raise ValueError(" ".join(note for _, note in penalties))
            return result

        coverage = "through changes of camera position" if native_cuts else "in a continuous shared camera view"
        direction = (
            f"Direct physical timing for these shots {coverage}. Keep each existing "
            "beat's action, endpoints, causal order, visible actors, prop ownership and exact dialogue time. "
            "Keep the existing motion stages intact and in order. Adjust their end times and classify each "
            "as action, reaction or hold. The supplied descriptions already specify the physical action. "
            "A normal tap, glance, reach, lid lift or set-down takes "
            "about a second. Give its quick onset, readable contact and follow-through. Use realistic travel "
            "speed with footsteps and weight transfer. A held stare, waiting hand or unchanged pose is a hold. "
            "Keep those pauses brief when the existing stages allow it. Use the existing exact shot duration "
            "and write each end time in shot-local seconds. Return a JSON object indexed by shot number."
        )
        evidence = {"shots": [{key: shot[key] for key in ("number", "seconds", "cast", "start_state", "end_state",
                                                          "action", "motion", "dialogue", "prop_states") if key in shot}
                             for shot in shots]}
        stage_name = f"performance timing {keys[0]}–{keys[-1]}"
        try:
            timings = ask(complete, stage_name, direction, evidence, 1600, verify, metrics, checkpoint,
                          attempts=2, output_schema=schema)
        except StoryPlanError:
            if not usable:
                metrics.append({"stage": stage_name, "engine": "checkpoint", "adapter_verified": True,
                                "retained_directed_motion": [shot["number"] for shot in shots]})
                continue
            penalties, timings = min(usable, key=lambda item: item[0])
            metrics.append({"stage": stage_name, "engine": "checkpoint", "adapter_verified": True,
                            "timing_excess_seconds": penalties})
        for shot, timeline in zip(shots, timings, strict=True):
            shot["motion"] = timeline


def direction_from_beat(bible, scene, beat, previous):
    entering = previous is None or previous["location"] != scene["location"]
    speaking = any(not line["offscreen"] for line in beat["dialogue"] if isinstance(line, dict))
    show_detail = beat["prop_states"] and (previous is None or previous["camera"] != "detail")
    camera = "wide" if entering or speaking else "detail" if show_detail else "reaction"
    names = ", ".join(bible["cast"][key]["name"] for key in beat["cast"])
    location = bible["locations"][scene["location"]]
    subject = names or location["name"]
    framing = (f"{camera.capitalize()} coverage of {subject}. Establish {location['layout']} with the relevant "
               f"landmark visible. Stage this shot around this visible action: {beat['event']}. "
               "Keep the established screen direction through the result.")
    if previous is not None and framing == previous["framing"]:
        framing += f" Reframe to show the visible consequence: {beat['result']}."
    changes = [f"{bible['props'][key]['name']}: {pair['end']['state']}"
               for key, pair in beat["prop_states"].items() if pair["start"] != pair["end"]]
    ending = " ".join((beat["result"], *changes))[:1200]
    return dict(cast=beat["cast"], camera=camera, transition="opening" if previous is None else "cut",
                cut_reason="" if previous is None else scene["bridge"] if entering else beat["cause"][:460],
                framing=framing[:1200], camera_move="fixed", start_state=scene["entry"] if entering else previous["end_state"],
                end_state=ending, action=beat["event"], sound=location["ambience"],
                story_function=beat["result"], motion=[
                    f"Establish {subject[:250]} and the planned opening pose.", beat["event"][:380], beat["result"][:380],
                ])


def check_prop_visibility(shot, catalog, visible):
    motion = [row["description"] for row in shot["motion"]]
    visual = " ".join([shot[key] for key in ("framing", "start_state", "action", "end_state")] + motion)
    for key in catalog.keys() - visible.keys():
        name = catalog[key]["name"]
        matcher = re.escape(name) if re.search(r"[\u3040-\u9fff\uac00-\ud7af]", name) else rf"(?<!\w){re.escape(name)}(?!\w)"
        if re.search(rf"{matcher}|(?<!\w){re.escape(key)}(?!\w)", visual, flags=re.I):
            raise ValueError(f"Shot {shot['number']} visually describes {name}, which is off camera for this beat. "
                             "Describe the visible actors, surfaces and action without introducing that prop.")


def check_cast_visibility(shot, catalog):
    absent = catalog.keys() - set(shot["cast"])
    if not absent:
        return
    direction = [shot[key] for key in ("framing", "start_state", "end_state", "action")]
    direction.extend(row["description"] for row in shot["motion"])
    for entry in direction:
        for fragment in re.split(r"[,，。.;；]", entry):
            if re.search(r"off[- ]?screen|out of (?:the )?frame|outside the frame|画外|不入镜|不在画面", fragment, re.I):
                continue
            for key in absent:
                name = catalog[key]["name"]
                possession = (
                    rf"(?<!\w){re.escape(name)}['’]s\s+(?:face|eyes?|lips?|mouth|head|shoulders?|arms?|hands?|body|legs?|feet)\b"
                    rf"|{re.escape(name)}的(?:脸|眼|嘴|头|肩|手|臂|身体|腿|脚)"
                )
                if re.search(possession, fragment):
                    raise ValueError(f"Shot {shot['number']} puts a visible part of {name} in frame, "
                                     "but that actor is off camera. Show only the cast assigned to this shot.")


def direct_shots(complete, bible, durations, memory, shots, custody, metrics, *,
                 scene=None, next_scene=None, checkpoint=None, on_shot=None, first_slot=0, attempts=3, staged=False,
                 continuous=False, native_cuts=False, brief=None):
    scoped_actors = bible["cast"] if scene is None else {key: bible["cast"][key] for key in scene["cast"]}
    locations = bible["locations"] if scene is None else {scene["location"]: bible["locations"][scene["location"]]}
    visual_guide = dict(style=bible["style"], cast=scoped_actors, locations=locations, props=bible["props"])
    for slot, seconds in enumerate(durations[first_slot:], first_slot + 1):
        number = len(shots) + 1
        previous = {key: shots[-1][key] for key in ("location", "camera", "framing", "end_state")} if shots else None
        directed_opening = continuous and native_cuts
        if directed_opening and previous:
            previous["cast"] = shots[-1]["cast"]
        if previous and (previous_states := shots[-1].get("prop_states")):
            previous["prop_states_at_cut"] = {key: pair["end"] for key, pair in previous_states.items()}
        visual_plan = {
            "locked_guide": visual_guide, "shot_number": number, "seconds": seconds,
            "beat": bible["beats"][number - 1], "prop_custody": custody,
            "previous_shot": previous, "continuity_from_prior_plan": memory if not shots else None,
        }
        beat = visual_plan["beat"]
        beat_location = beat.get("location") if scene is None else None
        if beat_location:
            visual_plan["locked_guide"] = {**visual_guide, "locations": {beat_location: locations[beat_location]}}
        shape = SHOT_SHAPE
        instruction = ""
        if staged:
            instruction = (
                "Treat beat.prop_states as the complete list of catalog props visible in this shot. "
                "A catalog prop absent from this list stays off camera throughout the shot. "
                "Describe only the visible actors and items in the current camera's framing, start_state, "
                "action, motion and end_state. A reverse angle can hide a prop the previous camera saw. "
                "Preserve its world state and ownership while it is off camera. The beat's cast is the complete "
                "visible cast, including partial bodies and limbs. Frame the assigned on-camera speaker for dialogue. "
            )
        if scene is not None:
            visual_plan["scene"] = scene
            visual_plan["recent_coverage"] = [
                {key: shot[key] for key in ("camera", "framing", "story_function")}
                for shot in shots[-2:] if shot["scene"] == scene["number"]
            ]
            if next_scene and slot == len(durations):
                visual_plan["following_scene"] = {"place": bible["locations"][next_scene["location"]]["name"],
                                                  "entry": next_scene["entry"], "bridge": next_scene["bridge"]}
            shape = {key: value for key, value in SHOT_SHAPE.items() if key not in ("location", "props")}
            instruction = (
                "The location and visible prop handoff are already fixed in the scene and beat. Use the exact "
                "opening and closing prop states in the beat; show the visible change once at a named motion stage. "
                "Honor the scene's motivation and hold on the outcome when it pays off. After prop inserts, "
                "return to the actor or geography when it helps show who made the choice and its effect. "
                "Give a run of close views a specific reason grounded in the story. Use recent_coverage to "
                "maintain screen direction while changing the viewer's attention. "
            )
            if beat.get("scripted_direction"):
                instruction += (
                    "Use the beat's scripted_direction as the source for framing, action, and dialogue. "
                    "Keep the exact action in this shot and preserve the order of any actions described there. "
                )
        if continuous:
            cameras = (
                "Direct each cut as a new camera position within one shared physical layout. Keep the same "
                "landmarks, actors and object state through the cut. Maintain the action axis, eyelines and trajectory. "
                "Use wider framing for spatial orientation, choose an insert that shows the contact or revealed detail, "
                "and return to the responding actor when the result matters. Keep the speaking mouth in frame "
                "for its line. Use continuation for a beat where the camera stays in place. "
                if native_cuts else
                "All consecutive beats in the same place and time are generated from one fixed master viewpoint. "
                "The preceding actual last frame is the next first frame. Keep its camera height, axis, layout, "
                "actor positions and scale. Use a continuation for inherited framing. A detail or reaction cut "
                "should reveal a physical contact, a visible result or a change of attention clearly enough to "
                "motivate the next beat. Keep the needed hands, responding face and object inside the master "
                "so a closer view or checked alternate camera can cover that same movement. "
            )
            instruction += (
                cameras + "Write start_state before the new action, following the previous ending. Use a wide "
                "view when the actors travel or need both sides of the frame. Describe new entrances visibly from "
                "the edge of the existing frame. State who is visible as a full or partial figure after entering. "
                "Keep each continuing actor at their established side of the work area unless a visible action "
                "requires crossing. When one actor uses a single-person control, show the other actor's own gaze, "
                "support or reaction from their position. Give hands a visible wrist and a reachable target. "
                "Describe two to four stages with exact end times, beginning with an immediately legible movement. "
                "Finish a glance, reach, set-down or other short gesture in roughly a second of actual action. "
                "Pair it with a consequence, eyeline, response, dialogue or follow-through to fill the shot. "
                "If the preceding shot finished a task, the new beat begins with its consequence or a new necessary "
                "action. Only repeat a gesture when the repetition itself changes something the audience can see. "
                "Give no more than a brief anticipatory beat. Describe natural weight transfer and unstretched speech. "
            )
        if directed_opening:
            if slot == len(durations) and next_scene is None and not beat.get("scripted_direction"):
                instruction += (
                    "This is the final shot. Make the story's outcome readable in the last frame. If it continues "
                    "the same moment and location, begin at the preceding camera and choose continuation. A "
                    "single move may reveal the consequence while retaining the actors' positions and eyelines. "
                    "Hold on the consequence once it is visible. Follow any explicit ending view in creator_brief. "
                )
            if number < len(bible["beats"]) and (scene is None or slot < len(durations)):
                following = bible["beats"][number]
                if following.get("location") == beat.get("location"):
                    visual_plan["next_beat"] = {key: following[key] for key in ("event", "prop_states") if key in following}
            if previous and previous["camera"] in {"detail", "reaction"} and shots[-1]["transition"] != "time_jump":
                for earlier in reversed(shots[:-1]):
                    if earlier["location"] != previous["location"] or (
                            scene is not None and earlier.get("scene") != scene["number"]):
                        break
                    if earlier["camera"] == "wide":
                        visual_plan["earlier_wide_view"] = {
                            key: earlier[key] for key in ("framing", "cast", "end_state")
                        }
                        break
                    if earlier["transition"] == "time_jump":
                        break
            shape = {**shape, "opening_cast": ["C1"]}
            if brief:
                visual_plan["creator_brief"] = brief
            if "earlier_wide_view" in visual_plan:
                shape = {**shape, "reuse_wide_camera": False}
            instruction += (
                "List the people already visible before the first movement in opening_cast. This can be empty "
                "when everyone enters later. The cast includes everyone visible at any time in the shot. "
                "Follow any camera side specified in creator_brief. If reuse_wide_camera is requested, set it "
                "true only when the camera returns to the exact earlier_wide_view. For a new angle, set it false "
                "and preserve the physical locations of landmarks and people. Keep every occupant who stayed "
                "at their station. Start with the completed state from previous_shot. Show an actual "
                "reach or transfer if an object must move from a surface back into a hand. "
                "Use beat.prop_states as the physical checkpoints for start_state, every motion stage and end_state. "
                "Check the next beat before deciding where to end this action. If its contact happens after the cut, "
                "end this shot on the approach and leave that contact for the next camera. If contact is already "
                "complete, start the next shot with its result. Keep every visible hand attached to the correct actor, "
                "including in a detail shot. "
            )
        if number == 1 and isinstance(memory, dict) and memory.get("intentional_location_change"):
            instruction += (
                "This opening is in a new location with a new composition. Start with every locked_opening_cast "
                "member already visible, carrying the props assigned to them. Describe their starting positions "
                "in start_state. An arrival begins with the actors visible at the threshold and continues with "
                "a readable step into the space. Stage from the new camera and preserve the established identities. "
            )
        def verify(row):
            if scene is not None:
                if not set(row["cast"]) <= set(scene["cast"]):
                    raise ValueError("Use only cast IDs assigned to this scene")
                row = {**row, "location": scene["location"], "props": beat["props"]}
            else:
                row = dict(row)
                if continuous or beat["dialogue"] or "cast" not in row:
                    row["cast"] = beat["cast"]
                if beat_location:
                    row["location"] = beat_location
                elif len(locations) == 1:
                    row["location"] = next(iter(locations))
                if "prop_states" in beat:
                    row["props"] = beat["props"]
                elif not bible["props"]:
                    row["props"] = []
            if continuous:
                if not all(isinstance(stage, dict) for stage in row["motion"]):
                    raise ValueError("Specify exact motion stages with description and end in seconds")
                if previous is not None and previous["location"] == row["location"] and row["transition"] != "time_jump":
                    row = {**row, "transition": "match" if row["camera"] == "continuation" else "cut"}
            result, prop_custody = normalize_shot(
                row, bible, seconds, number, previous, custody,
                keep_cut_coverage=scene is not None or staged or continuous, allow_shared_framing=continuous)
            if directed_opening and "opening_cast" in row:
                first_people = row["opening_cast"]
                if (not isinstance(first_people, list) or any(not isinstance(key, str) for key in first_people)
                        or len(first_people) != len(set(first_people)) or not set(first_people) <= set(result["cast"])):
                    raise ValueError("Use opening_cast for actors already visible at the first frame")
                result["opening_cast"] = first_people
            if directed_opening and "earlier_wide_view" in visual_plan and "reuse_wide_camera" in row:
                reuse_camera = row["reuse_wide_camera"]
                if type(reuse_camera) is not bool or (reuse_camera and result["camera"] != "wide"):
                    raise ValueError("Use reuse_wide_camera only for a return to the earlier wide camera")
                result["reuse_wide_camera"] = reuse_camera
            if continuous and any(pair["start"] != pair["end"] for pair in beat.get("prop_states", {}).values()):
                opening_states = [result["start_state"]]
                if previous and row["location"] == previous["location"] and row["transition"] != "time_jump":
                    opening_states.append(previous["end_state"])
                ending = re.sub(r"[\W_]+", "", result["end_state"].casefold())
                if any(ending == re.sub(r"[\W_]+", "", state.casefold()) for state in opening_states):
                    raise ValueError(f"Shot {number} changes a prop. State the new visible condition at the end.")
            if staged:
                check_prop_visibility(result, bible["props"], beat["prop_states"])
                check_cast_visibility(result, bible["cast"])
            return result, prop_custody

        def verify_directed_shot(row):
            result, prop_custody = verify(row)
            verify_motion_progress(result["motion"])
            return result, prop_custody

        output_spec = {"shape": shape, "required_json_keys": list(shape)}
        if scene is not None or native_cuts:
            output_spec = {"required_json_keys": list(shape), "camera_values": ["wide", "reverse", "continuation",
                            "detail", "reaction"], "transition_values": ["cut", "match", "time_jump"]
                            if previous else ["opening"]}
            instruction += (
                "Use each required JSON key once. Write concrete actions, poses, blocking and sound from this "
                "specific beat. Use one to four motion objects, each with a description and an end time in seconds. "
                "Write each props entry with id, before, after and change. "
            )
        try:
            shot, custody = ask(complete, f"shot {number}", (instruction +
                "Direct exactly one shot for this story beat. Return a single JSON object with the requested fields, "
                "without a shots array or Markdown. Select each camera and transition from the listed choices. "
                "Use an establishing view when entering a space, and detail or reaction coverage to reveal information "
                "through action. Maintain screen direction, eyelines and approach direction across normal cuts. Give "
                "one purposeful camera move and one readable action, divided into up to four ordered visible stages. "
                "Each stage advances the action or shows its consequence. Describe each distinct physical contact once. "
                "When an actor inspects something whose condition matters to the next beat, make that result visible "
                "to the audience. Establish the actor’s gaze or contact, then show the thing from a plausible angle "
                "and return to a changed expression, decision or movement. Keep the actor’s position and prop "
                "ownership through this sequence. Give the result to the actor’s actual action in this scene. "
                "Use the approved medium and natural playback speed. Stage footfalls, weight shifts, hand contact, "
                "and follow-through at the moment the action happens. Let a quick gesture be quick and spend the rest "
                "of its time on the consequence or a specific reaction. Use deliberate camera motion or a stable view. "
                "When timing matters, write motion as objects with description and end (seconds from the start of "
                "the shot), ending the final stage exactly at the supplied seconds. "
                "Preserve the color, silhouette, size and distinctive detail of the same physical prop across cuts. "
                "When a prop's exact shape carries the story, give the close view its own cut and show the prop "
                "in that shot's opening composition. Establish any full-body travel in a separate shot. "
                "Use a face-and-hands composition when an actor speaks on screen. Save a hands-only insert for "
                "silent action or a voice explicitly heard offscreen. "
                "The framing must show the space, joints and objects needed to execute the action. If an actor walks "
                "or crosses a threshold in the beat, frame the walkable path and destination from the opening, with "
                "room for the actor's movement. Specify where the actor starts, travels and stops on screen. For a "
                "motivated cut that skips travel, compose the visible decision or result before the cut. "
                "Write start_state from the chosen camera: a close-up must open with the object or body part it frames. "
                "Preserve the prior physical state and positions through a change in framing. "
                "Keep each completed state change active in the new framing until a new action changes it. "
                "Carry its visible and audible consequences as well, including the light, reflection or sound "
                "from an offscreen fixture. Show contact with a control before its effect. "
                "Show the complete beat event and result within this shot, including the actors listed in the beat. "
                "If the beat calls for a handoff, show who reaches, takes possession and releases within this shot. "
                "Put each prop with the required ending owner. Frame the body part or expression named in any reaction "
                "so that the result is visible. "
                + ("Plan coverage from the same master view. " if continuous and not native_cuts else
                   "Give each cut genuinely different coverage while keeping the camera axis. ") +
                "During each on-screen line, frame the speaker's face and let the listener react without speaking. "
                "During voiceover, stage visible actors with closed lips. The beat supplies the spoken words. "
                "Use sound for the timing of ambience and physical effects. "
                "Use the location's room tone. If previous_shot exists and the story continues at the same location, "
                "carry its physical consequences into start_state. Reserve match for identical opening framing, with camera "
                "set to continuation. When the opening framing or angle already differs, use cut. "
                "Use opening only when previous_shot is null. Explain each later cut in cut_reason. "
                "Record which actor or location has each visible prop before and after the shot, using IDs. "
                "For each ID in the beat's prop_end, include a props row whose after value exactly matches that "
                "owner, including objects that visibly stay with a character. Show that closing state in frame. "
                "Honor the supplied prop_custody, even when an object was previously offscreen. Use the beat's language."
            ), {**visual_plan, **output_spec}, 1200, verify_directed_shot, metrics, checkpoint, attempts=attempts)
        except StoryPlanError:
            if scene is None:
                raise
            fallback = direction_from_beat(bible, scene, beat, previous)
            if continuous:
                fallback["motion"] = motion_timeline(fallback["motion"], seconds)
            shot, custody = verify(fallback)
            shot["direction_source"] = "approved_story_beat"
        if scene is not None:
            shot["scene"] = scene["number"]
        if "prop_states" in beat:
            shot["prop_states"] = beat["prop_states"]
        shots.append(shot)
        if on_shot is not None:
            on_shot(number)
    return custody



def assemble_plan(brief, bible, shots, *, memory=None):
    identity = " ".join(f"{c['name']}: {c['look']}, {c['wardrobe']}." for c in bible["cast"].values())
    room = " ".join(f"{r['name']}: {r['layout']}, {r['light']}." for r in bible["locations"].values())
    identity = identity or bible["style"]
    plan = dict(title=bible["title"], identity=identity, room=room, duration=sum(shot["seconds"] for shot in shots),
                shots=shots, case=dict(title=bible["title"], identity=identity, room=room, brief=brief), story=bible,
                stage_opening_for_action=True)
    if isinstance(memory, dict) and memory.get("locked_cast"):
        plan["continuing_cast"] = list(memory["locked_cast"])
    return plan
