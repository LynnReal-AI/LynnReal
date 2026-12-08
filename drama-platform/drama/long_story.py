"""Plan a longer film as causal scenes with a shared continuity record."""

import re
from collections import Counter
from math import ceil

from .creation import linked_opening
from .dialogue import DIALOGUE_DIRECTION, DIALOGUE_LINE, normalize_lines, quoted_dialogue, silent_brief, verify_quoted_lines
from .state import read, write
from .story_plan import (
    STORY_SHAPE, StoryPlanError, ask, assemble_plan, describe_shot, direct_shots, inherit_carried_props,
    inherit_cast, motion_timeline, normalize_beat, pace_coverage, text, track_props, verify_prop_location, visual_bible,
)

MAX_CREATION_SECONDS = 600
LONG_CREATION_SECONDS = 121

SCENE_SHAPE = {
    "title": "short scene title", "location": "L1", "cast": ["C1", "C2"],
    "entry": "what we see at the start", "goal": "what the protagonist wants here",
    "pressure": "what makes it difficult now", "choice": "what the protagonist does under pressure",
    "outcome": "what visibly changes because of that choice",
    "bridge": "how the viewer sees or hears why this scene follows the previous scene",
    "prop_exit": {"P1": {"owner": "C1", "state": "canonical physical state at the last shot"}},
}
BEAT_SHAPE = {
    "cause": "previous action or new information", "event": "a visible action a shot can express",
    "result": "what visibly changes", "seconds": 8, "dialogue": [DIALOGUE_LINE], "cast": ["C1"],
    "visible_props": ["P1"],
    "prop_changes": {"P1": {"owner": "C1", "state": "open and running", "action": "opens lid and starts mechanism"}},
}


