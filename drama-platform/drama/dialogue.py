"""Validate and format timed dialogue for native audio-video generation."""

import re


DIALOGUE_LINE = {
    "speaker": "C1", "language": "Mandarin Chinese", "text": "exact spoken words",
    "start": 0.6, "end": 2.8, "delivery": "quiet and deliberate", "offscreen": False,
}
DIALOGUE_DIRECTION = (
    "If the brief calls for speech, write dialogue as timed lines, with a speaker key, spoken language, exact words, "
    "and start/end seconds relative to this shot. Keep the original wording and punctuation of supplied lines. "
    "Carry each speaker's voice across scenes. Stage enough time to speak naturally and allow a reaction. "
    "Keep each line within a single shot. Use offscreen=true for voiceover. If the brief calls for silence, or the "
    "beat needs no speech, use an empty dialogue array. List ambience and sound effects separately."
)


def silent_brief(brief):
    return bool(re.search(r"(?:无|没有|不加|不要(?:有)?)(?:对白|台词|对话)|\b(?:no|without) (?:dialogue|spoken lines)\b",
                          brief, re.IGNORECASE))


def normalize_lines(value, seconds, cast=None, onscreen=None):
    if value is None or value == "":
        return []
    if not isinstance(value, list):
        raise ValueError("Dialogue must be a list of timed lines")
    lines = []
    for row in value:
        if not isinstance(row, dict):
            raise ValueError("Each dialogue line must be an object")
        speaker, language, words = (row.get(key) for key in ("speaker", "language", "text"))
        if not isinstance(speaker, str) or not speaker.strip() or (cast is not None and speaker not in cast):
            raise ValueError("Use a known cast member for each speaker")
        if not isinstance(language, str) or not language.strip() or len(language) > 48 or re.search(r"[<>\[\]\n\r]", language):
            raise ValueError("Name the spoken language of each line")
        if not isinstance(words, str) or not words.strip() or len(words) > 500 or re.search(r"</?d(?:\s|>)", words, re.I):
            raise ValueError("Provide the exact words of each line without dialogue markup")
        start, end = row.get("start"), row.get("end")
        if (type(start) not in (int, float) or type(end) not in (int, float)
                or not 0 <= start < end <= seconds
                or (lines and start < lines[-1]["start"])):
            raise ValueError(f"Order dialogue by start time within the {seconds}-second shot")
        offscreen = row.get("offscreen", False)
        if type(offscreen) is not bool or not offscreen and onscreen is not None and speaker not in onscreen:
            raise ValueError("On-screen speakers must appear in the shot cast")
        delivery = row.get("delivery", "")
        if not isinstance(delivery, str) or len(delivery) > 180:
            raise ValueError("Use a short delivery description")
        lines.append(dict(speaker=speaker, language=language.strip(), text=words, start=start, end=end,
                          offscreen=offscreen, delivery=delivery.strip()))
    return lines


def speaker_ids(shots):
    speakers = dict.fromkeys(line["speaker"] for shot in shots if isinstance(shot.get("dialogue"), list)
                            for line in shot["dialogue"])
    return {speaker: f"S{index}" for index, speaker in enumerate(speakers, 1)}


def quoted_dialogue(brief, voices):
    by_name = {voice["name"].casefold(): key for key, voice in voices.items()}
    names = "|".join(re.escape(name) for name in sorted(by_name, key=len, reverse=True))
    speaker = rf"(?:(?P<actor>{names})\s*)?" if names else ""
    quote = r'(?:「[^」]+」|“[^”]+”|"[^"\n]+")'
    direct = speaker + rf'(?:说|问|答|回答|喊道|\b(?:says|asks|replies))\s*[:：]?\s*(?P<line>{quote})'
    required = {match.end(): (match["line"][1:-1], by_name.get((match.groupdict().get("actor") or "").casefold()))
                for match in re.finditer(direct, brief, re.IGNORECASE)}
    joined = rf'{quote}(?:\s*(?:、|，|,|和|与|以及|\band\b)\s*{quote})*'
    for group in re.finditer(rf'(?:台词|对白|\bdialogue)\s*(?:是|为)?\s*[:：]?\s*(?P<lines>{joined})',
                             brief, re.IGNORECASE):
        for match in re.finditer(quote, group["lines"]):
            required.setdefault(group.start("lines") + match.end(), (match[0][1:-1], None))
    return [required[index] for index in sorted(required)]


def verify_quoted_lines(brief, shots, voices):
    dialogue = iter(line for shot in shots for line in shot["dialogue"])
    for required, actor in quoted_dialogue(brief, voices):
        if not any(line["text"] == required and (actor is None or line["speaker"] == actor) for line in dialogue):
            raise ValueError(f"Preserve the supplied spoken line verbatim and in order: {required[:180]}")


