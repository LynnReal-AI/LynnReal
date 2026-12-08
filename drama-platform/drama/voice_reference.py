"""Create and bind one reusable voice reference per speaking character."""
import json
import math
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import wave

from .dialogue import normalize_lines
from .story_plan import ask, text


def verified_dialogue_reference(source, shot, output, ffmpeg, *, cast):
    recording, _ = verified_dialogue_take(source, [shot], output, ffmpeg, cast=cast)
    return recording


def verified_dialogue_take(source, shots, output, ffmpeg, *, cast):
    """Extract the complete, verified speaking interval of a native take."""
    from .creation import media_hash
    from .state import read, write

    clip = source / "video.mp4"
    audit = source / "dialogue-audit.json"
    plan = source / "SHOT_PLAN.json"
    spoken = [index for index, shot in enumerate(shots) if shot.get("dialogue")]
    if not (spoken and clip.is_file() and audit.is_file() and plan.is_file()):
        return None, None
    interval = shots[spoken[0]:spoken[-1] + 1]
    seconds = sum(shot["seconds"] for shot in interval)
    approved = read(plan)
    source_cast = approved.get("story", {}).get("cast", {})
    if any(source_cast.get(row["speaker"]) != cast[row["speaker"]]
           for shot in interval for row in shot.get("dialogue", ())):
        return None, None
    enrolled = {row["shot"]: row for row in read(audit) if row.get("verbatim") is True}

    def audited(observed, wanted, offset):
        lines = wanted.get("dialogue") or []
        if observed["seconds"] != wanted["seconds"] or (observed.get("dialogue") or []) != lines:
            return False
        if not lines:
            return True
        receipt = enrolled.get(observed["number"], {})
        return receipt.get("expected") == lines and receipt.get("offset") == offset

    matches = []
    original = approved["shots"]
    offset = 0
    for index, first in enumerate(original):
        window = original[index:index + len(interval)]
        if len(window) < len(interval):
            break
        check_offset = offset
        for observed, wanted in zip(window, interval, strict=True):
            if not audited(observed, wanted, check_offset):
                break
            check_offset += observed["seconds"]
        else:
            matches.append(offset)
        offset += first["seconds"]
    if len(matches) != 1:
        return None, None
    start, = matches
    window = {"start_frame": 24 * sum(shot["seconds"] for shot in shots[:spoken[0]]), "frames": seconds * 24}
    spec = {"source_sha256": media_hash(clip), "audit_sha256": media_hash(audit), "seconds": seconds,
            "start_seconds": start}
    stamp = output.with_suffix(".json")
    if stamp.is_file() and output.is_file():
        previous = read(stamp)
        if all(previous.get(key) == value for key, value in spec.items()) and previous.get("sha256") == media_hash(output):
            return output, window
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".dialogue-", dir=output.parent) as temp:
        pending = Path(temp) / output.name
        subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-ss", str(start), "-i", str(clip), "-t", str(seconds),
                        "-map", "0:a:0", "-c:a", "pcm_s16le", "-ar", "24000", str(pending)],
                       check=True, capture_output=True, timeout=30)
        pending.replace(output)
    write(stamp, {**spec, "sha256": media_hash(output)})
    return output, window


def dialogue_reference_caption(caption):
    visual, ambience = caption.split("\n\noverall_soundscape: ", 1)
    visual = visual.removeprefix("integrated_multimodal_description: ")
    return (
        "subject_definitions: <Picture 1> shows the exact opening composition and actor positions. "
        "<Audio 1> contains the recorded lines and how each voice delivers them.\n\n"
        "summary: [reference generation + audio reference] Stage the scripted dialogue over this action.\n\n"
        "retention_analysis: <Picture 1> ([Shot 1] first frame): fully_preserved. Retain the established set, "
        "positions and lighting. <Audio 1>: partially_copy - preserve each voice and the complete wording of the "
        "recorded lines. Align each actor's mouth movement with their own words.\n\n"
        f"detailed_description: {visual}\n\n"
        f"overall_soundscape: The dialogue follows <Audio 1>. {ambience}"
    )


def rehearsal_lines(complete, plan, metrics, checkpoint):
    from .stage3d import json_object

    speakers = {}
    for shot in plan["shots"]:
        for line in normalize_lines(shot.get("dialogue"), shot["seconds"], plan["story"]["cast"]):
            speakers.setdefault(line["speaker"], line["language"])
    if not speakers:
        return {}
    voices = plan["story"]["cast"]
    used_dialogue = {line["text"] for shot in plan["shots"] for line in (shot.get("dialogue") or [])}

    def validate(raw):
        lines = raw["rehearsals"]
        if set(lines) != set(speakers):
            raise ValueError("Write one rehearsal for each speaker ID")
        accepted = {key: {"language": language, "line": text(lines[key], "voice rehearsal", limit=95)}
                    for key, language in speakers.items()}
        if any(entry["line"] in used_dialogue or "<d>" in entry["line"] or "</d>" in entry["line"]
               for entry in accepted.values()):
            raise ValueError("Write distinct rehearsal words without speech markup")
        for key, entry in accepted.items():
            words = entry["line"]
            letters = sum(letter.isalnum() for letter in words)
            ideographs = len(re.findall(r"[\u3400-\u9fff\u3040-\u30ff\uac00-\ud7af]", words))
            if letters < (10 if ideographs * 2 >= letters else 18):
                raise ValueError(f"Rehearsal {key} needs a complete sentence with enough voiced words for a voice reference")
            entry["sample_seconds"] = 6
        return accepted

    return ask(complete, "voice rehearsals", (
        "Write a complete dry recording sentence for each speaker, in that speaker's language. "
        "Aim for about four seconds at the character's natural pace, with a range of natural vowels, "
        "consonants and a characteristic cadence. Write new words distinct from every "
        "line in the film. The recordings will establish the voice, so avoid performance "
        "instructions in the spoken words. Return only the supplied JSON shape."
    ), {"speakers": {key: {"name": voices[key]["name"], "voice": voices[key].get("voice", ""), "language": value}
                    for key, value in speakers.items()},
        "dialogue": sorted(used_dialogue),
        "shape": {"rehearsals": {key: "verbatim words" for key in speakers}}},
        min(1800, 160 + len(speakers) * 110), validate, metrics, checkpoint,
        output_schema=json_object({"rehearsals": json_object({key: {"type": "string"} for key in speakers})}))


