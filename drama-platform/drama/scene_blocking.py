"""Track actor stations in the set separately from the camera's crop."""

import re

from .story_plan import StoryPlanError, ask, text


FRAME_EXIT = re.compile(
    r"\b(?:out of (?:the )?(?:frame|shot|camera view)|(?:leaves|exits) (?:the )?(?:frame|shot))\b"
    r"|(?:离开|走出|退出)(?:画面|镜头)", re.IGNORECASE,
)


SET_EXIT = re.compile(
    r"\b(?:exits?\s+through|leaves?\s+through|exits?\s+the\s+(?:room|house|building|yard|set)|"
    r"leaves?\s+the\s+(?:room|house|building|yard|set)|(?:door|gate)\b.{0,26}\band\s+exits?)\b"
    r"|(?:出门离开|推门离开|离开房间|离开院子|走出房间|走出了门)", re.IGNORECASE,
)
MOVING_SET = re.compile(
    r"\b(?:(?:opens?|closes?|shuts?|locks?|unlatches?)\s+(?:\w+\s+){0,5}(?:door|gate|window|shutter|curtain)|"
    r"(?:door|gate|window|shutter|curtain)\s+(?:(?:then|slowly)\s+)?(?:opens?|closes?|shuts?|swings)|"
    r"(?:lamp|light|lighting)\b.{0,24}\b(?:turns? off|turns? on|switched off|switched on|goes out|disappears)|"
    r"(?:turns?|switches?)\s+(?:off|on)\s+(?:\w+\s+){0,4}(?:lamp|light|lights))\b"
    r"|(?:打开|关上|推开|拉开|关掉)(?:[\u3400-\u9fff]{0,4})?(?:门|窗|帘|灯)", re.IGNORECASE,
)


def location_runs(shots):
    runs = []
    for shot in shots:
        if (not runs or shot["location"] != runs[-1][-1]["location"]
                or shot["transition"] in {"opening", "time_jump"}):
            runs.append([])
        runs[-1].append(shot)
    return runs


def actions(shot):
    return [shot["action"], *(part["description"] for part in shot.get("motion", ()))]


def intentional_hold(shot):
    cue = re.compile(r"\b(?:motionless|statue[- ]still|perfectly still|deliberately still|freezes? in place|"
                     r"holds? (?:their|his|her) breath)\b|纹丝不动|完全静止|屏住呼吸|僵在原地|定格", re.I)
    return any(cue.search(line) for line in (*actions(shot), shot.get("end_state", "")))


def quoted_action(shot, evidence):
    def normalize(value):
        return " ".join(value.casefold().split())

    quote = normalize(evidence)
    significant = sum("\u3400" <= character <= "\u9fff" for character in quote)
    return (len(quote) >= 5 or significant >= 2) and any(quote in normalize(source) for source in actions(shot))


def placement(station, pose=None):
    return {"station": text(station, "physical station", limit=130),
            "pose": text(pose, "physical pose", limit=52) if pose is not None else None}