def plan_voices(plan):
    if "story" in plan:
        return plan["story"]["cast"]
    case = plan["case"]
    voices = plan.get("voices", {})
    return {name: {"name": name, "voice": voices.get(name, "")}
            for name in dict.fromkeys(name for name in (case.get("lead"), case.get("helper"), *voices) if name)}


SPOKEN_AUDIO_DIRECTION = (
    "Keep the same speaker voice across this story. Speak each scripted line exactly once, in its assigned interval. "
    "Leave the rest of the take for reactions and non-vocal location sound. Lower the effects under each line. "
    "Render the words in the audio only. Keep the picture free of subtitles."
)


def environmental_sound(value):
    """Use physical ambience when a saved plan has untranslated sound notes."""
    if any(char.isalpha() and not char.isascii() for char in value):
        return "Low, steady room tone and soft synchronized movement sounds."
    return value


def remove_repeated_spoken_words(description, lines):
    """Keep delivery and motion, with the words supplied by the timed cue."""
    speech = r"(\b(?:says?|whispers?|asks?|replies|adds?|delivery of)\s*[:：]?\s*|(?:说|问|回答|说道)\s*[:：]?\s*)"
    for line in lines:
        text = line["text"].strip()
        spoken = r'["“「]' + re.escape(text) + r'["”」]'
        description = re.sub(speech + spoken, r"\1the scripted line", description, flags=re.IGNORECASE)
    return description


def dialogue_visual_text(description, lines):
    """Keep camera and performance cues while leaving the words in the timed speech."""
    for line in lines:
        words = line["text"].strip().rstrip(".?!。？！…")
        if not words:
            continue
        quoted = rf'["“「『‘]\s*{re.escape(words)}[.?!。？！…]*\s*["”」』’]'
        cjk = bool(re.search(r'[\u3400-\u9fff\u3040-\u30ff]', words))
        replacement = "说出对应的台词" if cjk else "the scripted line"
        prefix = r'(?:\s*[:：]\s*)?' if cjk else ""
        description = re.sub(prefix + quoted, replacement, description, flags=re.IGNORECASE)
    return description


def prepare_production_visuals(complete, plan, metrics, checkpoint=None, *, physical_support=False):
    """Prepare directions for the same take boundaries used by native rendering."""
    from .master_sequence import carries_prop_action, performance_groups

    directed = set()
    if physical_support:
        for take in performance_groups(plan, separate_wide_returns=True):
            if any(carries_prop_action(left, right) for left, right in zip(take, take[1:])):
                prepare_dialogue_visuals(complete, plan, metrics, checkpoint, shots=take,
                                         continuous=True, physical_support=True)
                directed.update(shot["number"] for shot in take if shot.get("sampling_visual"))
    prepare_dialogue_visuals(complete, plan, metrics, checkpoint,
                             shots=[shot for shot in plan["shots"] if shot["number"] not in directed])