def rehearsal_prompt(actor, rehearsal):
    end = "5.15" if rehearsal.get("sample_seconds") else "3.65"
    return (
        "integrated_multimodal_description: [Shot 1] A single locked portrait against a white studio wall. "
        f"{actor['name']} is alone, with voice timbre and cadence {actor.get('voice', '')}. "
        f'From 0.35 to {end} seconds the person speaks naturally, <d>[{rehearsal["language"]}] '
        f'{rehearsal["line"]}</d> with synchronized lips. After the line, remain silent. '
        "An isolated close-microphone voice, no background voices.\n\noverall_soundscape: "
        "Dry isolated voice in a silent recording room.\n\nnon_diegetic_music: None"
    )


def revise_rehearsal(store, directory, owner, actor, rehearsal, *, defer):
    from time import monotonic, sleep

    from .production import defer_review
    from .stage3d import json_object
    from .state import read, write

    cjk = re.compile(r"[\u3400-\u9fff\u3040-\u30ff\uac00-\ud7af]")
    use_cjk = bool(cjk.search(rehearsal["line"]))
    prompt = (
        f"Write a new dry voice-test line in {rehearsal['language']} for an actor with this vocal quality: "
        f"{actor.get('voice', '')}. The previous line was too short in the recording. Use everyday words. "
        "Write two complete sentences with varied vowels and one natural pause. Aim for four seconds of audible "
        f"speech at an even pace. Use {'18 to 24 written characters excluding punctuation' if use_cjk else '9 to 14 words'}. "
        f"Do not reuse this line or include directions: {rehearsal['line']}"
    )
    for attempt in range(1, 4):
        prefix = "rehearsal-revision-job" if attempt == 1 else f"rehearsal-revision-job-{attempt}"
        ticket = directory / f"{prefix}.json"
        if ticket.is_file():
            target = store.folder(read(ticket)["id"])
            if not target.is_dir():
                ticket.unlink()
        if not ticket.is_file():
            request = {"kind": "llm", "operation": "chat", "prompt": "Revise the actor voice rehearsal", "max_tokens": 200,
                       "messages": [{"role": "user", "content": prompt}],
                       "output_schema": json_object({"line": {"type": "string", "minLength": 20 if use_cjk else 38}})}
            row = store.new(owner, request, [], cost=0)
            write(ticket, {"id": row["id"]})
            target = store.folder(row["id"])
        if defer:
            defer_review(target)
        deadline = monotonic() + 180
        while monotonic() < deadline:
            status = read(target / "state.json")["status"]
            if status == "done":
                reply = json.loads(read(target / "plan.json")["text"])
                line = text(reply["line"], "rehearsal revision", limit=110)
                enough = len(cjk.findall(line)) >= 18 if use_cjk else len(line.split()) >= 9
                if enough and line != rehearsal["line"] and "<" not in line and ">" not in line:
                    return {**rehearsal, "line": line}
                break
            if status in {"failed", "canceled"}:
                break
            sleep(2)
    raise ValueError("The planner has not produced a usable revised voice rehearsal")


def extract_reference(ffmpeg, clip, output, *, extended=False):
    from array import array

    with TemporaryDirectory(dir=output.parent, prefix=".voice-") as scratch:
        path = Path(scratch) / "voice.wav"
        duration = "4.8" if extended else "3.5"
        subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-y", "-i", str(clip), "-map", "0:a:0",
                        "-ss", "0.25", "-t", duration, "-ac", "2", "-ar", "32000", "-c:a", "pcm_s16le",
                        str(path)], check=True, timeout=30)
        with wave.open(str(path), "rb") as stream:
            samples = array("h", stream.readframes(stream.getnframes()))
        if len(samples) < 64000 or math.sqrt(sum(x * x for x in samples) / len(samples)) < 24:
            raise ValueError("The synthesized rehearsal has no usable speech signal")
        if extended:
            window = 3200  # One 50 ms stereo window at 32 kHz.
            energy = [math.sqrt(sum(x*x for x in samples[offset:offset + window]) / window)
                      for offset in range(0, len(samples) - window + 1, window)]
            floor = max(96, .06 * max(energy))
            if sum(level >= floor for level in energy) < 32:
                raise ValueError("The reference needs at least 1.6 seconds of audible voice")
        path.replace(output)


def voice_bindings(plan, shot, paths, numbering):
    ids = dict.fromkeys(row["speaker"] for row in normalize_lines(
        shot.get("dialogue"), shot["seconds"], plan["story"]["cast"]))
    if len(ids) > 3:
        raise ValueError("Stage a maximum of three speaking voices in one shot")
    return [(paths[key], f"the voice timbre, accent and cadence of "
                         f"{plan['story']['cast'][key]['name']} ({numbering[key]})") for key in ids]