def resolve_blocking(raw, shots, actors, previous=None):
    """Use exact shot boundaries and change stations only during a scripted action."""
    if previous is None:
        if raw["initial"].keys() != set(actors):
            raise ValueError("Give an initial station or absence for every actor in this set")
        present = {actor: placement(**where) for actor, where in raw["initial"].items() if where is not None}
    else:
        present = previous.copy()
    drafts = raw["shots"]
    if drafts.keys() != {str(shot["number"]) for shot in shots}:
        raise ValueError("Give one blocking record for each requested shot")
    result = {}
    for shot in shots:
        key = str(shot["number"])
        item = drafts[key]
        before = present.copy()
        seen = set(before)
        changes = []
        for event in item["events"]:
            who, kind, place = event["actor"], event["change"], event["station"]
            pose = event["pose"]
            if who not in actors or kind not in ("enter", "leave", "move", "pose"):
                raise ValueError(f"Shot {key} has an unknown actor or movement")
            evidence = text(event["evidence"], "quoted movement")
            if not quoted_action(shot, evidence):
                raise ValueError(f"Shot {key}: quote the actual entrance, exit or travel from action or motion")
            # A character who is already present can enter the composition without entering the set.
            camera_only = bool(FRAME_EXIT.search(evidence))
            if (kind == "enter" and who in present) or (kind == "leave" and camera_only):
                continue
            if SET_EXIT.search(evidence) and not camera_only:
                kind = "leave"
            if kind == "pose" and (who not in present or pose == present[who]["pose"]):
                continue
            if who not in present and kind != "enter":
                raise ValueError(f"Shot {key}: {who} must be present to move, change pose or leave")
            if kind == "leave":
                del present[who]
                place, pose = None, None
            elif kind == "pose":
                if pose is None:
                    raise ValueError("Name the body's new pose after the scripted posture change")
                present[who] = placement(present[who]["station"], pose)
                place = None
            else:
                if place is None:
                    raise ValueError(f"Shot {key}: give {who} a destination station for the scripted {kind} "
                                     f"in {evidence!r}. Use leave if the actor exits the set.")
                present[who] = placement(place, pose if pose is not None else present.get(who, {}).get("pose"))
                seen.add(who)
            changes.append(dict(actor=who, change=kind, station=place, pose=pose, evidence=evidence))
        starting = set(shot.get("opening_cast", shot["cast"]))
        visible = set(shot["cast"])
        voices = offscreen_voices(shot)
        if starting - before.keys() - voices or visible - seen - voices:
            raise ValueError(f"Shot {key}: people already visible ({', '.join(sorted(starting - before.keys() - voices))}) "
                             "must already occupy their station. A reveal or a hand entering crop is not a scene entrance.")
        fixed_set, full_view = item["fixed_set"], item["full_view"]
        if type(fixed_set) is not bool or type(full_view) is not bool:
            raise ValueError("Report whether the set stays fixed and whether the wide shot covers the acting area")
        if any(MOVING_SET.search(line) for line in actions(shot)):
            fixed_set = False
        result[key] = {"before": before, "after": present.copy(), "events": changes,
                       "fixed_set": fixed_set, "full_view": full_view}
    return result


def offscreen_voices(shot):
    return {line["speaker"] for line in shot.get("dialogue") or () if isinstance(line, dict) and line.get("offscreen")}


def plan_blocking(complete, plan, metrics, checkpoint=None):
    """Allocate a compact, structured staging pass after the editorial plan."""
    from .stage3d import json_object

    runs = {}
    station = {"type": ["string", "null"]}
    initial = {"anyOf": [json_object({"station": {"type": "string"}, "pose": station}), {"type": "null"}]}
    for run in location_runs(plan["shots"]):
        actors = sorted({actor for shot in run for actor in shot["cast"]})
        if not actors:
            continue
        actor_field = {"enum": actors}
        required_text = {"type": "string", "minLength": 1}
        empty = {"type": "null"}
        place = plan["story"]["locations"][run[0]["location"]]
        names = {actor: plan["story"]["cast"][actor]["name"] for actor in actors}
        previous = None
        records = {}
        for begin in range(0, len(run), 6):
            batch = run[begin:begin + 6]
            rows = {}
            for shot in batch:
                evidence_field = {"enum": list(dict.fromkeys(actions(shot)))}
                variants = [
                    json_object({"actor": actor_field, "change": {"enum": kinds}, "station": place_field,
                                 "pose": pose_field, "evidence": evidence_field})
                    for kinds, place_field, pose_field in (
                        (["enter", "move"], required_text, station),
                        (["leave"], empty, empty),
                        (["pose"], empty, required_text),
                    )
                ]
                rows[str(shot["number"])] = json_object({
                    "events": {"type": "array", "items": {"anyOf": variants}, "maxItems": 10},
                    "fixed_set": {"type": "boolean"}, "full_view": {"type": "boolean"},
                })
            schema = json_object({
                **({"initial": json_object(dict.fromkeys(actors, initial))} if previous is None else {}),
                "shots": json_object(rows),
            })
            fields = ("number", "camera", "framing", "cast", "opening_cast", "start_state", "action", "end_state",
                      "motion", "dialogue")
            evidence = {"set": place, "actors": names, "inherited_stations": previous,
                        "shots": [{key: shot[key] for key in fields if key in shot} for shot in batch]}
            if previous is None and len(run) > len(batch):
                unseen = set(actors) - {who for shot in batch for who in shot["cast"]}
                later = []
                for shot in run[len(batch):]:
                    new = unseen.intersection(shot["cast"])
                    if new:
                        unseen -= new
                        later.append({"number": shot["number"], "actors": sorted(new),
                                      "action": shot["action"], "start_state": shot["start_state"]})
                    if not unseen:
                        break
                evidence["later_first_appearances"] = later
            direction = (
                "Block this uninterrupted scene in physical coordinates described relative to fixed named landmarks. "
                "Use actor IDs. The cast and opening_cast are camera visibility lists. A person revealed at a cut "
                "can already be seated in the set, out of the preceding frame. A cropped person remains at their "
                "station. Give each resident an initial station relative to landmarks and their opening body pose, "
                "for example {station:'chair at the counter nearest the entrance',pose:'seated'}. Use a null pose "
                "when it is unspecified, or a null initial entry for a person who has yet to enter this set. "
                "Use physical set coordinates through reverse angles. Give each resident a separate named station "
                "even in ensemble scenes. Add an event only for a scripted entrance, exit, move between "
                "stations, or substantial posture change such as sitting down, standing up, "
                "kneeling or rising. Gestures and looking around keep the same pose and station. For evidence, "
                "choose the complete action or motion entry showing the event. Moving to the edge of the frame is not an exit. "
                "An entrance or move must name a destination station. For a pose event give the new pose and a null "
                "station. For a departure both fields are null. Keep the existing state unless there is an event. "
                "Set fixed_set false if any door, window, fixture, large furniture or set lighting changes state "
                "during the action. Use true for unchanged architecture and lighting even when small props move. "
                "Set full_view true for a wide shot covering the established shared acting area, including a return "
                "to that master camera while following a single actor. Set it false for a selective composition that "
                "explicitly excludes a station or is aimed at a different part of the set. "
                "Use the supplied shot numbers. Keep all dialogue and the shot sequence as written."
            )
            try:
                batch_rows = ask(complete, f"set blocking {batch[0]['number']}", direction, evidence,
                                 2200, lambda raw: resolve_blocking(raw, batch, actors, previous),
                                 metrics, checkpoint, attempts=2, output_schema=schema)
            except StoryPlanError:
                # The checked prefix remains valid; later shots retain their original directions.
                break
            records.update(batch_rows)
            previous = batch_rows[str(batch[-1]["number"])]["after"]
        runs.update(records)
    if runs:
        plan["scene_blocking"] = runs