def divide(seconds, count):
    return [seconds // count + (index < seconds % count) for index in range(count)]


def scene_timings(seconds):
    timings = []
    for length in divide(seconds, max(4, ceil(seconds / 42))):
        shots = divide(length, ceil(length / 7))
        # Allow a shorter reveal and a longer reaction without changing the scene duration.
        if len(shots) >= 3:
            transfer = min(2, shots[1] - 4)
            shots[1] -= transfer
            shots[-1] += transfer
        timings.append(shots)
    return timings


def scripted_scenes(brief, seconds):
    """Read a complete, numbered shot list with explicit shot durations."""
    heading = re.compile(r"\s*(?:第[一二三四五六七八九十百零\d]+场|scene\s+\d+\b)", re.I)
    shot = re.compile(
        r"\s*(?:(?:镜头|分镜|shot)\s*)?(\d{1,3})\s*[（(]\s*(\d{1,2})\s*(?:秒|s(?:ec(?:onds?)?)?)\s*[)）]\s*(\S.*)",
        re.I,
    )
    scenes, current, number = [], [], 1
    for line in brief.splitlines():
        match = shot.fullmatch(line)
        if match:
            if int(match[1]) != number or not 4 <= int(match[2]) <= 15:
                return None
            current.append({"number": number, "seconds": int(match[2]), "direction": match[3].strip()})
            number += 1
        elif heading.match(line) and current:
            scenes.append(current)
            current = []
    if current:
        scenes.append(current)
    if not scenes or sum(row["seconds"] for scene in scenes for row in scene) != seconds:
        return None
    return scenes


def normalize_prop_exit(raw, props, owners, scene):
    if not isinstance(raw, dict) or not raw.keys() <= props.keys():
        raise ValueError(f"Scene {scene} ends with an unknown prop")
    exit_snapshot = {}
    for key, end in raw.items():
        if end["owner"] not in owners:
            raise ValueError(f"Scene {scene} assigns {key} to an unknown owner")
        exit_snapshot[key] = {"owner": end["owner"], "state": text(end["state"], f"{key} closing state", limit=220)}
    return exit_snapshot


def advance_scene_outline(opening, closing, location, locations):
    changes = {key: {"start": opening[key], "end": state} for key, state in closing.items() if state != opening[key]}
    foreign = locations.keys() - {location}
    for key, pair in changes.items():
        for state in pair.values():
            if state["owner"] in foreign:
                place = state["owner"]
                raise ValueError(f"Remove the change to {key} from the prop_exit of {location} ({locations[location]['name']}). "
                                 f"It belongs in {place} ({locations[place]['name']}). Keep the prop unchanged while offscreen.")
    return {**opening, **closing}


def normalize_film(document, timings, *, memory=None):
    bible = visual_bible(document)
    inherit_cast(bible, memory)
    inherit_carried_props(bible, memory)
    owners = bible["cast"].keys() | bible["locations"].keys() | {"offscreen"}
    props = {}
    for row in document["props"]:
        key, owner = row["id"], row.get("owner", "offscreen")
        if owner not in owners:
            raise ValueError(f"{key} has an unknown initial owner")
        props[key] = {"owner": owner, "state": text(row["state"], f"{key} initial physical state", limit=220)}
    opening_owners = memory.get("locked_opening_prop_owners", {}) if isinstance(memory, dict) else {}
    for key, owner in opening_owners.items():
        if props.get(key, {}).get("owner") != owner:
            raise ValueError(f"{key} starts with {owner} in the approved preceding scene")
    rows = document["scenes"]
    if not isinstance(rows, list) or len(rows) != len(timings):
        raise ValueError(f"Provide exactly {len(timings)} scenes in playback order")
    scenes = []
    elapsed = 0
    scene_props = props
    for number, (row, durations) in enumerate(zip(rows, timings, strict=True), 1):
        location, cast = row["location"], row["cast"]
        if location not in bible["locations"] or not isinstance(cast, list) or not set(cast) <= bible["cast"].keys():
            raise ValueError(f"Scene {number} uses an unknown location or cast ID")
        fields = {key: text(row[key], f"scene {number} {key}", empty=key == "bridge" and number == 1, limit=420)
                  for key in ("title", "entry", "goal", "pressure", "choice", "outcome", "bridge")}
        if any(value.casefold().rstrip(".") == SCENE_SHAPE[key].casefold().rstrip(".") for key, value in fields.items()):
            raise ValueError(f"Scene {number} must express its actual entry, choice and outcome")
        exit_snapshot = normalize_prop_exit(row.get("prop_exit", {}), props, owners, number)
        scene_props = advance_scene_outline(scene_props, exit_snapshot, location, bible["locations"])
        duration = sum(durations)
        scenes.append(dict(fields, prop_exit=exit_snapshot, number=number, location=location, cast=list(dict.fromkeys(cast)),
                           start=elapsed, seconds=duration, shot_seconds=durations,
                           prior_outcome=scenes[-1]["outcome"] if scenes else None))
        elapsed += duration
    callback = {k: text(document["callback"][k], k, limit=380) for k in ("setup", "payoff")}
    bible.update(question=text(document["question"], "central dramatic question", limit=360),
                 hook=text(document["hook"], "opening hook", limit=360), callback=callback, initial_props=props)
    return bible, scenes


def normalize_scene_beats(document, bible, scene, incoming, *, silent=False):
    rows = document["beats"]
    slots = scene["shot_seconds"]
    count = len(slots)
    if not isinstance(rows, list) or len(rows) != count:
        raise ValueError(f"Scene {scene['number']} needs exactly {count} beats")
    durations = [row.get("seconds", default) for row, default in zip(rows, slots, strict=True)]
    if any(type(value) is not int or not 4 <= value <= 15 for value in durations) or sum(durations) != sum(slots):
        raise ValueError(f"Scene {scene['number']} must use {count} shots of 4–15 seconds totaling {sum(slots)} seconds")
    props = incoming.copy()
    beats = []
    for row, seconds in zip(rows, durations, strict=True):
        beat = normalize_beat(row, bible, seconds, silent=silent, template=BEAT_SHAPE)
        beat["seconds"] = seconds
        if not set(beat["cast"]) <= set(scene["cast"]):
            raise ValueError("Use cast IDs from this scene only")
        track_props(row, beat, props, {*scene["cast"], scene.get("location", "offscreen"), "offscreen"})
        if location := scene.get("location"):
            verify_prop_location(beat["prop_states"], location, bible["locations"])
        beats.append(beat)
    for key, required in scene["prop_exit"].items():
        if props[key] != required:
            raise ValueError(f"Scene {scene['number']} must leave {key} with {required['owner']} and state {required['state']!r}")
    return beats, props


def restore_scripted_actions(raw, source_shots, scene):
    """Recover missing action prose from a complete authored shot list."""
    rows = raw.get("beats")
    if not isinstance(rows, list) or len(rows) != len(source_shots):
        return raw
    repaired = []
    prior = scene.get("prior_outcome") or scene["entry"]
    for row, source in zip(rows, source_shots, strict=True):
        if not isinstance(row, dict):
            return raw
        fixed = dict(row)
        for key, fallback in (("cause", prior), ("event", source["direction"]), ("result", source["direction"])):
            supplied = row.get(key)
            if not isinstance(supplied, str) or supplied.strip().casefold().rstrip(".") in (
                "", BEAT_SHAPE[key].casefold().rstrip("."),
            ):
                fixed[key] = fallback
        repaired.append(fixed)
        prior = fixed["result"]
    return {**raw, "beats": repaired}


def check_plot(complete, stage, evidence, metrics, checkpoint):
    def verify(row):
        problems = row["blocking_issues"]
        if not isinstance(problems, list) or len(problems) > 3:
            raise ValueError("List up to three concrete blocking story problems")
        return [text(problem, "story issue", limit=300) for problem in problems]

    instruction = (
        "Review the proposed film or scene against the supplied brief and approved neighboring scenes. "
        "Look for an essential event missing, happening too early, or being repeated after it is resolved; "
        "an effect before its cause; a protagonist choice or required visible payoff that is missing; or a "
        "prop owner or physical state conflicting with an on-screen action. A prop cannot start with an "
        "action's result already true unless it is visibly undone first. If an object is inserted, placed, "
        "removed or handed over and stays there at the cut, its ending position and owner must reflect that. "
        "A temporary interaction that returns the object to the same position and holder can leave its state unchanged. "
        "When the sequence returns to an established wide view after an insert, its visible stations retain their "
        "occupants unless a planned movement or exit has changed their positions. "
        "Use the original brief as authority. Flag only concrete contradictions or essential omissions in "
        "the supplied unit. A motivated cut can skip routine travel if the prop, characters and reason for "
        "the new location carry through. Do not demand a separate shot of walking between scenes. When reviewing "
        "one scene, a later planned event is allowed to remain unresolved here. A request or command is spoken "
        "after its prerequisites and before the response it asks for. An action shown at the opening of the next "
        "scene satisfies that action once the preceding scene established its prerequisites. "
        "A next_scene containing only number, location and goal is an unpublished outline. Its opening is still "
        "editable and will begin from the validated result here. Flag events that violate the brief's required order. "
        "Return only valid JSON with blocking_issues, "
        "an array of zero to three short strings naming "
        "the exact conflicting moment and the correction. The empty array means the sequence is consistent."
        + (" Use authoritative_shots as the exact sequence and timing. It takes precedence over the outline. "
           "Consecutive shots can continue an ongoing action without repeating it." if "authoritative_shots" in evidence else "")
        + (" Check that a detachable part starts in the position it has before any scripted manipulation. "
           "If the parent object and the part are separate props, track the part's installation and removal "
           "under the part's ID; do not require the parent and part to describe conflicting states. "
           "Check the brief's full opening sequence before deciding which action has already happened."
           if "opening_prop_states" in evidence else "")
        + (" Resolve actor and prop IDs using cast_ids and prop_ids before comparing text with recorded state. "
           "These maps define identity throughout this unit. IDs never depend on screen position or order of "
           "appearance. Cite the event and the contradictory owner or state only after using those mappings."
           if "cast_ids" in evidence else "")
        + (" For this scene, use dialogue_order.already_spoken as the authoritative record of finished dialogue. "
           "Do not require those lines again or infer another occurrence from an outline or a referenced event. "
           "Use the actual dialogue arrays to determine which lines are spoken here. A line assigned to a "
           "later scene is allowed to remain unspoken here. Review the ordering of the events actually in this "
           "scene against the preceding approved beat."
           if "dialogue_order" in evidence else "")
    )
    schema = None
    if "offstage_at_first_scene" in evidence:
        from .stage3d import json_object

        schema = json_object({"blocking_issues": {"type": "array", "maxItems": 3,
                                                "items": {"type": "string", "minLength": 1, "maxLength": 200}}})
        instruction = (
            "Review the location of physical actions only. In the single proposed scene, identify an on-screen "
            "action or resulting physical state that requires interacting with an object listed as offstage here. "
            "Past events, the unresolved problem, and a plan for what to do next are allowed background. "
            "Objects may be talked about while offstage. A task assigned to a later location is outside this review. "
            "Name the offstage object and cite the conflicting action verbatim. Return JSON with blocking_issues, "
            "an array of up to three such conflicts. If all physical actions can occur here, return an empty array."
        )
    return ask(complete, f"{stage} review", instruction, {**evidence, "shape": {"blocking_issues": []}},
               480, verify, metrics, checkpoint, output_schema=schema)


def repair_film(draft, patch):
    replacements = patch.get("scenes", [])
    if not isinstance(replacements, list):
        raise ValueError("Scene corrections must be an array")
    scenes = list(draft["scenes"])
    for edit in replacements:
        number = edit["number"]
        if type(number) is not int or not 1 <= number <= len(scenes) or not edit.keys() <= SCENE_SHAPE.keys() | {"number"}:
            raise ValueError("Correct a listed scene and use the existing scene fields")
        current = scenes[number - 1]
        fields = {key: edit[key] for key in SCENE_SHAPE.keys() & edit.keys()}
        if "prop_exit" in fields:
            fields["prop_exit"] = {**current.get("prop_exit", {}), **fields["prop_exit"]}
        scenes[number - 1] = {**current, **fields}
    props = patch.get("initial_props", {})
    ids = {row["id"] for row in draft["props"]}
    if not isinstance(props, dict) or not props.keys() <= ids:
        raise ValueError("Use only existing prop IDs when correcting initial state")
    cards = [{**row, **{k: v for k, v in props.get(row["id"], {}).items() if k in ("owner", "state")}}
             for row in draft["props"]]
    replacement = {**draft, "scenes": scenes, "props": cards}
    if "callback" in patch:
        replacement["callback"] = patch["callback"]
    if replacement == draft:
        raise ValueError("Return the actual corrections to the conflicting fields")
    return replacement


def bind_prop_handoffs(plan):
    """Keep direct, visible transfers supported from the first grip to the last release."""
    story = plan["story"]
    for shot, beat in zip(plan["shots"], story["beats"], strict=True):
        actors = set(shot["cast"])
        pairs = [(key, item) for key, item in shot["props"].items()
                 if item["before"] != item["after"] and {item["before"], item["after"]} <= actors]
        if len(pairs) != 1:
            continue
        key, item = pairs[0]
        intent = f"{beat['event']} {item['change']}"
        indirect = r"\b(threw|throw(?:s|n|ing)?|toss(?:es|ed|ing)?|drop(?:s|ped|ping)?|snatch(?:es|ed|ing)?|slides?)\b"
        if re.search(indirect + r"|抛|掷|扔|失手|掉落|抢夺|夺走|推过桌", intent, flags=re.IGNORECASE):
            continue
        giver = story["cast"][item["before"]]["name"]
        receiver = story["cast"][item["after"]]["name"]
        prop = story["props"][key]["name"]
        if re.search(r"[一-鿿]", beat["event"]):
            action = f"{giver}把{prop}递给{receiver}。{receiver}握稳并托住它后，{giver}才松手。"
            motion = [
                f"{giver}一直握住并托着{prop}，把它递向伸手接取的{receiver}。",
                f"{receiver}的手确实接触并握紧{prop}，两人的手在交接点短暂同时支撑它。",
                f"{receiver}已独自托稳{prop}后，{giver}抽回手。画面停留在{receiver}稳稳持有的状态。",
            ]
            coverage = {"wide": "中广景", "reverse": "反打", "detail": "特写", "reaction": "近景"}
            framing = (f"{coverage.get(shot['camera'], '中景')}，让{giver}和{receiver}的手、{prop}及交接接触点同时入画。"
                       "保持人物站位和镜头轴线，完整看见接稳再松手。")
        else:
            action = f"{giver} hands {prop} to {receiver} and releases only after {receiver} has a secure grip."
            motion = [
                f"{giver} supports {prop} and offers it while {receiver} reaches toward it.",
                f"{receiver} closes their hand around {prop}; both people briefly support it.",
                f"{receiver} supports {prop} securely, then {giver} withdraws their hand. Hold on the settled pose.",
            ]
            framing = (f"{shot['camera'].capitalize()} coverage that shows both pairs of hands, {prop} and the point "
                       "of contact. Keep screen positions consistent through the grip and release.")
        if shot["transition"] != "match":
            shot["framing"] = framing
        shot.update(action=action, prompt=action, motion=motion_timeline(motion, shot["seconds"]),
                    handoff={"prop": key, "giver": item["before"], "receiver": item["after"]})
        item["change"] = action
        beat["event"] = action


def recurring_props(shots):
    appearances = {}
    for shot in shots:
        for key in shot["prop_states"]:
            appearances[key] = appearances.get(key, 0) + 1
    return [key for key, count in appearances.items() if count > 1]


def verify_long_plan(plan):
    shots, scenes = plan["shots"], plan["scenes"]
    if sum(len(scene["shot_seconds"]) for scene in scenes) != len(shots):
        raise ValueError("The storyboard is missing a planned shot")
    cursor = 0
    playhead = 0
    props = plan["story"]["initial_props"].copy()
    for scene in scenes:
        if scene["start"] != playhead:
            raise ValueError("Scene starts differ from the shot timeline")
        if scene["start_props"] != props:
            raise ValueError(f"Scene {scene['number']} changes property continuity at its entrance")
        for seconds in scene["shot_seconds"]:
            shot = shots[cursor]
            cursor += 1
            playhead += seconds
            describe_shot(shot, cursor)
            if (shot["number"], shot["scene"], shot["location"], shot["seconds"]) != (
                cursor, scene["number"], scene["location"], seconds
            ) or not 4 <= seconds <= 15:
                raise ValueError("Scene and shot timings disagree")
            if shot["motion"][0]["start"] != 0 or shot["motion"][-1]["end"] != seconds:
                raise ValueError("A shot has an incomplete motion timeline")
            dialogue = shot.get("dialogue")
            if isinstance(dialogue, list):
                normalize_lines(dialogue, seconds, plan["story"]["cast"], shot["cast"])
                if dialogue != plan["story"]["beats"][cursor - 1]["dialogue"]:
                    raise ValueError(f"Shot {cursor} changes the frozen dialogue")
            for key, pair in shot["prop_states"].items():
                if pair["start"] != props[key]:
                    raise ValueError(f"Shot {cursor} resets the physical state or owner of {key}")
                props[key] = pair["end"]
        if scene["end_props"] != props or any(props[key] != state for key, state in scene["prop_exit"].items()):
            raise ValueError(f"Scene {scene['number']} closes with the wrong property states")
    if playhead != plan["duration"]:
        raise ValueError("The film does not cover the requested timeline")


def repeated_prop_actions(shots):
    later_action, issues = {}, {}
    for shot in reversed(shots):
        key = re.sub(r"[\W_]+", "", shot["action"].casefold()), tuple(sorted(shot["cast"]))
        later = later_action.get(key)
        later_action[key] = shot
        if later is None:
            continue
        for prop, pair in shot["prop_states"].items():
            following = later["prop_states"].get(prop)
            if following is None or pair["start"] != pair["end"] or pair["end"] == following["end"]:
                continue
            first, last = shot["number"], later["number"]
            issues[first] = {"shot": first, "checkpoint": last, "conflict": (
                f"Shot {first} repeats the same result as shot {last} while {prop} is still in the earlier "
                f"state {pair['end']['state']!r}. Its later state is {following['end']['state']!r}."
            )}
            break
    return issues


def align_film_actions(complete, plan, metrics, checkpoint=None):
    """Resolve action descriptions that contradict the film's physical continuity."""
    from .stage3d import json_object

    shots = plan["shots"]
    fields = ("framing", "start_state", "action", "end_state")
    line = {"type": "string", "minLength": 1, "maxLength": 460}
    numbers = {"enum": [shot["number"] for shot in shots]}
    issue = json_object({"shot": numbers, "checkpoint": numbers, "conflict": line})
    issue_schema = json_object({"issues": {"type": "array", "maxItems": 6, "items": issue}})
    evidence = {
        "brief": plan["case"]["brief"],
        "props": {key: row["name"] for key, row in plan["story"]["props"].items()},
        "transitions": [{"shot": shot["number"], "prop": key, **pair}
                        for shot in shots for key, pair in shot["prop_states"].items()
                        if pair["start"] != pair["end"]],
        "shots": [{key: shot[key] for key in ("number", "location", "transition", "cast", "seconds", *fields,
                                               "motion", "prop_states", "dialogue")} for shot in shots],
    }

    def verify_issues(result):
        issues = {}
        for row in result["issues"]:
            number, checkpoint_number = row["shot"], row["checkpoint"]
            if type(number) is not int or number in issues or not 1 <= number <= len(shots):
                raise ValueError("Select each contradicting shot once")
            if type(checkpoint_number) is not int or not 1 <= checkpoint_number <= len(shots):
                raise ValueError("Use a real checkpoint shot")
            reason = text(row["conflict"], "physical continuity conflict", limit=460)
            if reason.casefold().strip(" .。") in (*fields, "motion", "prop_states", "dialogue"):
                raise ValueError("Describe the physical action and what should already have happened")
            issues[number] = {"shot": number, "checkpoint": checkpoint_number, "conflict": reason}
        return issues

    def verify_corrections(result):
        if result["corrections"].keys() != {str(number) for number in issues}:
            raise ValueError("Use exactly the affected shot numbers as correction keys")
        revised = {}
        for key, row in result["corrections"].items():
            number = int(key)
            original = shots[number - 1]
            if len(row["motions"]) != len(original["motion"]):
                raise ValueError(f"Keep the number of timed motion stages for shot {number}")
            replacement = {key: text(row[key], key, limit=460) for key in fields}
            replacement["motion"] = [
                {**motion, "description": text(description, "motion", limit=460)}
                for motion, description in zip(original["motion"], row["motions"], strict=True)]
            if any(value != original[key] for key, value in replacement.items()):
                revised[number] = replacement
        if not revised:
            raise ValueError("Write new actions for the documented physical conflicts")
        return revised

    issues = repeated_prop_actions(shots)
    try:
        diagnosed = ask(complete, "physical action conflicts", (
            "Audit the causal sequence of this film. The transitions table tells you exactly which shot first "
            "changes each property. For each transition, look back for earlier prose, motion or framing that "
            "already shows its result. Look ahead for text that shows that event happening a second time or "
            "restores a previous grip, position or prop condition. Read the motion descriptions and ending states "
            "as well as the action summaries. Give the exact "
            "shot containing the conflict and the checkpoint shot whose recorded action or state disproves it. "
            "Describe both events in one concrete sentence. Focus on the actions that materially change the story "
            "and its ending. Ignore cosmetic preferences and differences in framing. An empty issues array is "
            "appropriate when the sequence of physical events is consistent."
        ), evidence, 1050, verify_issues, metrics, checkpoint, attempts=2, output_schema=issue_schema)
        issues = {**diagnosed, **issues}
        if not issues:
            return []
        affected = []
        corrections = {}
        for item in issues.values():
            number = item["shot"]
            shot = shots[number - 1]
            count = len(shot["motion"])
            corrections[str(number)] = json_object({
                **{key: line for key in fields},
                "motions": {"type": "array", "minItems": count, "maxItems": count, "items": line},
            })
            affected.append({**item, **{key: shot[key] for key in ("location", "camera", "cast", "seconds",
                                                                   "story_function", "prop_states", "dialogue")},
                             "scene": plan["scenes"][shot["scene"] - 1]["title"],
                             "lead_in": shots[number - 2]["prop_states"] if number > 1 else {},
                             "following": shots[number]["prop_states"] if number < len(shots) else {},
                             "stage_times": [{"start": motion["start"], "end": motion["end"]}
                                             for motion in shot["motion"]]})
        correction_schema = json_object({"corrections": json_object(corrections)})
        revised = ask(complete, "physical action continuity", (
            "Write new staging for each listed shot from the locked before and after states. "
            "Continue a held object from the preceding physical position and "
            "keep preparation before contact, contact before release, and the outcome after it. Replace premature "
            "results with anticipation or a different reaction compatible with the actual state. Keep the final "
            "payoff at its recorded transition. When a prop's recorded state is unchanged, show what the actor "
            "does with it already in that state. An object held or in active use remains supported in the "
            "actor's grip through the closing frame until the ledger records it being put down. Preserve the "
            "story purpose, camera angle, visible cast, "
            "approved words and timing of dialogue, duration, and the number and order of timed motion stages. "
            "Use all of these constraints to write actual revised action, opening, closing, framing and motion text "
            "in the film's language. The prose in conflict describes the mistake to remove. Return only the "
            "replacement shots named in the input. Key the corrections by the supplied shot numbers."
        ), {"brief": evidence["brief"], "props": evidence["props"], "cast": plan["story"]["cast"],
            "locations": plan["story"]["locations"], "transitions": evidence["transitions"],
            "shots": affected}, 2800, verify_corrections, metrics, checkpoint, attempts=2,
                      output_schema=correction_schema)
    except StoryPlanError:
        metrics.append({"stage": "physical action continuity", "engine": "checkpoint",
                        "adapter_verified": True, "review_available": False})
        revised = {}
    findings = [{**item, "revised": number in revised} for number, item in issues.items()]
    if not revised:
        return findings
    previous = None
    for shot, beat in zip(shots, plan["story"]["beats"], strict=True):
        if change := revised.get(shot["number"]):
            shot.update(change, prompt=change["action"], last=change["end_state"])
            beat.update(event=change["action"], result=change["end_state"])
        if linked_opening(plan, shot, previous):
            shot["first"] = previous["end_state"]
            if shot["transition"] == "match":
                shot["start_state"] = shot["first"]
        elif shot["number"] in revised:
            shot["first"] = shot["start_state"]
        previous = shot
    return findings


def beats_from_scene_outline(scene):
    events = [scene["entry"], scene["choice"], scene["outcome"]]
    if len(scene["shot_seconds"]) == 4:
        events.insert(1, scene["pressure"])
    if len(events) != len(scene["shot_seconds"]):
        raise ValueError("The scene outline cannot cover the planned shot count")
    causes = [scene["prior_outcome"] or scene["goal"], *events[:-1]]
    return {"beats": [
        {"cause": cause, "event": event, "result": event, "dialogue": "", "cast": scene["cast"],
         "visible_props": list(scene["prop_exit"]), "prop_changes": {}}
        for cause, event in zip(causes, events, strict=True)
    ]}


def draft_beats_individually(complete, bible, scene, scene_input, metrics, checkpoint, *, silent=False):
    drafts = []
    carried = scene["start_props"]
    durations = scene["shot_seconds"]
    source = scene_input.get("source_shots")
    for index, seconds in enumerate(durations):
        final = index == len(durations) - 1
        one = {**scene, "shot_seconds": [seconds], "prop_exit": scene["prop_exit"] if final else {}}
        if source:
            focus = source[index]["direction"]
        elif index == 0:
            focus = scene["entry"]
        elif final:
            focus = scene["outcome"]
        elif index < len(durations) - 2:
            phase = ("Show a distinct preparation or reaction that sets up a test" if index == 1 else
                     "Carry out a specific test or uncover a distinct piece of evidence")
            focus = (
                f"{phase}. Develop the pressure through a new visible physical step: {scene['pressure']}. "
                "Keep the decision and its outcome for their own slots."
            )
        else:
            focus = scene["choice"]

        def validate(row):
            _, ending = normalize_scene_beats({"beats": [row]}, bible, one, carried, silent=silent)
            if source:
                verify_quoted_lines(focus, [{"dialogue": row.get("dialogue") or []}], bible["cast"])
            else:
                def event_signature(beat):
                    return tuple(re.sub(r"[\W_]+", "", beat[key].casefold()) for key in ("event", "result"))

                if any(event_signature(row) == event_signature(beat) for beat in drafts):
                    raise ValueError("The same event and result already occurred. Show its next physical consequence.")
            return row, ending

        draft, carried = ask(complete, f"scene {scene['number']} beat {index + 1}", (
            "Write exactly one visible beat in this scene for the given time slot. Return a JSON object "
            "with the required fields, not a beats array. Keep the supplied seconds for this slot. "
            "Begin at the preceding beat's visible result or "
            "the scene entry. When the focus contains a scripted shot, follow its action, framing and exact "
            "dialogue for this slot. Keep actions and lines from other slots out of this beat. "
            "Show one action, reaction or revelation that serves the focus. Name the visible change that "
            "allows the next beat to happen. A repeated gesture, discovery, or acknowledgement merely filmed "
            "from another angle will not fill a new slot. Use only the scene's cast and props. Use the carried property state until a "
            "visible action changes it. Every prop_changes entry must include owner, state and action, the "
            "physical action in this shot that causes the new state. Match the required ending state if specified. Put unchanged props "
            f"in visible_props only. {DIALOGUE_DIRECTION}"
        ), {
            **{key: value for key, value in scene_input.items() if key not in ("shape", "properties", "source_shots")},
            "slot": index + 1, "slot_count": len(durations), "seconds": seconds, "focus": focus,
            "previous_beat": drafts[-1]["result"] if drafts else scene_input["previous_beat"],
            "completed_actions_and_lines": [{"event": beat["event"], "dialogue": beat.get("dialogue")} for beat in drafts],
            "property_state": {key: value for key, value in carried.items()
                               if key not in scene_input.get("offstage_props", {})},
            "required_end_properties": one["prop_exit"],
            "required_json_keys": list(BEAT_SHAPE),
            "dialogue_line_shape": DIALOGUE_LINE,
            "prop_fields": {"visible_props": list(one["prop_exit"]), "prop_changes": {}},
            "required_prop_change_keys": ["owner", "state", "action"],
        }, 850, validate, metrics, checkpoint)
        drafts.append(draft)
    return {"beats": drafts}


def plan_treatment(complete, brief, memory, source, timings, metrics, checkpoint, creative_reply):
    film_shape = {key: value for key, value in STORY_SHAPE.items() if key != "beats"}
    film_shape.update(props=[{**STORY_SHAPE["props"][0], "owner": "C1", "state": "physical state at film opening"}],
                      hook="an opening visual that poses the question", question="the question the ending answers",
                      callback={"setup": "an early visible detail", "payoff": "how an action uses it to resolve the story"},
                      scenes=[SCENE_SHAPE])
    def verify_film(raw):
        draft = raw
        for attempt in range(3):
            result = normalize_film(draft, timings, memory=memory)
            problems = check_plot(complete, f"film {attempt + 1}",
                                  {"brief": brief, "treatment": draft, "opening_prop_states": result[0]["initial_props"],
                                   "cast_ids": {key: card["name"] for key, card in result[0]["cast"].items()},
                                   "prop_ids": {key: card["name"] for key, card in result[0]["props"].items()},
                                   "first_on_screen_event": result[1][0]["entry"]}, metrics, checkpoint)
            if not problems:
                raw.update(draft)
                return result
            if attempt == 2:
                raise ValueError(" ".join(problems))
            def validate_patch(patch):
                repaired = repair_film(draft, patch)
                normalize_film(repaired, timings, memory=memory)
                return repaired

            draft = ask(complete, f"film corrections {attempt + 1}", (
                "Repair only the reported story contradictions. Keep the existing scene order, camera-independent "
                "story, cast IDs, location IDs and all unaffected fields. Return a patch object with scenes (an "
                "array of objects giving scene number and only fields that change), optional initial_props "
                "(prop ID to corrected owner/state), and optional callback. If a later handoff needs an actor "
                "to hold the prop, set the previous prop_exit owner and show how that actor takes it in that "
                "scene's choice or outcome. Keep the entry, choice, outcome and matching prop_exit consistent. "
                "If review proposes an alternative that contradicts the brief, honor the brief and fix the cause."
            ), {"brief": brief, "treatment": draft, "blocking_issues": problems, "shape": {
                "scenes": [{"number": 2, "choice": "corrected visible action",
                            "prop_exit": {"P1": {"owner": "C2", "state": "corrected state"}}}],
                "initial_props": {"P1": {"owner": "C1", "state": "initial physical state"}},
            }}, 1300, validate_patch, metrics, checkpoint)

    return ask(complete, "film", (
        "Develop the brief as a continuous short film with a visual hook, escalating obstacles, a consequential "
        "protagonist choice and an earned ending. Make each scene the consequence of a previous choice, discovery "
        "or setback. An early visible detail must drive the ending. Establish identities, clothes, fixed landmarks, "
        "light and props once, using C, L and P IDs. Give visually distinct time states separate location IDs. "
        "Keep the same identity and key wardrobe throughout unless the brief requires a visible change. "
        "Preserve the actor IDs and complete visual cards in continuity.locked_cast when that record is supplied. "
        "For continuity.locked_carried_props, keep the object IDs, names, designs and opening owners. "
        "Give distinct characters distinguishable faces and silhouettes even when they share a uniform. "
        "Honor the requested medium: live action, Japanese animation, 3D character animation or game CG. "
        "Describe the photographic or animation medium, materials, light and texture. Keep performance, "
        "actor motion and shot coverage in the scene descriptions. In each location card include the visible "
        "landmarks of that set and its physical entrances. The interiors of adjoining spaces have their own "
        "location cards. "
        "Science fiction is a setting: keep whichever medium the brief specifies. "
        "For each story-critical prop lock its size, silhouette, material, color and visually identifying details "
        "that survive a change of owner, use, lighting, camera angle or room. Preserve the exact quantities and "
        "positions of any distinctive components specified in the brief. "
        "Give a fixed fixture its own prop ID when a change in its state matters to the story. A switched lamp, "
        "opened door or stopped machine belongs to its location. Track the fixture's state after the action "
        "and carry it across cuts, even when the fixture is offscreen. Tie dependent effects such as "
        "reflections, projected images and device noise to the fixture's state. "
        "A separately tracked part may begin attached to its parent object. Record its attachment, removal and "
        "return under that part's own ID. Keep the parent prop's state about its own position and condition. "
        "Give each prop its state immediately before the first visible action; a result goes in prop_exit at "
        "the scene where it occurs. Put only changed or story-critical props in each scene's prop_exit. "
        "Preserve the brief's order of turning points and show the pivot only in the assigned scene. "
        "Write each required line in the choice or outcome of its one intended scene, with the physical event "
        "that makes it possible. Reserve the spoken words and the resulting action for that scene. "
        "Bring the first visible difficulty into the opening action. Use movement to a connected work area, a "
        "different scale of action, or an effect seen elsewhere when the story calls for it. Honor a deliberate "
        "single-location brief. Bridge a move with the same carried object, movement direction or a heard event. "
        "Give each scene a visible change in a fact, relation or goal. Plan a clear view of each consequential "
        "contact or result, so the next shot can begin with its effect. "
        "Put the early setup in the first scenes and the payoff in the last scene. Music is null unless requested. "
        "Use the brief's language and give only a JSON object in the supplied shape. The scenes array must have "
        "exactly one entry per supplied scene duration, in order. Omit duration fields from the returned JSON."
    ), {"brief": brief, "scene_seconds": [sum(t) for t in timings], "continuity": memory, "shape": film_shape,
        **({"scripted_shot_numbers_by_scene": [[shot["number"] for shot in scene] for scene in source]} if source else {}),
        **({"creative_proposal": creative_reply} if creative_reply else {})},
        3900, verify_film, metrics, checkpoint)

def advance_props(states, beats):
    result = states.copy()
    for beat in beats:
        for key, pair in beat["prop_states"].items():
            if pair["start"] != result[key]:
                raise ValueError(f"The saved beat resets {key}")
            result[key] = pair["end"]
    return result


def verify_distinct_beats(beats):
    """Require a new event, line, or physical state change across beats."""
    seen = set()
    for index, beat in enumerate(beats, 1):
        action = (beat.get("location"), tuple(sorted(beat["cast"])),
                  *(re.sub(r"[\W_]+", "", beat[key].casefold()) for key in ("event", "result")),
                  tuple((line["speaker"], line["text"]) for line in beat["dialogue"]))
        state_changed = any(pair["start"] != pair["end"] for pair in beat["prop_states"].values())
        if action in seen and not state_changed:
            raise ValueError(f"Beat {index} repeats the exact same action and result: {beat['event'][:180]}. "
                             "Show the next visible consequence or a different physical step.")
        seen.add(action)


def validate_storyboard_prefix(board, seconds, source=None):
    """Check the normalized beats and shots written by the planner at its last save."""
    bible, scenes, shots = board["story"], board["scenes"], board["shots"]
    saved_beats = bible["beats"]
    if board["duration"] != seconds or sum(scene["seconds"] for scene in scenes) != seconds:
        raise ValueError("The saved storyboard has a different duration")
    if source and (len(source) != len(scenes) or any(
        [row["seconds"] for row in scripted] != scene["shot_seconds"]
        for scene, scripted in zip(scenes, source, strict=True)
    )):
        raise ValueError("The saved storyboard has a different source timeline")
    if len(shots) > len(saved_beats):
        raise ValueError("The saved storyboard is missing approved beats")
    states = bible["initial_props"].copy()
    offset = 0
    prefix = []
    for scene in scenes:
        lengths = scene["shot_seconds"]
        approved = saved_beats[offset:offset + len(lengths)]
        if not approved:
            break
        if len(approved) != len(lengths) or scene["start_props"] != states:
            raise ValueError("The saved scene has an incomplete approved beat list")
        if [beat["seconds"] for beat in approved] != lengths:
            raise ValueError("The saved beats disagree with their scene timing")
        if source:
            for beat, shot in zip(approved, source[scene["number"] - 1], strict=True):
                verify_quoted_lines(shot["direction"], [beat], bible["cast"])
        states = advance_props(states, approved)
        if any(states[key] != state for key, state in scene["prop_exit"].items()):
            raise ValueError("The saved beats disagree with their scene's closing state")
        visible = shots[offset:offset + len(lengths)]
        if visible:
            ending = advance_props(scene["start_props"], visible)
            prefix.append({**scene, "shot_seconds": lengths[:len(visible)], "end_props": ending,
                           "prop_exit": scene["prop_exit"] if len(visible) == len(lengths) else {}})
        offset += len(lengths)
    if offset != len(saved_beats):
        raise ValueError("The saved beats do not match the story")
    verify_long_plan({**board, "duration": sum(shot["seconds"] for shot in shots), "scenes": prefix})


def saved_storyboard(folder, seconds, source, memory=None):
    candidates = []
    for name in ("approved-storyboard.json", "workbench-plan.json"):
        try:
            board = read(folder / name)
            validate_storyboard_prefix(board, seconds, source)
            if not source:
                beats = board["story"]["beats"]
                offset = 0
                for scene in board["scenes"]:
                    ending = offset + len(scene["shot_seconds"])
                    if ending > len(beats):
                        break
                    try:
                        verify_distinct_beats(beats[offset:ending])
                    except ValueError:
                        board["story"]["beats"] = beats[:offset]
                        board["shots"] = board["shots"][:offset]
                        break
                    offset = ending
            prior_cast = board["story"]["cast"]
            prior_props = board["story"]["props"]
            checked = {"cast": dict(prior_cast), "props": dict(prior_props)}
            inherit_cast(checked, memory)
            inherit_carried_props(checked, memory)
            if checked["cast"] != prior_cast or checked["props"] != prior_props:
                continue
        except (FileNotFoundError, ValueError, KeyError, TypeError, IndexError):
            continue
        if board["story"]["beats"]:
            candidates.append(board)
    return max(candidates, key=lambda board: (len(board["shots"]), len(board["story"]["beats"])), default=None)


def repair_unapproved_scenes(complete, brief, bible, scenes, approved, metrics, checkpoint):
    """Reconcile neighboring outlines after a scene has exhausted its local repairs."""
    offset = 0
    prefix = 0
    for scene in scenes:
        offset += len(scene["shot_seconds"])
        if offset > len(approved):
            break
        prefix += 1
    if prefix == len(scenes):
        return None
    failed = checkpoint / f"scene-{scenes[prefix]['number']}-new-outline.repair.json"
    if not failed.is_file() or read(failed).get("round", 0) < 1:
        return None
    required = {scene["number"] for scene in scenes[prefix:]}
    fields = ("entry", "goal", "pressure", "choice", "outcome", "bridge")
    owners = bible["cast"].keys() | bible["locations"].keys() | {"offscreen"}
    actual_props = advance_props(bible["initial_props"], approved)
    first_place = scenes[prefix]["location"]
    offstage = {key: {**bible["props"][key], **row} for key, row in actual_props.items()
                if row["owner"] in bible["locations"].keys() - {first_place}}

    def verify(raw):
        replacements = raw["scenes"]
        if len(replacements) != len(required) or {row["number"] for row in replacements} != required:
            raise ValueError("Revise each unpublished scene once by its existing number")
        by_number = {row["number"]: row for row in replacements}
        rebuilt = list(scenes[:prefix])
        incoming = actual_props
        for scene in scenes[prefix:]:
            row = by_number[scene["number"]]
            details = {key: text(row[key], f"scene {scene['number']} {key}", empty=key == "bridge", limit=420)
                       for key in fields}
            exits = normalize_prop_exit(row.get("prop_exit", {}), bible["props"], owners, scene["number"])
            incoming = advance_scene_outline(incoming, exits, scene["location"], bible["locations"])
            rebuilt.append({**scene, **details, "prop_exit": exits,
                            "prior_outcome": rebuilt[-1]["outcome"] if rebuilt else None})
        if offstage:
            scene = {key: rebuilt[prefix][key] for key in ("entry", "choice", "outcome")}
            problems = check_plot(complete, f"remaining scene locations from {scenes[prefix]['number']}",
                                  {"scene": scene, "location": bible["locations"][first_place],
                                   "offstage_at_first_scene": offstage},
                                  metrics, checkpoint)
            if problems:
                raise ValueError(" ".join(problems))
        return rebuilt

    remaining = scenes[prefix:]
    if offstage:
        # Keep the failed scene's place and timeline, then generate fresh actions within that place.
        first = {key: scenes[prefix][key] for key in ("number", "location", "cast", "seconds", "shot_seconds")}
        remaining = [first, *remaining[1:]]
    evidence = {"brief": brief, "approved_previous_scene": scenes[prefix - 1] if prefix else None,
                "actual_opening": approved[-1]["result"] if approved else None,
                "already_spoken": [line["text"] for beat in approved for line in beat.get("dialogue", ())],
                "actual_props": actual_props, "cast": bible["cast"],
                "locations": bible["locations"], "props": bible["props"], "remaining": remaining,
                "offstage_props_at_first_scene": offstage,
                "conflicts": read(failed)["problems"],
                "shape": {"scenes": [{"number": scenes[prefix]["number"], **{key: SCENE_SHAPE[key] for key in fields},
                                      "prop_exit": SCENE_SHAPE["prop_exit"]}]}}
    return ask(complete, f"remaining scenes from {scenes[prefix]['number']}", (
        "Reconcile the outlines of these unpublished scenes. Keep their scene numbers, locations, cast, timing, "
        "and story obligations from the brief. Start with the last approved result and actual prop states. "
        "Resolve the reported contradictions across neighboring scenes. Assign each discovery, release or repair "
        "to one scene, then give the later scene its visible consequence. Assign the remaining quoted lines to "
        "a moment where their physical prerequisites are on screen. Include each verbatim in that scene's choice "
        "or outcome. The lines in already_spoken belong to the approved prefix. "
        "Match each physical action to its location. At a separate preparation location, depict the preparation "
        "there. For the first unpublished scene, remove each prop listed in offstage_props_at_first_scene from "
        "prop_exit and from physical actions in the entry, choice and outcome. Rewrite the choice as a concrete "
        "preparation possible at the given location. Resolve the original obstacle in its own later location, "
        "with a bridge that motivates that return. Omit prop_exit entries for props that stay unchanged. "
        "Each final prop state follows a shown action and belongs to its current holder or support. "
        "Return only JSON in the requested shape."
    ), evidence, 3000, verify, metrics, checkpoint, attempts=3)


def plan_long_story(complete, brief, seconds, memory, folder=None, *, creative_reply=None, continuous=False,
                    native_cuts=False):
    source = scripted_scenes(brief, seconds)
    timings = [[shot["seconds"] for shot in scene] for scene in source] if source else scene_timings(seconds)
    silent = silent_brief(brief)
    metrics = []
    checkpoint = None
    resumed = None
    repaired_outline = False
    if folder is not None:
        checkpoint = folder / "planning"
        checkpoint.mkdir(mode=0o700, exist_ok=True)
        resumed = saved_storyboard(folder, seconds, source, memory)
    if resumed:
        bible, scenes, shots = resumed["story"], resumed["scenes"], resumed["shots"]
        approved_beats = bible["beats"]
        metrics.append({"stage": "approved storyboard", "engine": "checkpoint",
                        "adapter_verified": True, "reused": True})
        if not source:
            try:
                revised = repair_unapproved_scenes(complete, brief, bible, scenes, approved_beats, metrics, checkpoint)
            except StoryPlanError:
                revised = None
            if revised:
                scenes = revised
                repaired_outline = True
    else:
        if folder is not None:
            write(folder / "progress.json", {"phase": "treatment"})
        bible, scenes = plan_treatment(complete, brief, memory, source, timings, metrics, checkpoint, creative_reply)
        shots, approved_beats = [], []
    bible["beats"] = []
    states = bible["initial_props"].copy()
    custody = {key: value["owner"] for key, value in states.items()}
    required_lines = [line for line, _ in quoted_dialogue(brief, bible["cast"])]

    def speech_key(line):
        return line.strip().rstrip("。！？，.!?,").casefold()

    line_counts = Counter(map(speech_key, required_lines))
    if resumed and not source and checkpoint is not None:
        covered = 0
        for current in scenes:
            count = len(current["shot_seconds"])
            if covered + count > len(approved_beats):
                failure = checkpoint / f"scene-{current['number']}-new-outline.repair.json"
                if (count > 3 and current["seconds"] <= 15 * (count - 1) and failure.is_file() and
                        any("repeats the exact same action and result" in problem
                            for problem in read(failure)["problems"])):
                    current["shot_seconds"] = divide(current["seconds"], count - 1)
                    repaired_outline = True
                    metrics.append({"stage": f"scene {current['number']} pacing", "engine": "checkpoint",
                                    "adapter_verified": True, "shot_seconds": current["shot_seconds"]})
                break
            covered += count
    shot_count = sum(len(scene["shot_seconds"]) for scene in scenes)
    def publish_board():
        if folder is not None and len(bible["beats"]) >= len(approved_beats):
            result = {"title": bible["title"], "duration": seconds, "story": bible, "scenes": scenes, "shots": shots}
            write(folder / "approved-storyboard.json", result)
            write(folder / "workbench-plan.json", result)

    if not resumed or repaired_outline:
        publish_board()

    def progress(number):
        if folder is not None:
            publish_board()
            write(folder / "progress.json", {"step": number, "steps": shot_count, "phase": "storyboard",
                                              "scene": scene["number"]})

    for scene in scenes:
        offset = len(bible["beats"])
        durations = scene["shot_seconds"]
        end = offset + len(durations)
        following = scenes[scene["number"]] if scene["number"] < len(scenes) else None
        if end <= len(approved_beats):
            beats = approved_beats[offset:end]
            before = states
            states = advance_props(states, beats)
            scene["start_props"], scene["end_props"] = before, states
            bible["beats"].extend(beats)
            already = min(len(shots), end) - offset
            for shot in shots[offset:offset + already]:
                custody.update({key: prop["after"] for key, prop in shot["props"].items()})
            if already < len(durations):
                custody = direct_shots(complete, bible, durations, memory, shots, custody, metrics, scene=scene,
                                       next_scene=following, checkpoint=checkpoint, on_shot=progress,
                                       first_slot=already, attempts=1 if source else 3, continuous=continuous,
                                       native_cuts=native_cuts,
                                       brief=brief if native_cuts and following is None else None)
            publish_board()
            continue
        if folder is not None:
            write(folder / "progress.json", {"phase": "storyboard", "scene": scene["number"],
                                              "step": len(shots), "steps": shot_count})
        future = [{key: later[key] for key in ("number", "location", "entry", "choice", "outcome", "bridge")}
                  for later in scenes[scene["number"]:]]
        spoken = [line["text"] for beat in bible["beats"] for line in beat["dialogue"]]
        reserved = {}
        for line in required_lines:
            if line_counts[speech_key(line)] == 1 and not any(
                    line in scene[key] for key in ("entry", "choice", "outcome", "bridge")):
                for later in future:
                    if any(line in later[key] for key in ("entry", "choice", "outcome", "bridge")):
                        reserved[line] = later["number"]
                        break
        spoken_counts = Counter(map(speech_key, spoken))
        foreign_locations = bible["locations"].keys() - {scene["location"]}
        available_props = {key: {**bible["props"][key], **value} for key, value in states.items()
                           if value["owner"] not in foreign_locations}
        scene_input = {
            "brief": brief, "scene": scene,
            "following_scenes": future,
            "dialogue_order": {"required": required_lines, "already_spoken": spoken, "reserved_for_later": reserved},
            "opening_hook": bible["hook"], "dramatic_question": bible["question"], "callback": bible["callback"],
            "cast": {key: bible["cast"][key] for key in scene["cast"]}, "location": bible["locations"][scene["location"]],
            "properties": available_props,
            "offstage_props": {key: bible["props"][key]["name"] for key in states.keys() - available_props.keys()},
            "previous_beat": bible["beats"][-1]["result"] if bible["beats"] else None, "shape": {"beats": [BEAT_SHAPE]},
        }
        fixed_shots = source[scene["number"] - 1] if source else None
        if fixed_shots:
            scene_input["source_shots"] = fixed_shots
        scene["start_props"] = states
        resume_outline = bool(resumed and not repaired_outline and not fixed_shots and checkpoint and
                              (checkpoint / f"scene-{scene['number']}-new-outline.repair.json").is_file())
        def verify_beats(raw, *, reconcile_exit=False):
            if fixed_shots:
                raw = restore_scripted_actions(raw, fixed_shots, scene)
            source_scene = {**scene, "prop_exit": {}} if reconcile_exit else scene
            result = normalize_scene_beats(raw, bible, source_scene, scene["start_props"], silent=silent)
            if not fixed_shots:
                verify_distinct_beats(result[0])
            if fixed_shots:
                for beat, shot in zip(result[0], fixed_shots, strict=True):
                    if beat["seconds"] != shot["seconds"]:
                        raise ValueError(f"Shot {shot['number']} must keep its scripted {shot['seconds']} seconds")
                    verify_quoted_lines(shot["direction"], [beat], bible["cast"])
                    beat["scripted_direction"] = shot["direction"]
            else:
                lines = [line["text"] for beat in result[0] for line in beat["dialogue"]]
                spoken_here = Counter(map(speech_key, lines))
                for line in reserved:
                    if spoken_here[speech_key(line)]:
                        raise ValueError(f"The line {line!r} belongs to scene {reserved[line]}, after its prerequisites")
                for line in required_lines:
                    key = speech_key(line)
                    if spoken_here[key] and spoken_counts[key] + spoken_here[key] > line_counts[key]:
                        raise ValueError(f"The scripted line {line!r} is being repeated")
                    if line_counts[key] == 1 and spoken_here[key] and line not in lines:
                        raise ValueError(f"Use the exact scripted words and punctuation: {line}")
            following = scenes[scene["number"]] if scene["number"] < len(scenes) else None
            earlier = scenes[scene["number"] - 2] if scene["number"] > 1 else None
            reviewed_scene = scene
            if reconcile_exit:
                reviewed_scene = {**scene, "prop_exit": {key: result[1][key] for key in scene["prop_exit"]}}
                if following is not None:
                    following = {key: following[key] for key in ("number", "location", "goal")}
            problems = check_plot(complete, f"scene {scene['number']}",
                                  {"brief": brief, "previous_scene": earlier, "approved_scene": reviewed_scene,
                                   "next_scene": following, "proposed_beats": raw,
                                   "previous_approved_beat": scene_input["previous_beat"],
                                   "dialogue_order": scene_input["dialogue_order"],
                                   "offstage_props": scene_input["offstage_props"],
                                   "cast_ids": {key: card["name"] for key, card in bible["cast"].items()},
                                   "prop_ids": {key: card["name"] for key, card in bible["props"].items()},
                                   **({"authoritative_shots": fixed_shots} if fixed_shots else {}),
                                   "prop_states_in_order": [b["prop_states"] for b in result[0]]}, metrics, checkpoint)
            if problems:
                raise ValueError(" ".join(problems))
            return result

        try:
            if resume_outline:
                raise StoryPlanError("The preceding repairs exhausted this outline")
            beats, states = ask(complete, f"scene {scene['number']}", (
                "Translate this approved scene into exactly one distinct on-screen beat per value in scene.shot_seconds. "
                "Those durations are starting points. Return integer seconds for each beat. Redistribute time while "
                "keeping each shot at 4–15 seconds and their sum equal to scene.seconds. Give a compact event such as "
                "a light changing, a latch snapping or a discrete gesture a short 4–6 second insert. Give longer beats "
                "to movement across a space, visible reactions, dialogue or establishing geography when they need time. "
                "Actions happen at natural playback speed. A quick touch or turn takes a fraction of the shot; "
                "show a reaction or result in the remaining time. Use plausible foot speed and physical contact. "
                "Follow the scene's cause, choice and outcome; each beat is the effect of the last and makes the next "
                "necessary. If source_shots are supplied, match each numbered shot's exact seconds, action and "
                "dialogue. Use each scripted action and line only in its assigned shot. Honor source_shots over "
                "any condensed description in the scene outline. Make the first beat visibly motivate the scene and the final beat show the outcome or "
                "prepare the bridge. When the next choice depends on what a character notices, let the preceding "
                "beat show that same object or visible result clearly before the character reacts. Keep the result "
                "with the beat that earns it. Use action, reaction or a new piece of information instead of repeating a beat. "
                f"{DIALOGUE_DIRECTION} List only the props visible in each beat. If a prop changes "
                "hands, position, condition or contents, include its owner and physical state after the beat and the visible action "
                "that makes this happen. For a prop that does not change, list it only in visible_props. "
                "Use the carried state unchanged until the action occurs. Include recurring objects in visible_props "
                "whenever they are in view, even when the story does not mention them. Match any final "
                "owner and state in prop_exit verbatim. Show a visible control action before its effect. Carry "
                "the resulting state and any dependent effects into the next beat. End this scene at its own outcome. "
                "Reserve the turning points, discoveries and quoted lines in following_scenes for those scenes. "
                "Use dialogue_order to keep lines already spoken out of this scene and keep future lines in reserve. "
                "Use only prop IDs from properties, the objects present in this location or carried by its actors. "
                "Leave offstage_props out of this scene's on-screen actions and visible_props. "
                "Answer with one JSON object in the supplied shape; the beats array must contain every beat in order."
            ), scene_input, 2800, verify_beats, metrics, checkpoint)
        except StoryPlanError:
            steady = all(states[key] == ending for key, ending in scene["prop_exit"].items())
            ending_scene = scene["number"] == len(scenes) and len(durations) in {3, 4}
            draft = None
            try:
                if resume_outline:
                    raise StoryPlanError("Resume the replacement outline from the approved boundary")
                if steady and ending_scene and silent and not fixed_shots:
                    draft = beats_from_scene_outline(scene)
                else:
                    draft = draft_beats_individually(
                        complete, bible, scene, scene_input, metrics, checkpoint, silent=silent)
                beats, states = verify_beats(draft)
            except ValueError as problem:
                stage = f"scene {scene['number']}"
                repair_input = {**scene_input, "draft": draft, "blocking_issues": str(problem)[:1500]}
                instruction = (
                    "Correct only the reported scene problems. Keep every shot slot, its time, the approved cast, "
                    "the incoming prop states, and the required closing prop states. Preserve script-supplied "
                    "actions, their order, and exact dialogue. If an action or line repeats, keep only the occurrence "
                    "assigned by the brief and put the originally scripted action or reaction in the other slot. "
                    "Perform each action only where it belongs. Return the full corrected beats array as JSON."
                )
                try:
                    if resume_outline:
                        raise StoryPlanError("Resume the replacement outline from the approved boundary")
                    beats, states = ask(complete, f"{stage} corrections", instruction, repair_input,
                                         3000, verify_beats, metrics, checkpoint)
                except StoryPlanError as exhausted:
                    def verify_rebuilt(raw):
                        owners = bible["cast"].keys() | bible["locations"].keys() | {"offscreen"}
                        original = scene["prop_exit"]
                        exits = normalize_prop_exit(raw["prop_exit"], bible["props"], owners, scene["number"])
                        try:
                            scene["prop_exit"] = exits
                            accepted, carried = verify_beats(raw, reconcile_exit=not fixed_shots)
                        finally:
                            scene["prop_exit"] = original
                        return accepted, carried, {key: carried[key] for key in exits}

                    try:
                        if resume_outline:
                            raise StoryPlanError("Resume the replacement outline from the approved boundary")
                        beats, states, scene["prop_exit"] = ask(complete, f"{stage} continuity repair", (
                            "Rebuild this scene from the source shots and the actual incoming prop states. "
                            "The persisted earlier scene and the original brief are fixed. Preserve the cast, "
                            "shot count, source timings and exact spoken words. Reconcile the scene outline's "
                            "proposed prop_exit with the last visible state produced by your beats. The accepted "
                            "visible prop changes determine the resulting state in an unscripted scene. If a prop "
                            "is a separately tracked part of another prop, track the attachment only on the part. "
                            "Return a JSON object with beats and prop_exit. Make changes visible on screen."
                        ), {**repair_input, "remaining_issues": str(exhausted)[:1500],
                            "incoming_props": available_props}, 3200, verify_rebuilt, metrics, checkpoint)
                    except StoryPlanError as blocked_repair:
                        if fixed_shots:
                            raise
                        from .stage3d import json_object

                        detail = {"type": "string", "minLength": 1, "maxLength": 320}
                        actor = {"enum": scene["cast"]}
                        place = {"enum": sorted({*scene["cast"], scene["location"], "offscreen"})}
                        prop_exit = json_object({"owner": place, "state": detail})
                        change = json_object({"owner": place, "state": detail, "action": detail})
                        def props_with(shape):
                            return {"type": "object", "properties": dict.fromkeys(available_props, shape),
                                    "additionalProperties": False}

                        cue = json_object({"speaker": actor, "text": detail,
                                           "language": {"type": "string", "minLength": 1, "maxLength": 48},
                                           "start": {"type": "number"}, "end": {"type": "number"},
                                           "delivery": {"type": "string", "maxLength": 180},
                                           "offscreen": {"type": "boolean"}})
                        beat_shape = json_object({"cause": detail, "event": detail, "result": detail,
                            "seconds": {"type": "integer", "minimum": 4, "maximum": 15},
                            "cast": {"type": "array", "items": actor}, "dialogue": {"type": "array", "items": cue},
                            "visible_props": {"type": "array", "maxItems": len(available_props),
                                              "items": ({"enum": list(available_props)} if available_props
                                                        else {"type": "string"})},
                            "prop_changes": props_with(change)})
                        keys = ("entry", "pressure", "choice", "outcome")
                        schema = json_object({"outline": json_object(dict.fromkeys(keys, detail)),
                            "beats": {"type": "array", "items": beat_shape, "minItems": len(durations),
                                      "maxItems": len(durations)}, "prop_exit": props_with(prop_exit)})

                        def verify_new_outline(raw):
                            revised = {key: text(raw["outline"][key], key) for key in keys}
                            original = {key: scene[key] for key in keys}
                            try:
                                scene.update(revised)
                                result = verify_rebuilt(raw)
                            finally:
                                scene.update(original)
                            return (*result, revised)

                        beats, states, scene["prop_exit"], outline = ask(complete, f"{stage} new outline", (
                            "Replace only the blocked scene's outline and beats. Continue from the actual last "
                            "approved action and prop states. Preserve required dialogue, people, location, total "
                            "time and shot count. Build a fresh causal chain that serves the brief, moving from "
                            "the incoming physical situation through a visible decision and its consequence. "
                            "Give each slot a distinct visible result and reveal the final outcome only once. "
                            "Treat the approved previous result as an accomplished fact. If it resolved the main "
                            "problem, show a new decision or meaningful consequence of success. Complete each "
                            "physical prerequisite before the action it enables. "
                            "End at a bridge to the next scene. Keep the discoveries, turning points and quoted "
                            "dialogue assigned to following_scenes in those scenes. "
                            "Plan a complete local objective using only incoming_props. An obstacle or landmark "
                            "in offstage_props remains in its own setting until a scene in that setting. "
                            "Use fixed tables and other furniture as stationary supports. Any change in props or "
                            "ownership must follow a shown action. Return outline with entry, pressure, choice "
                            "and outcome, plus beats and prop_exit."
                        ), {"brief": brief, "approved_previous_action": scene_input["previous_beat"],
                            "prior_scene_outcome": scene.get("prior_outcome"), "incoming_props": scene_input["properties"],
                            "cast": scene_input["cast"], "location": scene_input["location"], "shot_seconds": durations,
                            "following_scenes": scene_input["following_scenes"], "callback": bible["callback"],
                            "dialogue_order": scene_input["dialogue_order"],
                            "offstage_props": scene_input["offstage_props"],
                            "remaining_conflicts": str(blocked_repair)[:1500]},
                            4200, verify_new_outline, metrics, checkpoint, output_schema=schema)
                        scene.update(outline)
        bible["beats"].extend(beats)
        durations = scene["shot_seconds"] = [beat["seconds"] for beat in beats]
        scene["end_props"] = states
        if following is not None and not source:
            following["prior_outcome"] = beats[-1]["result"]
        publish_board()
        custody = direct_shots(complete, bible, durations, memory, shots, custody, metrics,
                               scene=scene, next_scene=following, checkpoint=checkpoint, on_shot=progress,
                               attempts=1 if source else 3, continuous=continuous, native_cuts=native_cuts,
                               brief=brief if native_cuts and following is None else None)
        publish_board()

    verify_quoted_lines(brief, shots, bible["cast"])
    plan = assemble_plan(brief, bible, shots, memory=memory)
    plan.update(scenes=scenes, end_props=states, prop_reference_ids=recurring_props(shots))
    bind_prop_handoffs(plan)
    if continuous:
        plan["continuous_coverage"] = True
        if native_cuts and not source:
            align_film_actions(complete, plan, metrics, checkpoint)
        pace_coverage(complete, plan, metrics, checkpoint, native_cuts=native_cuts)
    verify_long_plan(plan)
    return plan, metrics