def prepare_dialogue_visuals(complete, plan, metrics, checkpoint=None, *, shots=None, continuous=False,
                             physical_support=False):
    """Write visual directions separately from the words the model should speak."""
    from .stage3d import json_object
    from .story_plan import StoryPlanError, ask, text

    fields = ("framing", "camera_move", "start_state", "action", "end_state", "sound")
    output_fields = (*fields, "support") if physical_support else fields
    cjk = re.compile(r"[\u3400-\u9fff\u3040-\u30ff\uac00-\ud7af]")
    quoted = re.compile(r'["“”«»「」『』]|</?d\b', re.IGNORECASE)
    source = plan["shots"] if shots is None else shots
    if continuous:
        speech_shots = source
    else:
        speech_shots = [shot for shot in source if isinstance(shot.get("dialogue"), list) and shot["dialogue"]
                        and any(cjk.search(value) for value in [*(shot[key] for key in fields),
                                                               *(step["description"] for step in shot["motion"])])]
    line = {"type": "string", "minLength": 1, "maxLength": 460}
    for offset in range(0, len(speech_shots), 4):
        batch = {str(shot["number"]): shot for shot in speech_shots[offset:offset + 4]}
        spoken = any(shot.get("dialogue") for shot in batch.values())
        schema = json_object({key: json_object({**dict.fromkeys(output_fields, line),
            "motion": {"type": "array", "items": line, "minItems": len(shot["motion"]),
                       "maxItems": len(shot["motion"])}}) for key, shot in batch.items()})

        def verify(result):
            if result.keys() != batch.keys():
                raise ValueError("Keep the requested shot numbers")
            cleaned = {}
            for key, shot in batch.items():
                values = {field: text(result[key][field], field, limit=460) for field in output_fields}
                motions = [text(value, "visible motion", limit=460) for value in result[key]["motion"]]
                if any((spoken and cjk.search(value)) or quoted.search(value) for value in [*values.values(), *motions]):
                    raise ValueError("Describe visible direction in English without quotes or translations of speech")
                values["motion"] = [{**step, "description": value}
                                    for step, value in zip(shot["motion"], motions, strict=True)]
                cleaned[key] = values
            return cleaned

        evidence_fields = (*fields, "motion", "dialogue", "prop_states", "seconds")
        if continuous:
            evidence_fields += ("camera", "transition", "cast", "opening_cast", "location")
        evidence = {"assets": {key: asset["name"] for group in ("cast", "locations", "props")
                                 for key, asset in plan["story"][group].items()},
                    "shots": {key: {field: shot[field] for field in
                                    evidence_fields if field in shot}
                              for key, shot in batch.items()}}
        continuity = (
            " Describe the shots as consecutive views of the same performance where the plan joins them. "
            "Across a camera cut, keep the prior physical support and grip until the timed action changes them. "
            "Show the contact before the effect it causes. Put the camera close enough to read it. Write the "
            "motion in short concrete clauses with everyday speed, a clear release or stop, and a reaction. "
            "A detail view may show only the working hands while a speaker remains outside its crop. "
            "Keep planned moves and entrances visible, and carry the preceding end state into the next angle."
            if continuous else ""
        )
        if physical_support:
            continuity += (
                " In support, name the physical surface or hand carrying each important object's weight and the one "
                "moment, if any, when it changes. A prop owner denotes custody. A hand touching a handle or guiding "
                "an object may leave its base resting on the same surface. State the existing support affirmatively. "
                "In each motion clause describe an action on screen that produces the next visible state. Put "
                "fixed landmarks and body positions in the new camera's frame. Use plain concise English for all shots."
            )
        try:
            stage = "continuous performance direction" if continuous else "visual direction for dialogue"
            language = ("Write English visual descriptions without dialogue, quotations, or translations of dialogue. "
                        "Rewrite the camera, performance and ambience directions in concise English suitable for an "
                        "audiovisual model. " if spoken else
                        "Write concrete visual directions for a silent audiovisual sequence. Rewrite each beat to show "
                        "physical support, the point of contact, the reaction and the next camera position. ")
            translated = ask(complete, f"{stage} {next(iter(batch))}", (
                f"{language}Preserve the location, positions, eyelines, physical contact, camera movement "
                "and the number and order of motion stages. Refer to the supplied people and props by their IDs. "
                "During a line, describe the named actor's mouth and the listener's visible reaction. Treat the "
                "recorded start and end state of each prop as authoritative. If they are the same, keep that state "
                "through the final frame. When prose anticipates a later physical change, show the actor's "
                f"preparation with the object still supported.{continuity} Return exactly the requested fields."
            ), evidence, 480 + 340 * len(batch), verify, metrics, checkpoint, attempts=2, output_schema=schema)
        except StoryPlanError:
            continue
        for key, values in translated.items():
            batch[key]["sampling_visual"] = values


def spoken_cues(shot, voices, numbering, *, tagged=True):
    value = shot.get("dialogue")
    if not isinstance(value, list):
        return []
    lines = normalize_lines(value, shot["seconds"], voices)
    cues = []
    for line in lines:
        speaker = line["speaker"]
        identity = voices[speaker]
        tag = numbering[speaker]
        performance = ", ".join(filter(None, (identity.get("voice"), line["delivery"])))
        actor = f'{identity["name"]} ({tag})' + (f" ({performance})" if performance else "")
        verb = "says in an off-screen voiceover" if line["offscreen"] else "says with synchronized lip movement"
        words = (f'<d>[{line["language"]}] {line["text"]}</d>' if tagged else
                 f'in {line["language"]}, “{line["text"]}”')
        cue = (f'At {line["start"]:.3f}–{line["end"]:.3f} seconds, {actor} {verb}: '
               f'{words}')
        if line["offscreen"]:
            cue += " while their on-screen lips remain completely closed if visible"
        cues.append((line["start"], cue))
    return cues


def spoken_direction(shot, voices, numbering):
    cues = spoken_cues(shot, voices, numbering)
    if not cues:
        return ""
    return " " + " ".join(cue for _, cue in cues) + " " + SPOKEN_AUDIO_DIRECTION


def retained_dialogue(shot, start, end):
    value = shot.get("dialogue", [])
    if not isinstance(value, list):
        if value:
            raise ValueError("Time the legacy dialogue before trimming this shot")
        return []
    retained = []
    for line in normalize_lines(value, shot["seconds"]):
        if line["end"] <= start or line["start"] >= end:
            continue
        if line["start"] < start or line["end"] > end:
            raise ValueError("Move the edit point outside the spoken line")
        retained.append({**line, "start": round(line["start"] - start, 6), "end": round(line["end"] - start, 6)})
    return retained