def apply_blocking(plan):
    """Materialize visible extras only in establishing views of the acting area."""
    ledger = plan.get("scene_blocking", {})
    if not ledger:
        return plan
    shots = []
    for shot in plan["shots"]:
        state = ledger.get(str(shot["number"]))
        if state is None:
            shots.append(shot)
            continue
        present = state["before"]
        enters = {event["actor"] for event in state["events"] if event["change"] == "enter"}
        opening = [key for key in shot.get("opening_cast", shot["cast"]) if key in present]
        cast = [key for key in shot["cast"] if key in present or key in enters]
        if shot["camera"] == "wide" and state["full_view"]:
            # A reverse or detail can legitimately hide stationary people.
            voices = offscreen_voices(shot)
            opening = list(dict.fromkeys([*opening, *(key for key in present if key not in voices)]))
            cast = list(dict.fromkeys([*cast, *opening]))
        shots.append({**shot, "cast": cast, "opening_cast": opening, "scene_blocking": state})
    return {**plan, "shots": shots}


def blocking_direction(plan, shot, *, opening=False):
    state = shot.get("scene_blocking")
    if state is None:
        return ""
    names = plan["story"]["cast"]
    visible = set(shot.get("opening_cast", shot["cast"]))
    notes = []
    for actor, place in state["before"].items():
        if actor in visible:
            pose = f" ({place['pose']})" if place["pose"] else ""
            notes.append(f"{names[actor]['name']} starts at {place['station']}{pose}.")
    if visible_rest := set(state["before"]) - visible:
        notes.append(
            "Crop outside the stations of " + ", ".join(names[actor]["name"] for actor in sorted(visible_rest))
            + "; they remain there outside this view. Keep any of their stations outside the visible frame."
        )
    if not opening:
        for actor, place in state["before"].items():
            if actor in visible and all(change["actor"] != actor or change["change"] == "pose"
                                        for change in state["events"]):
                notes.append(f"{names[actor]['name']} stays at {place['station']} for the take.")
        for event in state["events"]:
            actor = names[event["actor"]]["name"]
            if event["change"] == "leave":
                notes.append(f"Show {actor} physically leave the set during the scripted action.")
            elif event["change"] == "pose":
                notes.append(f"{actor} ends the scripted change {event['pose']} at the same station.")
            else:
                notes.append(f"Show {actor} travel to {event['station']} during the scripted action.")
    return " ".join(notes)
