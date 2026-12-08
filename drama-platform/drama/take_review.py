"""Qualify actual shot frames, then promote only an approved take to the cut."""
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic, sleep

from .coverage import normalize_coverage
from .creation import measure_geometry, media_hash
from .production import defer_review
from .state import read, write
from .story_plan import ask, text

ISSUES = {"cast_count", "identity", "unassigned_limb", "prop", "action", "cut", "image", "landmark", "pace", "handoff"}
SAMPLES_PER_SECOND = 2


def extract_frames(ffmpeg, clip, seconds, work, *, cast_frames=None):
    from PIL import Image, ImageDraw

    # Sample the first/last frame and the body of the shot at half-second intervals.
    last = seconds * 24 - 1
    frames = [*range(0, last, 24 // SAMPLES_PER_SECOND), last]
    width, height, columns = 640, 360, 3
    panel_width, panel_height = 320, 180
    filters = ("select=" + "+".join(f"eq(n\\,{index})" for index in frames)
               + f",scale={width}:{height}:force_original_aspect_ratio=decrease"
               + f",pad={width}:{height}:(ow-iw)/2:(oh-ih)/2")
    raw = subprocess.check_output([ffmpeg, "-nostdin", "-v", "error", "-i", str(clip), "-vf", filters,
                                   "-fps_mode", "passthrough", "-frames:v", str(len(frames)),
                                   "-pix_fmt", "rgb24", "-threads", "1", "-f", "rawvideo", "-"], timeout=70)
    size = width * height * 3
    if len(raw) != len(frames) * size:
        raise ValueError("The candidate clip does not cover the shot timeline")
    main_frames = set()
    if cast_frames is not None:
        main_frames = {frames[round((len(frames) - 1) * fraction)] for fraction in (0, .2, .4, .5, .6, .8, 1)}
    sheets = {}
    for begin in range(0, len(frames), 6):
        group = frames[begin:begin + 6]
        cell_height = panel_height + 18
        sheet = Image.new("RGB", (columns * panel_width, ((len(group) + columns - 1) // columns) * cell_height))
        draw = ImageDraw.Draw(sheet)
        for position, frame in enumerate(group):
            start = (begin + position) * size
            rgb = Image.frombytes("RGB", (width, height), raw[start:start + size])
            if frame in main_frames:
                filename = f"cast-{frame:04d}.jpg"
                rgb.save(work / filename, quality=94)
                cast_frames[filename] = round(frame / 24, 3)
            panel = rgb.resize((panel_width, panel_height), Image.Resampling.LANCZOS)
            x, y = position % columns * panel_width, position // columns * cell_height
            sheet.paste(panel, (x, y + 18))
            draw.text((x + 5, y + 2), f"{frame / 24:.2f} s", fill="white")
        name = f"frames-{begin // 6 + 1}.png"
        sheet.save(work / name)
        sheets[name] = [round(frame / 24, 3) for frame in group]
    return sheets


def visible_cast(raw, frames, *, separate_scene=False):
    if raw.keys() != frames.keys():
        raise ValueError("Report each supplied frame exactly once")
    result = []
    for frame, time in frames.items():
        count = raw[frame]["people"]
        if type(count) is not int or not 0 <= count <= 30:
            raise ValueError("Count the physically distinct people in each frame")
        row = {"seconds": time, "people": count,
               "evidence": text(raw[frame]["evidence"], "visible people", limit=240)}
        if separate_scene:
            inside = raw[frame]["people_in_acting_space"]
            if type(inside) is not int or not 0 <= inside <= count:
                raise ValueError("Count the people inside the acting space separately from the total")
            row["people_in_acting_space"] = inside
        result.append(row)
    return result


def normalize_review(raw, seconds):
    passed, findings = raw["approved"], raw["issues"]
    if type(passed) is not bool or not isinstance(findings, list) or len(findings) > 8 or passed != (not findings):
        raise ValueError("Approve a take exactly when the review found no consequential issue")
    checked = []
    seen = set()
    for finding in findings:
        time, kind = finding["seconds"], finding["kind"]
        if kind not in ISSUES or type(time) not in (int, float) or not 0 <= time < seconds:
            raise ValueError("Give a valid issue type and visible time for each blocker")
        issue = {"kind": kind, "seconds": time,
                 "evidence": text(finding["evidence"], "frame evidence", limit=350),
                 "correction": text(finding["correction"], "retake direction", limit=350)}
        key = (kind, time, issue["correction"])
        if key not in seen:
            checked.append(issue)
            seen.add(key)
    evidence = text(raw["evidence"], "review evidence", empty=not passed, limit=2000)
    return {"approved": passed, "evidence": evidence or checked[0]["evidence"], "issues": checked}


def enforce_cast_inventory(result, cast):
    if cast is None:
        return result
    planned = len(cast)
    frames = {frame["seconds"]: frame for frame in result.get("observed_cast", ())
              if "people_in_acting_space" in frame}
    issues = [issue for issue in result["issues"] if issue["kind"] != "cast_count"
              or frames.get(issue["seconds"], {}).get("people_in_acting_space") != planned]
    for frame in frames.values():
        inside = frame["people_in_acting_space"]
        if inside > planned:
            evidence = f"The inventory found {inside} people in the acting space with {planned} planned. {frame['evidence']}"
            issue = {"kind": "cast_count", "seconds": frame["seconds"], "evidence": evidence,
                     "correction": f"Keep only the {planned} planned people in the acting space."}
            if not any(row["kind"] == "cast_count" and row["seconds"] == frame["seconds"] for row in issues):
                issues.insert(0, issue)
            break
    if issues != result["issues"]:
        evidence = issues[0]["evidence"] if issues else "The independent inventory confirms the planned cast."
        return {**result, "approved": not issues, "evidence": evidence, "issues": issues}
    return result


def inspect_take(folder, request, complete):
    from .stage3d import json_object

    images = request["images"]
    summary = {"type": "string", "maxLength": 450}
    issue_text = {"type": "string", "minLength": 1, "maxLength": 350}
    schema = json_object({"approved": {"type": "boolean"}, "evidence": summary, "issues": {
        "type": "array", "maxItems": 8, "items": json_object({"kind": {"enum": sorted(ISSUES)},
            "seconds": {"type": "number"}, "evidence": issue_text, "correction": issue_text})}})
    editorial = ""
    shot = request["shot"]
    native_review = (
        "Compare the rendered frames with native_scene_review and the supplied set view. Check the actual field "
        "of view rather than just the planned crop: if a fixed person's station is plainly visible and empty "
        "in successive panels without a scripted change, report cast_count. If their station is outside the "
        "view or blocked by a visible foreground subject, the composition can be correct. Check count and "
        "relative position of recognizable doors, windows and furniture in the same scene; a duplicated "
        "fixture, newly empty visible seat or a relocated wall is material. A distinct authorized angle can "
        "change what is visible. Follow each tracked object across panels and verify its physical silhouette "
        "and quantity. Name any visible vanished part, duplicate, or unsupported shape. Normal occlusion needs "
        "a visible foreground occluder. A reference-photo insert has an isolated background or a different "
        "environment. Flag it even when the object itself matches. Report only clearly visible faults supported "
        "by timed panels. For a possession issue identify the expected holder and the observed holder from the "
        "named people and the planned prop states. An empty hand belonging to another actor is normal. "
        "If the previous closing view shows a story object mounted, held or resting in its intended state, "
        "compare that visible state with the current opening. Record a handoff issue only when the object is "
        "readable and the two physical states contradict each other without an authored change. "
        "Allow small color changes, focus changes, and details that cannot be resolved. "
        if shot.get("native_scene_review") else ""
    )
    if shot.get("editorial_framing"):
        coordinate = {"type": "number", "minimum": 0, "maximum": 1}
        coverage = json_object({"use": {"type": "boolean"}, "start": {"type": "number"}, "end": {"type": "number"},
                                "bounds": {"type": "array", "minItems": 4, "maxItems": 4, "items": coordinate},
                                "reason": {"type": "string", "maxLength": 240}})
        schema["properties"]["coverage"] = coverage
        schema["required"].append("coverage")
        editorial = (
            "The shot may pass as a wide master. The editorial_framing field describes the intended edit. Look for "
            "the brief moment on the supplied panels where a closer view would emphasize the visible contact, prop "
            "result or reaction named there. Use false when this moment is missing or both sides of the wide view "
            "are essential to read it. For false give zero times, four zero coordinates and an empty reason. Otherwise use true and give "
            "two labeled interior times 0.75 to 3.5 seconds apart, away from dialogue. Bounds [left, top, right, bottom] "
            "enclose the relevant face, limbs, prop and contact throughout that interval, in normalized picture "
            "coordinates. Name the visible change from entrance to exit in the reason. Keep the rest of the take wide. "
        )
        if shot["editorial_framing"].get("whole_take"):
            editorial = (
                "This is the actual action performed in the established wide view. The editorial_framing field "
                "describes the desired camera emphasis. Choose a single crop across the whole supplied shot only "
                "if it retains the performer, complete action, prop and its real support in every panel. The box "
                "should cover the actual area of action, which may be a portion of the table or set. A resident "
                "may stay visibly at the edge when their station is beside the action. Keep any visible physical "
                "contact readable and leave enough space for the hands and prop to move. If the bounds need more "
                "than 78 percent of either image dimension, set use=false and give zero bounds and times. Otherwise "
                "use start=0 and end=the full shot duration. Provide normalized [left, top, right, bottom] bounds "
                "covering the full action and relevant set from start to finish. Explain what stays in the crop. "
            )
    if shot.get("native_scene_review", {}).get("one_view") and not shot.get("window_beats"):
        native_review += (
            " The editorial camera is already established at frame zero. Report an unplanned hard cut inside "
            "the take if the panels change composition abruptly. Check each named resident's head, shoulders and "
            "hands across the timed panels. Report pace if a visible performer stays visibly locked in exactly "
            "the same pose through the whole action unless intentional_hold is true or the action calls for it. "
            "Quiet natural listening or breathing is allowed. Check that the specified action and visible prop "
            "attachment are complete by the end. The prop's opening condition is required at frame zero. "
            "After a scripted contact or release, compare the visible grip and support to the state at that "
            "time. Report a persistent mismatch once at its earliest visible time."
        )

    def with_images(query, paths):
        message = query["messages"][-1]
        message["content"] = [{"type": "text", "text": message["content"]},
                              *[{"type": "image", "image": str(folder / item)} for item in paths]]
        return complete(query)

    checkpoint = folder / "review"
    checkpoint.mkdir(mode=0o700, exist_ok=True)
    metrics = []
    inventory = []
    pace = (
        "This action continues in a fixed master view. Compare the preceding closing reference to the first and "
        "later timed panels. Fixed doors, windows and tables should stay in the same screen positions. "
        "Evaluate the camera coverage of this master take against the fixed opening reference. Tighter editorial "
        "coverage is chosen after this take passes continuity and action review. "
        "A scripted change in the position of a handled prop or moving component is part of the action. "
        "Report a pace blocker only when two labeled panels at different times establish a consequential missing, "
        "repeated or unnaturally held action. Use the whole planned interval. A pose visible at 2 seconds can "
        "belong to an action that starts at 1.5 seconds. The panels cannot establish an exact onset between samples. "
        "Allow half a second of timing variation and preserve legitimate listening and reaction pauses. "
        "Use handoff at 0.0 seconds only when the inherited opening frame already contradicts the next action, "
        "for example when an actor has already reached the destination they should still walk to. Cite the "
        "starting location, posture or object state visible in the supplied closing reference and specify "
        "what the preceding shot needs to leave in its final frame. Use pace for a correct opening followed "
        "by an incorrectly timed action. "
        "If set_measurement is present, verify the fixed landmarks at the listed times in the panels. "
        "This measurement compares the early view and nearby frames independently. An unverified match can "
        "come from occlusion. Only flag drift when you can cite a visible movement or replacement of the set. "
        if request["shot"].get("master_view") else ""
    )
    handoff = (
        "Compare the final panel with following_action. The cast and props must leave enough room and the right "
        "physical state for that next movement. Distinguish facing a destination from having arrived there. "
        "If the next action has already happened, flag the outgoing shot's premature action as a cut issue; "
        "cite the ending pose, fixed landmark or prop position that makes the next first motion redundant. "
        if request["shot"].get("following_action") else ""
    )
    if request["shot"].get("following_action_reconciled"):
        handoff += (
            "The next take begins from the actual last frame. A small visible preparation can precede its action. "
            "For example, a person who still supports a book with both hands can lift one hand and tap it while "
            "the other hand retains support. Flag an incompatible change in cast, position, prop possession or "
            "physical result when it prevents the next action."
        )
    inherited_closing = (
        "Inspect the separate full-size actual last frame before approving it as the next opening. Compare it "
        "with the opening reference. Check for a new floating graphic, physically impossible optical view, "
        "detached hand or duplicate person. If present, record the artifact as an issue at the final frame. "
        if request["shot"].get("inherit_closing_frame") else ""
    )
    multibeat = (
        "This clip contains several authored beats listed in window_beats. For each panel, compare the visible "
        "actors, stations, action and prop state with that beat's fields. Its start, end and motion times "
        "are seconds from the beginning of the clip. A new planned action after the previous beat's completion "
        "is expected. For a planned hard cut, check for a different composition and camera position at that time "
        "using the background and foreground. Flag a missing or extra cut when the surrounding panels establish "
        "it. Assess the ending state from the final beat and preserve the entire clip length. "
        if request["shot"].get("window_beats") else ""
    )
    reconciled = (
        "The supplied closing reference and reconciled starting state describe the actual opening. A prop changing "
        "from its visible opening state to its approved ending is expected when the action shows the change. "
        "Use handoff only if the rendered opening differs from that reference or physically prevents the next action. "
        if request["shot"].get("opening_reconciled") else ""
    )
    steps = 2 if request.get("cast_frames") else 1
    write(folder / "progress.json", {"phase": "take_review", "step": 0, "steps": steps})
    spatial_issues = []
    cast_frames = request.get("cast_frames")
    if cast_frames and shot.get("native_scene_review"):
        views = {name: role for name, role in images.items() if name.startswith("reference-")}
        inventory_schema = json_object({key: schema["properties"][key] for key in ("approved", "evidence", "issues")})
        spatial = ask(lambda query: with_images(query, [*views, *cast_frames]), "physical inventory", (
            "Audit the single timestamped images for physical inventory. The leading reference views show "
            "the established set and camera witnesses, followed by individually labeled times from the take. "
            "At each time first count separate copies of each recognizable tracked object and fixed furnishing. "
            "Compare positions of the visible furniture against the fixed landmarks. If two physical copies of "
            "the one object or fixture coexist, report the names, count, and two distinct visible positions. "
            "Appearances in different images are observations of the same take and should never be added together. "
            "Next check that a resident is still present when their established station is plainly visible, "
            "or name the visible occluder or camera crop that hides them. Check a moving object's physical form "
            "for missing parts against adjacent times. A cut, foreshortening or physical occluder is allowed. "
            "For prop ownership refer to the named actor and timed action. Empty hands on bystanders are expected. "
            "Give a single issue per demonstrated duplicate, disappearance, missing part or relocated landmark. "
            "For each issue cite one of the supplied times and at least one visible feature as evidence. "
            "Use an empty issues array if the images do not resolve an issue. Report issues using the supplied shape."
        ), {"references_in_order": views, "frames_in_order": cast_frames,
            "physical_inventory": shot["native_scene_review"], "cast": shot.get("cast", ()),
            "action": shot["action"]}, 850,
            lambda raw: normalize_review(raw, request["seconds"]), metrics, checkpoint, output_schema=inventory_schema)
        spatial_issues = spatial["issues"]
        write(folder / "progress.json", {"phase": "take_review", "step": 1, "steps": steps})
    elif cast_frames:
        scope = request["shot"].get("cast_scope")
        count = {"type": "integer", "minimum": 0, "maximum": 30}
        evidence = {"type": "string", "minLength": 1, "maxLength": 240}
        person = json_object({"people": count, "evidence": evidence,
                              **({"people_in_acting_space": count} if scope else {})})
        inventory = ask(lambda query: with_images(query, cast_frames), "visible cast inventory", (
            "Count the distinct physical people in each separate still. Scan the entire image including the edges "
            "and background. Count two copies of the same looking person as two people. Consider occlusion and "
            "cropped bodies based on visible head, shoulders, torso and attached limbs. Omit reflections, pictures, "
            "shadows and isolated limbs without evidence of a distinct body. Count visible background people. "
            "For each still give the observed count and locate the people from left to right by appearance and position. "
            "When cast_scope is supplied, state people_in_acting_space independently of the total. "
            "Someone across a window from the planned actors is outside the room, even if they appear sharp. "
            "Use the supplied filenames in image order."
        ), {"frames_in_order": cast_frames, "cast_scope": scope}, 190 * len(cast_frames),
            lambda raw: visible_cast(raw, cast_frames, separate_scene=bool(scope)), metrics, checkpoint,
            output_schema=json_object({name: person for name in cast_frames}))
        write(folder / "progress.json", {"phase": "take_review", "step": 1, "steps": steps})
    result = ask(lambda query: with_images(query, images), "actual shot review", (
        "Audit this generated shot before editing. Each image has an assigned role in images, in the exact input "
        "order. Contact sheets are chronological, read left to right then top to bottom. Check frame-to-frame "
        "continuity, cast count and identity, anatomy, correct ownership and shape of the key prop, action and "
        "end state. Catch the same person duplicating, vanishing without physical blocking, a hand disconnected "
        "from any actor, invented objects or unsolicited inserts, and continuity errors across the previous hard "
        "cut where the action and location carry over. Use any supplied opening reference and the written "
        "opening state to check where people start. "
        "Use the current shot's framing and starting state as the screen-side specification. The previous "
        "shot is a different camera viewpoint when a reverse angle or other cut is planned; its screen sides "
        "may change in the current composition. Verify the physical set layout and the current camera's "
        "specified sides. A clear mismatch is a landmark issue. Judge finishes against the references while "
        "allowing brightness and color shifts from the planned lighting. "
        "Judge who or what an actor faces by the actor's head and torso orientation relative to the target "
        "within the set. A rear camera can see the actor's back while the actor faces the correct target. "
        "Compare the opening, middle and end for halos around hair or clothing, double contours, sharpening "
        "and shimmering edges. Report visibly progressive artifacts as an image issue at the first affected time. "
        "If the take has unrequested subtitles, captions, floating graphics, or an impossible view through an "
        "object from the stated camera, report the first visible panel as an image issue. The tiny timestamp "
        "above each contact-sheet panel is a review aid. If potential_subtitle_times is supplied, inspect the "
        "bottom of the actual frame around those times. Distinguish text physically attached to a prop or "
        "surface from a superimposed line of dialogue. "
        "The brief may intend an entrance, exit, legitimate background cast or different coverage. Allow physical "
        "occlusion, off-screen voice and planned visual changes. Compare each observed cast total to the planned "
        "participants. Any visibly duplicated or unplanned foreground person is a cast_count issue. "
        "When cast_scope is provided, compare the independently observed people_in_acting_space to the plan. "
        "Only apply its exceptions when evaluating the total in the shot. Ordinary activity outside a window "
        "cannot change that local count. Report a cast_count blocker only with visible evidence that a "
        "named actor duplicates, a person enters the acting space, or the brief prohibits the background crowd. "
        "Only flag material, visible issues. Cite the actual "
        "panel time for each failure and give practical instructions for a new generated take. Give one finding "
        "per underlying defect and scope the fix to the relevant moment in the scripted action. Preserve the "
        "planned shot beats and dialogue. When reviewing the native take, check the scheduled action against the "
        "timed panels. Flag pace if the actor spreads a short reach, step or release over several seconds, "
        "or if the intended follow-through is replaced by a sustained still pose. Cite two sampled times; "
        "allow scripted pauses, listening, and stylized animation timing. "
        + pace + handoff + inherited_closing + multibeat + reconciled + editorial + native_review + "Do not prescribe "
        "adding overlays, deleting evidence, or editing pixels after generation. Use one short sentence for the "
        "summary and for each issue's evidence and correction fields. Return the JSON shape only."
    ), {"shot": request["shot"], "images": images, "observed_cast": inventory},
        1000, lambda raw: {**normalize_review(raw, request["seconds"]),
                           **({"coverage": normalize_coverage(raw.get("coverage"), shot)} if editorial else {})},
        metrics, checkpoint, output_schema=schema)
    if inventory:
        result["observed_cast"] = inventory
    if spatial_issues:
        findings = [*spatial_issues, *result["issues"]]
        issues = list({(row["kind"], row["seconds"], row["correction"]): row for row in findings}.values())
        result = {**result, "approved": False, "issues": issues[:8], "evidence": spatial_issues[0]["evidence"]}
    write(folder / "progress.json", {"phase": "take_review", "step": steps, "steps": steps})
    return enforce_cast_inventory(result, request["shot"].get("cast")), metrics


def enforce_fixed_view(decision, measurement):
    if measurement["status"] != "drift":
        return decision
    if any(issue["kind"] == "landmark" for issue in decision["issues"]):
        return decision
    if changes := measurement.get("abrupt_view_changes"):
        change = changes[0]
        evidence = f"The fixed camera composition changed abruptly at {change['seconds']:.2f}s."
        return {**decision, "approved": False, "evidence": decision["evidence"] if decision["issues"] else evidence,
                "issues": [*decision["issues"], {"kind": "landmark", "seconds": change["seconds"],
                            "evidence": evidence,
                            "correction": "Hold the opening viewpoint and focal length through the entire take."}]}
    samples = measurement["samples"]

    def material_shift(item):
        opening = item["opening"]
        return (opening["status"] == "drift"
                and opening["p90_error_px"] >= .10 * opening["height"])

    for first, second in zip(samples, samples[1:]):
        if material_shift(first) and material_shift(second):
            evidence = (f"The planned fixed view shifted at {first['to_seconds']:.2f}s and "
                        f"{second['to_seconds']:.2f}s relative to the same opening view.")
            correction = "Preserve the opening camera and the set through the end of the action."
            if not decision["issues"]:
                decision = {**decision, "evidence": evidence}
            return {**decision, "approved": False, "issues": [
                *decision["issues"], {"seconds": first["to_seconds"], "kind": "landmark",
                                      "evidence": evidence, "correction": correction},
            ]}
    return decision


def take_decision(store, owner, root, take, clip, shot, ffmpeg, refs, *, defer=False, geometry_python=None):
    if shot.get("master_view"):
        shot = {**shot, "camera": "fixed wide master"}
        shot.pop("cut_reason", None)
        shot.pop("transition", None)
    suffix = "-cast-scope" if shot.get("cast_scope") else ""
    if shot.get("following_action_reconciled"):
        suffix += "-reconciled-cut"
    receipt = take / f"shot-review{suffix}.json"
    ticket = take / f"shot-review-job{suffix}.json"
    geometry = take / "set-measurement.json"
    digest = media_hash(clip)
    if receipt.is_file():
        saved = read(receipt)
        if saved["sha256"] != digest:
            raise ValueError("The reviewed take was modified")
        return enforce_cast_inventory(saved, shot.get("cast"))
    if ticket.is_file():
        link = read(ticket)
        if link["sha256"] != digest:
            raise ValueError("The pending take differs from the review input")
        job = store.folder(link["id"])
        if read(job / "state.json")["status"] in {"failed", "canceled"}:
            ticket.unlink()
    if not ticket.is_file():
        if not defer and not store.ready("llm"):
            raise ValueError("The visual reviewer is unavailable. The unreviewed take has been saved")
        from PIL import Image

        if shot.get("master_view"):
            try:
                measured = measure_geometry("take", ffmpeg, clip, shot["seconds"], python=geometry_python)
            except (ImportError, OSError, ValueError, subprocess.SubprocessError):
                pass
            else:
                write(geometry, {"sha256": digest, **measured})
                shot = {**shot, "set_measurement": {
                    "status": measured["status"],
                    "samples": [
                        {"seconds": item["to_seconds"], "since_opening": item["opening"]["status"],
                         "since_previous": item["neighbor"]["status"]}
                        for item in measured["samples"]
                    ],
                }}

        with TemporaryDirectory(dir=store.jobs, prefix=".take-review-") as temp:
            stage = Path(temp)
            files = {}
            for i, (path, role) in enumerate(refs, 1):
                name = f"reference-{i}.png"
                with Image.open(path) as image:
                    thumb = image.convert("RGB")
                    thumb.thumbnail((640, 360))
                    thumb.save(stage / name)
                files[name] = role
            cast_frames = {}
            files.update(extract_frames(ffmpeg, clip, shot["seconds"], stage, cast_frames=cast_frames))
            row = store.new(owner, {"kind": "llm", "operation": "harness_take_review",
                                    "prompt": f"Review shot {shot['number']}", "seconds": shot["seconds"],
                                    "shot": shot, "images": files, "cast_frames": cast_frames},
                            [stage / name for name in (*files, *cast_frames)], cost=0)
        write(ticket, {"sha256": digest, "id": row["id"]})
        job = store.folder(row["id"])
    if defer:
        defer_review(job)
    deadline = monotonic() + 480
    while monotonic() < deadline:
        if read(root / "state.json")["status"] == "canceled":
            raise ValueError("Production was canceled")
        row = read(job / "state.json")
        if row["status"] == "done":
            review = enforce_cast_inventory(read(job / "plan.json"), shot.get("cast"))
            if geometry.is_file():
                measured = read(geometry)
                if measured["sha256"] == digest:
                    review = enforce_fixed_view(review, measured)
            result = {"sha256": digest, "job_id": row["id"], **review}
            write(receipt, result)
            return result
        if row["status"] in {"failed", "canceled"} or not store.ready("llm"):
            break
        sleep(3)
    raise ValueError("The take review has not finished. The candidate is saved for retry")


def opening_corrections(decision):
    kinds = {"cast_count", "identity", "unassigned_limb", "prop", "image", "landmark"}
    return [item["correction"] for item in decision["issues"]
            if item["kind"] in kinds and item["seconds"] < .125]


def inherited_handoff_corrections(decision):
    return [item["correction"] for item in decision["issues"]
            if item["kind"] == "handoff" and item["seconds"] < .125]


def opening_cast_inventory(store, owner, folder, picture, context, *, defer=False):
    from PIL import Image

    ticket = folder / "opening-cast-review.json"
    digest = media_hash(picture)
    if ticket.is_file():
        saved = read(ticket)
        job = store.folder(saved["id"])
        if saved["sha256"] != digest or not job.is_dir() or read(job / "state.json")["status"] in {"failed", "canceled"}:
            ticket.unlink()
    if not ticket.is_file():
        with TemporaryDirectory(dir=folder, prefix=".opening-cast-") as temp:
            frame = Path(temp) / "opening.jpg"
            with Image.open(picture) as source:
                preview = source.convert("RGB")
                preview.thumbnail((640, 360))
                preview.save(frame, quality=94)
            shot = {"framing": context["framing"], "start_state": context["opening"],
                    "cast": context["visible_people"],
                    "cast_scope": {"acting_space": "The physical area occupied by the actors in the shot",
                                   "acceptance": "Count every distinct figure in the scene even at a frame edge. "
                                                 "Separate anyone outside the location seen through a window."}}
            queued = store.new(owner, {"kind": "llm", "operation": "harness_take_review", "prompt": "Verify the opening cast",
                                       "seconds": 4, "shot": shot, "images": {frame.name: "the opening still to count"},
                                       "cast_frames": {frame.name: 0}}, [frame], cost=0)
        write(ticket, {"id": queued["id"], "sha256": digest})
        job = store.folder(queued["id"])
    if defer:
        defer_review(job)
    deadline = monotonic() + 150
    while monotonic() < deadline:
        status = read(job / "state.json")["status"]
        if status == "done":
            return read(job / "plan.json")["observed_cast"][0]
        if status in {"failed", "canceled"}:
            break
        sleep(2)
    raise ValueError("The opening count is waiting for visual review")


def posture(description):
    standing = bool(re.search(r"\b(?:stands|standing|upright on (?:his|her|their) feet)\b|站立|站着", description, re.I))
    seated = bool(re.search(r"\b(?:sits|sitting|seated)\b|坐着|坐在", description, re.I))
    if standing != seated:
        return "standing" if standing else "seated"
    return None


def ending_requirements(shot):
    end = shot["end_state"]
    checks = []
    if len(shot["cast"]) == 1 and posture(end) == "standing":
        checks.append("Show the actor upright on their feet with the standing posture readable in the frame.")
    if shot.get("prop_states") and re.search(r"\bhold(?:s|ing)?\b.*\bboth hands\b|双手(?:拿|持|捧|抱)", end, re.I):
        checks.append("Show both hands supporting the prop with its base clear of furniture and the floor.")
    return " ".join(checks)


def audit_prop_ending(store, owner, directory, clip, shot, expected, ffmpeg, *, defer=False):
    from .creation import extract_last_frame
    from .film_review import select_storyboard

    folder = directory / "ending-audit" / media_hash(clip)[:24]
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    frame = folder / "last.png"
    if not frame.is_file():
        extract_last_frame(ffmpeg, clip, frame, shot["seconds"])
    context = {"framing": ("Verify the actual last frame against the required final pose and prop state. "
                           "A still cannot show how the actors reached that state. Judge the visible result only. "
                           "A prop assigned to the location may rest on the indicated surface without a hand on it. "
                           "Describe the actual body posture and what supports the prop, including surface contact. "
                           + ending_requirements(shot)),
               "opening": expected, "frame_role": "ending"}
    select_storyboard(store, folder, owner, context, [(1, frame)], [], defer=defer)
    result = read(folder / "opening-review.json")
    if not result.get("job_id"):
        raise ValueError("The last frame is waiting for visual review")
    if len(shot["cast"]) == 1:
        required, observed = posture(shot["end_state"]), posture(result["evidence"])
        if required and required != observed:
            discrepancy = f"The frame review observed {observed} posture." if observed else "The review did not verify that pose."
            result = {**result, "approved": False, "evidence":
                      f"The final pose must be {required}. {discrepancy}"}
    return result


def promote_take(directory, take, decision, *, opening=None, revision=None, allow_draft=False):
    if (not decision["approved"] and not allow_draft) or decision["sha256"] != media_hash(take / "video.mp4"):
        raise ValueError("Cannot adopt an unapproved or modified take")
    with TemporaryDirectory(dir=directory, prefix=".promote-") as temp:
        work = Path(temp)
        for name in ("video.mp4", "input.json", "metrics.json"):
            os.link(take / name, work / name)
            (work / name).replace(directory / name)
        if opening is not None:
            os.link(opening, work / "storyboard.png")
            (work / "storyboard.png").replace(directory / "storyboard.png")
    write(directory / "adopted-take.json", {
        "sha256": decision["sha256"], "status": "approved" if decision["approved"] else "draft",
        "evidence": decision["evidence"],
        "review_job": decision["job_id"], "take": take.name,
        **({"coverage": decision["coverage"]} if decision["approved"] and decision.get("coverage") else {}),
        **({"revision": revision} if revision is not None else {}),
        **({"validated_ending_review": decision["ending_review"]["job_id"]} if decision.get("ending_review") else {}),
        **({"opening_sha256": media_hash(opening)} if opening is not None else {}),
    })


def review_cut(store, owner, root, plan, *, defer=False, allow_unverified=False):
    digest = media_hash(root / "video.mp4")
    suffix = "-cut-pairs" if allow_unverified else ""
    ticket = root / f"cut-review-{digest[:20]}{suffix}.json"
    if ticket.is_file():
        folder = store.folder(read(ticket)["id"])
        review = read(folder / "state.json")
        if review["status"] == "failed" and allow_unverified:
            attempts = review.get("cut_review_retries", 0)
            if attempts >= 2:
                return {"review_job": review["id"], "sha256": digest, "changes": {}, "status": "unverified"}
            store.update(folder, "queued", error=None, cut_review_retries=attempts + 1)
        elif review["status"] in {"failed", "canceled"}:
            ticket.unlink()
    if not ticket.is_file():
        if not defer and not store.ready("llm"):
            raise ValueError("The visual reviewer is unavailable. The cut has been saved for review")
        row = store.new(owner, {"kind": "llm", "operation": "harness_review", "prompt": plan["title"],
                                "seconds": plan["duration"], "render_id": root.name, "cut_sha256": digest,
                                "review_take_findings": allow_unverified}, [], cost=0)
        folder = store.folder(row["id"])
        write(ticket, {"id": row["id"], "sha256": digest})
    if defer:
        defer_review(folder)
    idle_timeout = max(600, plan["duration"] * 12)
    deadline = monotonic() + idle_timeout
    last_step = 0
    while monotonic() < deadline:
        if read(root / "state.json")["status"] == "canceled":
            raise ValueError("Production was canceled")
        row = read(folder / "state.json")
        if row["status"] == "done":
            verdict = read(folder / "plan.json")
            changes = {}
            for scene in verdict["scenes"]:
                for finding in scene["findings"]:
                    if finding["severity"] == "major":
                        notes = changes.setdefault(finding["shot"], [])
                        if finding["change"] not in notes:
                            notes.append(finding["change"])
            if plan.get("continuous_coverage"):
                production = read(root / "production.json")
                from .shot_quality import CORRECTIONS

                for take in production.get("native_takes", ()):
                    quality = take.get("shot_quality", {})
                    corrections = [*(CORRECTIONS[fault] for fault in quality.get("faults", ())),
                                   *(issue["correction"] for issue in quality.get("issues", ()))]
                    camera_cut = take.get("authored_camera_cut")
                    if camera_cut and camera_cut["status"] != "verified":
                        corrections.append("Re-render this authored cut from a verifiable new camera on the same set.")
                    if corrections:
                        notes = changes.setdefault(take["shots"][0], [])
                        notes.extend(correction for correction in dict.fromkeys(corrections) if correction not in notes)
                for boundary in production["continuity"]:
                    number = boundary["cut"]
                    directory = root / f"shot{number + 1:02d}"
                    adoption = directory / "adopted-take.json"
                    if boundary.get("shared_boundary_frame") and adoption.is_file():
                        adopted = read(adoption)
                        receipt = directory / adopted["take"] / "shot-review-cast-scope.json"
                        if receipt.is_file():
                            decision = read(receipt)
                            if decision["sha256"] == adopted["sha256"]:
                                for correction in inherited_handoff_corrections(decision):
                                    changes.setdefault(number, []).append(
                                        f"Revise the closing state feeding the next shot. {correction}")
                    registration = boundary.get("set_registration", {})
                    if registration.get("status") == "drift":
                        if registration.get("preceding_tail") == "drift":
                            changes.setdefault(boundary["cut"], []).append(
                                "The landmarks in the preceding tail shifted during the take. "
                                "Keep the master viewpoint and set geometry steady through the closing action.")
                        if (registration.get("following_opening") == "drift"
                                or registration.get("preceding_tail") != "drift"):
                            changes.setdefault(boundary["cut"] + 1, []).append(
                                "The static landmarks moved at this boundary independently of the actors. "
                                "Resume from the actual preceding image at the same viewpoint and scale.")
            return {"review_job": row["id"], "sha256": digest, "changes": changes}
        if row["status"] in {"failed", "canceled"} or not store.ready("llm"):
            break
        try:
            step = read(folder / "progress.json")["step"]
        except FileNotFoundError:
            step = 0
        if step > last_step:
            last_step = step
            deadline = monotonic() + idle_timeout
        sleep(3)
    raise ValueError("Assembly review is incomplete; the saved cut can resume from its review")
