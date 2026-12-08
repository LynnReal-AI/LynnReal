"""Check actual long-film frames against the approved scene and shot plan."""

import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic, sleep

from .creation import linked_opening, media_hash
from .production import defer_review
from .state import Store, lock, read, write
from .story_plan import StoryPlanError, ask, text


def storyboard_prompt(request):
    candidates = request["candidates"]
    references = request.get("references", [])
    names = {item["file"] for item in candidates}
    opening = request["opening"]
    count_people = "visible_people" in opening
    require_heads = opening.get("require_full_heads", False)
    required_set = opening.get("required_set")
    prop_checkpoint = opening.get("prop_checkpoint")
    check_landmarks = opening.get("check_landmark_design")
    physical_stations = opening.get("physical_stations")
    postures = opening.get("expected_postures", {})
    props = sorted(set(opening.get("projected_screen_centers", {})) - set(opening.get("visible_people", [])))

    def verify(result):
        if result["selected"] not in names or type(result["approved"]) is not bool:
            raise ValueError("Select one supplied image and state whether it meets the requirements")
        evidence = text(result["evidence"], "visible opening composition", limit=420)
        if evidence.casefold().rstrip(".") in {"visible reason", "visible evidence", "reason"}:
            raise ValueError("Describe a detail you can actually see in the selected frame")
        approved = result["approved"]
        if count_people:
            count = result["visible_count"]
            expected = len(opening["visible_people"])
            if type(count) is not int or not 0 <= count <= 30:
                raise ValueError("Report the actual number of people in the frame")
            detail_crop = opening.get("allow_detail_crop") and count == 0 and expected > 0
            if count > expected or (count < expected and not detail_crop and not opening.get("allow_missing_people")):
                approved = False
                evidence = f"The frame contains {count} people in the acting space and the shot needs {expected}. {evidence}"
        if props and result["props_visible"] is not True:
            approved = False
            evidence = f"Keep the required props visibly in the composition ({', '.join(props)}). {evidence}"
        if require_heads and result["heads_visible"] is not True:
            approved = False
            evidence = "Keep each actor's complete head in frame with headroom, along with the acting hands. " + evidence
        if required_set and result["set_visible"] is not True:
            approved = False
            evidence = f"Place the opening action in the required location. {evidence}"
        if prop_checkpoint and result["physical_state_visible"] is not True:
            approved = False
            evidence = f"Show the named object's actual support, grip or contact at this time. {evidence}"
        if check_landmarks and result["landmarks"] == "changed":
            approved = False
            evidence = "Restore the visible structure of the canonical set. " + evidence
        if physical_stations and result["stations"] == "changed":
            approved = False
            evidence = "Restore the named actors to their physical stations. " + evidence
        if postures:
            observed = result["observed_postures"]
            if observed.keys() != postures.keys():
                raise ValueError("Report the visible posture of each named resident")
            mismatched = [f"{name} should be {pose}" for name, pose in postures.items() if observed[name] != pose]
            if mismatched:
                approved = False
                evidence = "The visible body posture needs correction. " + ". ".join(mismatched) + ". " + evidence
        return {"selected": result["selected"], "approved": approved, "evidence": evidence,
                **({"landmarks": result["landmarks"]} if check_landmarks else {}),
                **({"stations": result["stations"]} if physical_stations else {}),
                **({"observed_postures": observed} if postures else {}),
                **({"visible_count": count} if count_people else {}),
                **({"heads_visible": result["heads_visible"]} if require_heads else {}),
                **({"set_visible": result["set_visible"]} if required_set else {}),
                **({"props_visible": result["props_visible"]} if props else {}),
                **({"physical_state_visible": result["physical_state_visible"]} if prop_checkpoint else {})}

    schema = None
    if (count_people or require_heads or props or required_set or prop_checkpoint or postures or "reference_view" in opening
            or opening.get("frame_role") == "ending"):
        from .stage3d import json_object

        agreement = {"enum": ["matches", "changed", "outside_view"]}
        schema = json_object({"selected": {"enum": sorted(names)}, "approved": {"type": "boolean"},
                              **({"landmarks": agreement} if check_landmarks else {}),
                              **({"stations": agreement} if physical_stations else {}),
                              **({"observed_postures": json_object(dict.fromkeys(postures,
                                  {"enum": ["standing", "seated", "other", "unreadable"]}))} if postures else {}),
                              "evidence": {"type": "string", "minLength": 1, "maxLength": 400},
                              **({"visible_count": {"type": "integer", "minimum": 0, "maximum": 30}} if count_people else {}),
                              **({"heads_visible": {"type": "boolean"}} if require_heads else {}),
                              **({"set_visible": {"type": "boolean"}} if required_set else {}),
                              **({"props_visible": {"type": "boolean"}} if props else {}),
                              **({"physical_state_visible": {"type": "boolean"}} if prop_checkpoint else {})})
    direction = (
        "Choose an opening frame for the planned short-drama shot. Reference cards come first, then candidates. "
        "Use the cards to compare visible face, wardrobe, landmark or prop geometry according to each card's role. "
        "The opening must visibly match the frame composition, location, characters and prop conditions. "
        "When visible_people is provided, count each visible person, including partial figures and repeated faces, "
        "and reject a count or identity mismatch. Treat zero as an empty scene. A layout reference fixes camera "
        "and placements; evaluate final appearance and prop design against the separate design references. "
        "When allow_detail_crop is true, the described insert can show only the named person's recognizable "
        "hands or sleeves and the prop. Apply the cast restriction to the visible parts and their ownership. "
        "When projected_screen_centers is present, check the approximate screen side and relative order of the "
        "named actors. A reverse angle can change their screen order if the supplied layout shows that change. "
        "Check the actual screen side of any fixed landmark explicitly named in the requested framing. "
        "A visible character at the requested side is insufficient if the doorway or table is on the wrong side. "
        "Describe what is actually visible before judging it against the required opening condition. For a hinged "
        "object, establish whether the panel has moved away from its rim or exposed its interior. Check the required "
        "prop's shape and where its visible parts attach. For a planned direct handoff, verify who supports the object "
        "in the opening. The recipient's hand already gripping it indicates that the transfer is underway. "
        "If ownership cannot be determined from visible hands, sleeves or arm positions, leave the opening unapproved. "
        "For a walk or placement, look for room to complete it while staying in frame. Prefer a frame before the action "
        "begins. If all images miss a required feature, still select the closest candidate and set approved to false. "
        "Give a concrete observation in your own words, including a visible actor, object or landmark and its "
        "relationship to another visible detail. Use evidence from the selected picture, including when it "
        "agrees with the shot plan. Return only the supplied JSON shape."
    )
    if postures:
        direction += (
            " Independently report what the selected image shows in observed_postures. A seated person has "
            "their weight supported by a seat, with a visibly lowered pelvis and normally bent knees. Check "
            "feet, hips, knees and seat contact directly. If the crop hides the required evidence, report "
            "unreadable. Use expected_postures only to compare after recording what is visible."
        )
    if opening.get("camera_change_required"):
        direction += (
            " In the translated view, check the continuous shape of nearby bodies, limbs and work surfaces. "
            "Approve only a clean and readable view of the prescribed action area with the same physical layout."
        )
    if "reference_view" in opening:
        direction = (
            "Choose a finished frame for one asset turnaround view. Reference images come first, then candidates. "
            "The low-poly input sets the requested orientation and silhouette. The front reference, when supplied, "
            "sets the identity, material and colors. Compare the actual visible front, side and back proportions "
            "of each candidate against the required view. For a true "
            "side view the near and far halves should overlap in projection. For a true rear view the face and "
            "front features should be hidden. The single asset must be complete and on white. Reject an unchanged "
            "blocky proxy, an incorrect angle or a different design. If none qualifies, select the closest image "
            "with approved false and explain what to change. Give one concrete visible reason."
        )
    if opening.get("candidate_indexing"):
        direction += (" Select by the filename printed on the picture. Count only the people or objects "
                      "in that candidate when reporting its visible evidence.")
    if opening.get("master_coverage"):
        direction += (
            " This frame fixes the view for the listed later actions. Check that the relevant entrances, "
            "unobstructed path, action surfaces and destinations fit in this camera view. "
            "Only the opening cast and props should be present. Report insufficient coverage as a framing issue."
        )
    if opening.get("later_arrivals"):
        direction += (
            " Judge the instant before the later arrivals. Keep each person listed in later_arrivals "
            "outside the picture. The action describes what happens after the opening. Check that "
            "the entrance route is visible and the initial cast is in position."
        )
    if opening.get("frame_role") == "ending":
        direction += (" This request checks the final frame after the action. The ending state is in opening. "
                      "Check the planned hands, possession and action result in that final frame.")
    if count_people:
        direction += (" Give visible_count for the selected candidate itself. Count every distinct person in the "
                      "acting space, even somebody visible only at a frame edge or from behind. Exclude people "
                      "outside that space seen through a window. Inspect the frame instead of copying the expected count.")
    if require_heads:
        direction += (
            " Set heads_visible true only if each planned visible actor's full head is inside the frame with "
            "headroom. A back or profile view is fine when planned. A torso with its head outside the frame still "
            "counts as a person, and fails heads_visible. The composition must also keep the performing hands, "
            "required prop and the visible part of the set that the action uses."
        )
    if required_set:
        direction += (
            " Set set_visible true only when the selected image places the action on the correct side of the "
            "threshold in required_set and shows the intended location around the actor. A different location "
            "visible through a door or window is background. Cite a concrete landmark or surface."
        )
    if prop_checkpoint:
        direction += (
            "Set physical_state_visible true only when each named object appears once in its required state "
            "in the selected frame. Cite what holds or supports it, including the actual hand or surface. "
            "If a spare copy remains at an earlier location, describe both positions and set physical_state_visible "
            "to false. Judge the state at this single instant."
        )
    if check_landmarks:
        direction += (
            " Compare only architecture exposed at this angle with the canonical location card. Check fixed "
            "openings, door and window panel count, the relationship between named landmarks, and surface materials. "
            "A visible fixed landmark with changed construction is changed, even if it has the same name and style. "
            "A purposeful door movement or light change in the script does not change the building design. "
            "Use outside_view when the relevant surfaces cannot be compared."
        )
    if physical_stations:
        direction += (
            " Compare named actors with their physical_stations relative to the landmarks, not raw screen sides. "
            "An empty station that is visibly occupied in the physical plan is changed. "
            "An occupied station hidden by a tight camera crop is outside_view. "
            "A reverse angle can legitimately change left-to-right screen order."
        )
    fields = {"opening": opening, "reference_cards": references, "candidates": candidates}
    if props:
        fields["props_to_find"] = props
        direction += (" Set props_visible true only if all props_to_find are physically visible in the selected "
                      "frame. Describing an off-screen object or expecting it later does not qualify.")
    if schema is None:
        fields["fields"] = {"selected": "one supplied candidate filename", "approved": "boolean",
                            "evidence": "a short observation from the image"}
    return direction, fields, schema, verify


def storyboard_choice(folder, request, complete):
    direction, fields, schema, verify = storyboard_prompt(request)
    metrics = []

    def images(query):
        message = query["messages"][-1]
        rows = (*fields["reference_cards"], *fields["candidates"])
        message["content"] = [{"type": "text", "text": message["content"]},
                              *[{"type": "image", "image": str(folder / item["file"])} for item in rows]]
        return complete(query)

    result = ask(images, "storyboard opening", direction, fields, 420, verify, metrics, output_schema=schema)
    return result, metrics


def camera_opening_options(folder, options, reference, settings, python, device, *, stationary_cast_count=None,
                           same_camera=False, prefer_registered=False, headroom_count=None, require_distinct=False,
                           camera_guide=None):
    """Prefer independently registered new views when the scene has enough shared landmarks."""
    depth, detector = settings.get("depth_model"), settings.get("person_detector")
    compare_camera = reference is not None and reference.is_file() and (depth or same_camera)
    if not (detector and python and (compare_camera or headroom_count)):
        return options
    report = folder / "opening-camera.json"
    signature = {"source_sha256": media_hash(reference) if compare_camera else None,
                 "candidates": [media_hash(path) for _, path in options]}
    validated_guide = None
    if require_distinct and compare_camera and camera_guide is not None:
        guide_record = camera_guide.with_name("guide.json")
        if guide_record.is_file() and camera_guide.is_file():
            recorded = read(guide_record)
            if (recorded.get("status") == "guide_ready"
                    and recorded.get("input", {}).get("source_sha256") == signature["source_sha256"]):
                validated_guide = camera_guide
                signature["guide_sha256"] = media_hash(camera_guide)
    if headroom_count:
        signature["headroom_count"] = headroom_count
    if require_distinct:
        signature["require_distinct"] = True
    if same_camera:
        signature["same_camera"] = True
    matcher = settings.get("camera_matcher_model")
    if matcher:
        signature["camera_matcher_model"] = str(matcher)
    compare_stations = stationary_cast_count is not None
    if compare_stations:
        signature["stationary_cast_count"] = stationary_cast_count
    if report.is_file() and (receipt := read(report))["input"] == signature:
        observations = receipt["observations"]
    else:
        with TemporaryDirectory(dir=folder, prefix=".camera-check-") as temp:
            result = Path(temp) / "camera.json"
            env = None if device is None else {**os.environ, "CUDA_VISIBLE_DEVICES": device}
            try:
                station_args = ["--stationary-cast-count", str(stationary_cast_count)] if compare_stations else []
                matcher_args = ["--matcher-model", str(matcher)] if matcher else []
                camera_args = ["--same-camera"] if same_camera else []
                distinct_args = ["--require-distinct"] if require_distinct else []
                if validated_guide is not None:
                    distinct_args += ["--guide", str(validated_guide)]
                headroom_args = ["--headroom-count", str(headroom_count)] if headroom_count else []
                subprocess.run([python, "-m", "drama.camera_check", str(reference) if compare_camera else "-",
                                depth or "-", detector, str(result), *(str(path) for _, path in options),
                                *station_args, *matcher_args, *camera_args, *headroom_args, *distinct_args],
                               env=env, cwd=Path(__file__).resolve().parents[1],
                               check=True, timeout=75,
                               capture_output=True)
                observations = read(result)
            except (OSError, subprocess.SubprocessError) as error:
                observations = [{"status": "unverified", "reason": type(error).__name__}]
        write(report, {"input": signature, "observations": observations})
    observations = {item["candidate_sha256"]: item for item in observations if "candidate_sha256" in item}
    eligible, preferred, aligned, new_aligned, confirmed, uncertain_headroom = [], [], [], [], [], []
    for option, digest in zip(options, signature["candidates"], strict=True):
        evidence = observations.get(digest, {})
        stations = evidence.get("actor_stations", {}).get("status")
        if evidence.get("clipped_actor"):
            # An actor box touching the edge can still contain a complete head.
            # Ask the storyboard reviewer only when the camera itself is verified.
            if (require_distinct and evidence.get("status") == "confirmed" and evidence.get("distinct_view")
                    and stations != "drift"):
                uncertain_headroom.append(option)
            continue
        if (compare_stations and stations == "drift") or (same_camera and evidence.get("status") == "drift"):
            continue
        eligible.append(option)
        if evidence.get("status") == "confirmed":
            confirmed.append(option)
        if compare_stations and stations == "confirmed":
            aligned.append(option)
        if evidence.get("distinct_view"):
            preferred.append(option)
            if compare_stations and stations == "confirmed":
                new_aligned.append(option)
    if same_camera:
        return aligned or confirmed or eligible
    if require_distinct:
        registered = [choice for choice in preferred if choice in confirmed]
        return [choice for choice in new_aligned if choice in registered] or registered or uncertain_headroom
    ranked = list(dict.fromkeys([*preferred, *aligned]))
    if prefer_registered and confirmed:
        return new_aligned or ranked or confirmed
    return new_aligned or ranked or eligible


def select_storyboard(store, folder, owner, opening, options, anchors, *, defer=False, allow_unverified=False,
                      registered_view=None):
    from PIL import Image, ImageDraw

    record = folder / "opening-review.json"
    ticket = folder / "opening-review-job.json"
    if opening.get("check_white_margin"):
        from .stage3d import has_white_margin

        eligible = [(score, frame) for score, frame in options if has_white_margin(frame)]
        if not eligible:
            write(record, {"approved": False, "background_failed": True,
                           "evidence": "The border contains scene detail or dark colors. Use a seamless white backdrop."})
            return max(options)[1]
        options = eligible
    if registered_view is not None:
        try:
            from .geometry_review import cv2, shared_view
        except ImportError:
            pass
        else:
            anchor = cv2.imread(str(registered_view))
            if anchor is not None:
                eligible, observations = [], []
                for option in options:
                    pixels = cv2.imread(str(option[1]))
                    if pixels is None or pixels.shape != anchor.shape:
                        continue
                    evidence = shared_view(anchor, pixels)
                    observations.append({"candidate_sha256": media_hash(option[1]), **evidence})
                    if evidence["status"] == "confirmed":
                        eligible.append(option)
                write(folder / "opening-registration.json", {"reference_sha256": media_hash(registered_view),
                                                               "candidates": observations})
                options = eligible or options
    sources = {f"candidate-{index}.png": path for index, (_, path) in enumerate(options, 1)}
    cards = {f"card-{index}.png": (path, role) for index, (path, role) in enumerate(anchors, 1)}
    labeled = bool(cards and (opening.get("check_white_margin") or "visible_people" in opening
                             or opening.get("frame_role") == "ending"))
    candidates = [{"file": filename, "sha256": media_hash(path)} for filename, path in sources.items()]
    references = [{"file": filename, "sha256": media_hash(path), "role": role} for filename, (path, role) in cards.items()]
    context = {**opening, "candidate_indexing": "Use the filename printed on each candidate image."} if labeled else opening
    review = {"opening": context, "candidates": candidates, "references": references}
    endpoint = bool(opening.get("prop_checkpoint"))
    if ticket.is_file():
        previous = read(ticket)
        if (labeled and not previous.get("labeled_previews")) or (
                opening.get("require_full_heads") and not previous.get("require_full_heads")) or (
                endpoint and not previous.get("endpoint_review")):
            ticket.replace(folder / "opening-review-job.unlabeled.json")
            if record.is_file():
                record.replace(folder / "opening-review.unlabeled.json")
    if ticket.is_file():
        previous = read(ticket)
        if previous["candidates"] != candidates or previous.get("references", []) != references:
            raise ValueError("The frozen storyboard preview candidates changed")
        target = store.folder(previous["id"])
        try:
            queued = read(target / "state.json")
        except FileNotFoundError:
            ticket.unlink()
        else:
            if queued["status"] == "canceled" or queued["status"] == "failed" and not allow_unverified:
                ticket.unlink()
            elif queued["status"] == "failed":
                retries = queued.get("opening_retries", 0)
                if retries >= 2:
                    write(record, {"approved": False, "evidence": "The visual reviewer could not verify the opening",
                                   "review_status": "unverified", "candidates": candidates})
                    return None
                store.update(target, "queued", error=None, opening_retries=retries + 1)
    if not ticket.is_file():
        with TemporaryDirectory(dir=folder, prefix=".preview-review-") as staging:
            files = []
            for name, path in {**{key: path for key, (path, _) in cards.items()}, **sources}.items():
                with Image.open(path) as image:
                    rgb = image.convert("RGB")
                    rgb.thumbnail((640, 324 if labeled else 360))
                    if labeled:
                        marked = Image.new("RGB", (rgb.width, rgb.height + 36), "white")
                        marked.paste(rgb, (0, 36))
                        role = "Reference" if name in cards else "Candidate"
                        ImageDraw.Draw(marked).text((8, 6), f"{role}: {name}", fill="black", font_size=20)
                        rgb = marked
                    thumbnail = Path(staging) / name
                    rgb.save(thumbnail)
                files.append(thumbnail)
            payload = {"kind": "llm", "operation": "storyboard_choice",
                       "prompt": opening["framing"], **review}
            job = store.new(owner, payload, files, cost=0)
        write(ticket, {"id": job["id"], "candidates": candidates, "references": references,
                       "labeled_previews": labeled, "require_full_heads": bool(opening.get("require_full_heads")),
                       **({"endpoint_review": True} if endpoint else {})})
        target = store.folder(job["id"])
    if defer:
        defer_review(target)
    deadline = monotonic() + 120
    while monotonic() < deadline:
        state = read(target / "state.json")
        if state["status"] == "done":
            picked = read(target / "plan.json")
            if endpoint and "text" in picked:
                _, _, _, verify = storyboard_prompt(review)
                try:
                    picked = verify(json.loads(picked["text"]))
                except (TypeError, KeyError, ValueError):
                    write(record, {"approved": False, "evidence": "The selected frame did not verify the physical state",
                                   "job_id": state["id"], "candidates": candidates})
                    return None
            selected = sources[picked["selected"]]
            decision = {**picked, "job_id": state["id"], "candidates": candidates, "references": references,
                        "labeled_previews": labeled}
            camera_report = folder / "opening-camera.json"
            if camera_report.is_file():
                digest = media_hash(selected)
                observation = next((row for row in read(camera_report)["observations"]
                                    if row.get("candidate_sha256") == digest), {})
                decision["camera_geometry"] = {
                    "landmarks": observation.get("status", "unverified"),
                    "actor_stations": observation.get("actor_stations", {}).get("status", "unverified"),
                    "distinct_view": observation.get("distinct_view"),
                    **({key: observation[key] for key in ("angle_degrees", "relative_camera_displacement")
                        if key in observation}),
                }
            write(record, decision)
            return selected
        if state["status"] in {"failed", "canceled"}:
            break
        sleep(2)
    write(record, {"approved": False, "evidence": "Visual review was unavailable", "candidates": candidates})
    return None


def queue_review(store, folder, job):
    if (folder / "accepted-cut-review.json").is_file():
        return {"review_job": read(folder / "accepted-cut-review.json")["review_job"]}
    if (folder / "draft-cut-review.json").is_file():
        return {"review_job": read(folder / "draft-cut-review.json")["review_job"], "review_status": "draft"}
    if not read(folder / "SHOT_PLAN.json").get("scenes"):
        return {}
    with lock(folder / ".review.lock"):
        ticket = folder / "review-job.json"
        if ticket.is_file():
            return read(ticket)
        request = {"kind": "llm", "operation": "harness_review", "prompt": job["prompt"],
                   "seconds": job["seconds"], "render_id": job["id"]}
        review = next((row for _, row in store.list()
                       if row.get("render_id") == job["id"] and row.get("operation") == "harness_review"
                       and row["owner"] == job["owner"]), None)
        if review is None:
            review = store.new(job["owner"], request, [], cost=0)
        link = {"review_job": review["id"]}
        write(ticket, link)
        return link


def motion_frame_indexes(shot):
    last = shot["seconds"] * 24 - 1
    stages = shot["motion"]
    if last < 5 or not 1 <= len(stages) <= 4:
        raise ValueError("A review requires a valid shot duration and motion timeline")
    needed = {0, last}
    for stage in stages:
        needed.add(min(last, max(0, round((stage["start"] + stage["end"]) * 12))))
    if shot.get("handoff") and len(stages) == 3:
        # One frame just before release helps distinguish contact from dropping the prop.
        needed.add(min(last, max(0, round(stages[1]["end"] * 24) - 2)))
    while len(needed) < 6:
        order = sorted(needed)
        left, right = max(zip(order, order[1:]), key=lambda pair: pair[1] - pair[0])
        needed.add((left + right) // 2)
    return sorted(needed)


def shot_frames(ffmpeg, clip, shot, output, offset=None, *, labels=False, actual_span=None):
    from PIL import Image, ImageDraw

    indexes = motion_frame_indexes(shot)
    if actual_span is not None:
        indexes = sorted({round(index * (actual_span - 1) / (shot["seconds"] * 24 - 1)) for index in indexes})
    width, height = 240, 136
    count = len(indexes)
    frames = "+".join(f"eq(n\\,{index})" for index in indexes)
    filters = f"select={frames},scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2"
    seek = [] if offset is None else ["-ss", str(offset)]
    raw = subprocess.check_output([ffmpeg, "-nostdin", "-v", "error", *seek, "-i", str(clip), "-vf", filters,
                                   "-fps_mode", "passthrough", "-frames:v", str(count), "-pix_fmt", "rgb24", "-threads", "1",
                                   "-f", "rawvideo", "-"], timeout=60)
    size = width * height * 3
    if len(raw) != count * size:
        raise ValueError(f"Shot {shot['number']} is missing required review frames")
    banner = 18 if labels else 0
    sheet = Image.new("RGB", (3 * width, 2 * (height + banner)))
    draw = ImageDraw.Draw(sheet) if labels else None
    for index in range(count):
        frame = Image.frombytes("RGB", (width, height), raw[index * size:(index + 1) * size])
        x, y = index % 3 * width, index // 3 * (height + banner)
        if draw:
            draw.text((x + 4, y + 2), f"Shot {shot['number']}   {indexes[index] / 24:.2f}s", fill="white")
        sheet.paste(frame, (x, y + banner))
    sheet.save(output)
    return [round(index / 24, 2) for index in indexes]


def scene_card_evidence(render, scratch, scene, shots, plan, receipt):
    from PIL import Image

    assets = receipt.get("assets", {})
    used_cast = dict.fromkeys(actor for shot in shots for actor in shot["cast"])
    used_props = dict.fromkeys(key for shot in shots for key in shot.get("prop_states", {}))
    located = plan["story"]["locations"][scene["location"]]
    kinds = [("location", scene["location"], located["name"])]
    kinds.extend(("prop", key, plan["story"]["props"][key]["name"]) for key in used_props)
    kinds.extend(("character", actor, plan["story"]["cast"][actor]["name"]) for actor in used_cast)
    references = []
    for kind, key, name in kinds:
        card_id = f"{kind}-{key}"
        if card_id not in assets:
            continue
        source = render / "asset-refs" / card_id / "card.png"
        if media_hash(source) != assets[card_id]:
            raise ValueError(f"Card {card_id} differs from the finished render")
        thumbnail = scratch / f"{card_id}.png"
        with Image.open(source) as image:
            rgb = image.convert("RGB")
            rgb.thumbnail((480, 320))
            rgb.save(thumbnail)
        references.append(({"role": f"{kind}_card", "id": key, "name": name, "sha256": assets[card_id]}, thumbnail))
        if len(references) == 9:
            break
    return references


def normalize_findings(raw, scene, numbers, targets=(), timeline=(), *, require_actions=False):
    rows = raw["findings"]
    if not isinstance(rows, list) or len(rows) > 8:
        raise ValueError("List up to eight frame-supported findings")
    findings = []
    categories = {"story", "framing", "movement", "character", "location", "prop", "style", "image"}
    for row in rows:
        if row["shot"] not in numbers or row["category"] not in categories or row["severity"] not in {"major", "minor"}:
            raise ValueError("Use a reviewed shot number, an allowed category and major or minor severity")
        findings.append({**{k: row[k] for k in ("shot", "category", "severity")},
                         **{k: text(row[k], k, limit=420) for k in ("evidence", "change")}})
    comparisons = raw.get("anchor_checks", {})
    if not isinstance(comparisons, dict):
        raise ValueError("Return anchor_checks as an object indexed by reference ID")
    alignment = []
    for target in targets:
        check = comparisons.get(target["id"])
        if check is None:
            alignment.append({**target, "status": "unclear", "evidence": ""})
            continue
        if check["status"] not in {"match", "drift", "unclear"}:
            raise ValueError("Use match, drift or unclear for each anchor comparison")
        alignment.append({**target, "status": check["status"], "evidence": text(check["evidence"], "comparison", limit=420)})
    actions = raw.get("action_checks", {})
    if not isinstance(actions, dict):
        raise ValueError("Return action_checks as an object indexed by shot number")
    if require_actions and actions.keys() != {str(item["number"]) for item in timeline}:
        raise ValueError("Report an action check for every shot in the assembled cut")
    action_checks = []
    for item in timeline:
        shot = item["number"]
        check = actions.get(str(shot), {})
        status = check.get("status", "unclear")
        if status not in {"shown", "missing", "unclear"}:
            raise ValueError("Use shown, missing or unclear for each action check")
        evidence = text(check.get("evidence", ""), "action evidence", empty=status == "unclear", limit=420)
        if (require_actions and status == "missing"
                and not any(finding["shot"] == shot and finding["severity"] == "major" for finding in findings)):
            action = item.get("action", item["event"]).rstrip(".。")
            consequence = item["result"].rstrip(".。")
            findings.append({"shot": shot, "category": "story", "severity": "major", "evidence": evidence,
                             "change": (f"Show the scripted action clearly: {action}. "
                                        f"Hold on its consequence: {consequence}.")[:420]})
        action_checks.append({"shot": shot, "expected": item["event"], "consequence": item["result"],
                              "status": status, "evidence": evidence})
    return dict(scene=scene, summary=text(raw["summary"], "scene observation", limit=540),
                findings=findings, anchor_checks=alignment, action_checks=action_checks)


def film_story_review(complete, plan, observations, metrics, scratch):
    def validate(raw):
        missing = raw["gaps"]
        if not isinstance(missing, list) or len(missing) > 5:
            raise ValueError("Return at most five evidence-based gaps in the story")
        return {"summary": text(raw["summary"], "film story observation", limit=500),
                "gaps": [text(item, "observed gap", limit=380) for item in missing]}

    story = plan["story"]
    evidence = []
    for scene, review in zip(plan["scenes"], observations, strict=True):
        priority = [row for row in review["action_checks"] if row["status"] != "shown"][:2]
        actions = priority or review["action_checks"][-1:]
        evidence.append({"scene": scene["number"], "planned_outcome": scene["outcome"][:180],
                         "observed": review["summary"][:240], "actions": [
                             {"shot": row["shot"], "status": row["status"], "expected": row["expected"][:100],
                              "evidence": row["evidence"][:120]} for row in actions]})
    try:
        return ask(complete, "film continuity", (
            "Read the observed material in playback order and reconstruct what a viewer can understand from "
            "the finished film. Check that the outcome of each scene visibly motivates the next and that the setup "
            "earns the payoff. Treat the written outline as intent. Support each finding with the scene and shot "
            "numbers where movement, a property state, or a transition was observed. Mark unclear evidence as a "
            "gap to verify; do not infer a missing beat from the plan. Return JSON in the language of the story."
        ), {"question": story.get("question", ""), "setup_and_payoff": story.get("callback", {}), "scenes": evidence,
            "shape": {"summary": "what the cut communicates", "gaps": ["scene and shot with missing or unclear evidence"]}},
            700, validate, metrics, scratch)
    except StoryPlanError:
        return None


def review_film(settings, job_root, request, complete):
    from PIL import Image

    store = Store(settings["state"])
    render = store.folder(request["render_id"])
    if read(render / "state.json")["owner"] != read(job_root / "state.json")["owner"]:
        raise ValueError("Cannot review another workspace's film")
    plan, receipt = read(render / "SHOT_PLAN.json"), read(render / "production.json")
    if receipt.get("physical_blocking"):
        from .scene_blocking import apply_blocking

        plan = apply_blocking(plan)
    final = request.get("cut_sha256")
    continuity = request.get("review_take_findings", False)
    offsets = {}
    if final is not None:
        cut = render / "video.mp4"
        if media_hash(cut) != final:
            raise ValueError("The assembled cut differs from the queued review")
        ended = 0
        for shot in plan["shots"]:
            offsets[shot["number"]] = ended
            ended += shot["seconds"]
        if not plan.get("scenes") or continuity:
            scenes = []
            original_scene = None
            for shot in plan["shots"]:
                scene_before = shot.get("scene")
                if (not scenes or shot["location"] != scenes[-1]["location"] or scene_before != original_scene
                        or scenes[-1]["shots"] >= (2 if continuity else 5)):
                    scenes.append({"number": len(scenes) + 1, "location": shot["location"],
                                   "cast": [], "shots": 0, "outcome": ""})
                original_scene = scene_before
                scene = scenes[-1]
                scene["cast"] = list(dict.fromkeys([*scene["cast"], *shot["cast"]]))
                scene["shots"] += 1
                scene["outcome"] = shot["end_state"]
                shot["scene"] = scene["number"]
            plan["scenes"] = scenes
    scenes = plan["scenes"]
    media = settings["media"]
    scratch = job_root / "review"
    scratch.mkdir(mode=0o700, exist_ok=True)
    metrics, observations = [], []
    windows = {}
    if final is not None and receipt.get("native_takes"):
        from .native_production import review_windows

        base = 0
        for take in receipt["native_takes"]:
            grouped = [plan["shots"][number - 1] for number in take["shots"]]
            for number, (start, stop) in review_windows(grouped, take).items():
                windows[number] = ((base + start) / 24, stop - start)
            base += take["seconds"] * 24
    prior = None
    location_views = {}
    for scene in scenes:
        shots = [shot for shot in plan["shots"] if shot["scene"] == scene["number"]]
        sheets = []
        timeline = []
        for shot in shots:
            number = shot["number"]
            folder = render / f"shot{number:02d}"
            clip = folder / "video.mp4"
            digest = media_hash(clip)
            if digest != receipt["shots"][number - 1]["sha256"]:
                raise ValueError(f"Shot {number} differs from the finished render")
            filename = scratch / f"shot{number:02d}.png"
            offset, span = windows.get(number, (offsets.get(number), None))
            times = shot_frames(media["ffmpeg"], cut if final else clip, shot, filename, offset,
                                labels=continuity, actual_span=span)
            sheets.append(({"role": "shot_frames", "shot": number, "times": times, "sha256": digest}, filename))
            beat = plan["story"]["beats"][number - 1]
            row = {**{k: shot[k] for k in ("number", "framing", "action", "start_state", "end_state", "motion", "prop_states") if k in shot},
                   "event": beat["event"], "result": beat["result"], "handoff": shot.get("handoff")}
            if shot.get("scene_blocking"):
                row["physical_blocking"] = shot["scene_blocking"]
            take_number = receipt["shots"][number - 1].get("native_take")
            if take_number is not None:
                native = receipt["native_takes"][take_number - 1]
                row["coverage"] = {"type": "authored camera cuts in a continuous audiovisual take",
                                   "take": take_number, "planned_cut_frames": native["planned_cut_frames"],
                                   "detected_cut_frames": native["measured_cut_frames"]}
                if native.get("coverage") == "master_crop":
                    row["coverage"]["type"] = "a fixed crop of the same wide performance"
                elif native.get("coverage") == "inherited_master":
                    row["coverage"]["type"] = "the actual preceding wide composition"
                    row["framing"] = "Show the scripted action in the established wide composition."
                if "motion_continuity" in native:
                    row["measured_station_observations"] = native["motion_continuity"]
                opening = receipt["shots"][number - 1].get("opening_review")
                if opening and not opening["approved"] and not native.get("coverage"):
                    row["prior_opening_observation"] = opening["evidence"]
                occupancy = receipt.get("wide_return", {}).get(str(number))
                if occupancy:
                    row["wide_return_observations"] = [
                        {key: item[key] for key in ("frame", "status", "positions", "earlier_count", "returned_count")
                         if key in item} for item in occupancy["return_frames"]
                    ]
            elif plan.get("continuous_coverage") and number > 1:
                if linked_opening(plan, shot, plan["shots"][number - 2]):
                    row["coverage"] = ("moderate crop of the preceding master view"
                                       if final and shot["camera"] in ("detail", "reaction")
                                       else "the preceding master view")
                    row["framing"] = f"Continue from {row['coverage']}. Keep the scripted action readable in that view."
            take = receipt["shots"][number - 1].get("adopted_take", {})
            if request.get("review_take_findings") and take.get("status") == "draft":
                review = store.folder(take["review_job"]) / "plan.json"
                if review.is_file():
                    issues = read(review)["issues"]
                    row["prior_take_observations"] = list(dict.fromkeys(issue["evidence"] for issue in issues))
            timeline.append(row)
        references = scene_card_evidence(render, scratch, scene, shots, plan, receipt)
        targets = [{**{key: item[key] for key in ("id", "name")}, "kind": item["role"].removesuffix("_card")}
                   for item, _ in references]
        if references:
            targets.insert(0, {"id": "style", "name": plan["story"]["style"], "kind": "style"})
        if prior is not None:
            references.append(prior)
        earlier_view = location_views.get(scene["location"])
        if earlier_view is not None:
            references.append(earlier_view)
        images = sheets + references
        props = dict.fromkeys(key for shot in shots for key in shot.get("prop_states", {}))
        data = {
            "title": plan["title"], "brief": plan.get("case", {}).get("brief", "")[:900],
            "scene": scene, "style": plan["story"]["style"],
            "cast": {key: plan["story"]["cast"][key] for key in scene["cast"]},
            "location": plan["story"]["locations"][scene["location"]],
            "props": {key: plan["story"]["props"][key] for key in props},
            "images_in_order": [item for item, _ in images], "shot_plan": timeline, "review_targets": targets,
            "shape": {"summary": "observation supported by images",
                      "anchor_checks": {target["id"]: {"status": "match | drift | unclear", "evidence": "visible comparison"}
                                        for target in targets},
                      "action_checks": {str(item["number"]): {"status": "shown | missing | unclear",
                                                              "evidence": "observed actions and panel times"}
                                        for item in timeline},
                      "findings": [{"shot": shots[0]["number"], "category": "prop",
                                    "severity": "major", "evidence": "visible issue and contact sheet times",
                                    "change": "precise correction for one retake"}]},
        }
        schema = None
        if final is not None:
            from .stage3d import json_object

            data.pop("shape")
            string = {"type": "string"}
            anchor = json_object({"status": {"enum": ["match", "drift", "unclear"]}, "evidence": string})
            action = json_object({"status": {"enum": ["shown", "missing", "unclear"]}, "evidence": string})
            finding = json_object({"shot": {"enum": [shot["number"] for shot in shots]},
                "category": {"enum": ["story", "framing", "movement", "character", "location", "prop", "style", "image"]},
                "severity": {"enum": ["major", "minor"]}, "evidence": string, "change": string})
            schema = json_object({"summary": string, "anchor_checks": json_object({target["id"]: anchor for target in targets}),
                "action_checks": json_object({str(shot["number"]): action for shot in shots}),
                "findings": {"type": "array", "items": finding, "maxItems": 8}})
        def with_frames(query):
            message = query["messages"][-1]
            content = [{"type": "text", "text": message["content"]}]
            for number, (item, path) in enumerate(images, 1):
                role = item["role"].replace("_", " ")
                description = f"Image {number}. {role}."
                if "shot" in item:
                    description += f" Shot {item['shot']}."
                if "name" in item:
                    description += f" {item['name']}."
                content.extend([{"type": "text", "text": description},
                                {"type": "image", "image": str(path.resolve())}])
            message["content"] = content
            return complete(query)

        direction = (
            "Assess the supplied frames as the finished cut. Use images_in_order to identify each image. "
            "Character cards fix face, hairstyle and costume; a location card fixes layout and major "
            "landmarks. A prop card fixes object design; the written timeline defines its current state and "
            "owner. Compare each review target explicitly in anchor_checks. For style, compare visible rendering "
            "medium and stylization, including facial proportions and textures when clear. A character wearing the "
            "same costume can still drift from stylized animation into realistic live action. Compare returning "
            "locations with earlier rendered views while allowing different camera angles. Use unclear if the "
            "required comparison is occluded, too small or outside the crop. The preceding scene end also shows "
            "what crosses that cut. "
            "Judge edge readability and material texture within the requested medium. Distinguish intentional "
            "depth of field or hand-drawn choices from a smeared subject, unstable facial detail, doubled limbs, "
            "melting backgrounds or textures changing between adjacent frames. Use image for a visible defect. "
            "Across frame panels and cut boundaries count the characters and verify where each person and prop came "
            "from. Flag duplication, unassigned foreground hands and invented props that appear without a planned cause. "
            "Shot sheets have six chronologically ordered panels read left to right, top row then bottom row. "
            "Their times align with the planned action. Fill action_checks for every shot. Compare the visible "
            "event and its consequence with the plan; a claimed state change needs visible evidence of both states. "
            "Use missing if the pictures show a contradictory outcome, such as a flame still burning in the closing "
            "panel after a planned extinguishing, or the actor still outside at the end of a planned entrance. "
            "For movement through space, compare body position against fixed landmarks and look for changing poses. "
            "Check speed against the panel times and the action. Flag a step, reach or reaction that visibly drifts at "
            "half speed, stays suspended, or never completes. Distinguish an intentional pause after a completed action. "
            "A person holding a walking pose in the same place is not evidence they traveled. Use unclear when a "
            "necessary body part is occluded or the decisive movement falls between samples. Judge only visible evidence. "
            "Ground a missing event in a major finding "
            "and propose an exact retake. IDs such as P1 refer to the named physical objects "
            "in props; no object needs the ID printed on it. Compare the visible shape and state with that "
            "object's reference in every shot where it is readable, especially on both sides of each cut. "
            "Check the silhouette, size relative to a hand or fixed landmark, color and a distinctive marking. "
            "A correct holder or color alone does not establish that it is the same object. "
            "For a direct handoff, look for the recipient "
            "supporting the object before the giver releases it, then check the closing owner and prop state. "
            "In a hand close-up, identify the owner from visible sleeves, a visible arm or established screen "
            "position. If cropped hands cannot be assigned to a person from these frames, report uncertainty "
            "instead of claiming a character was absent. Name the panel time for visible contact or release. "
            "Check scene progression, camera coverage, readable motion and visible continuity. Judge "
            "differences only where faces, costumes, props or landmarks are visible. If a movement is between "
            "samples, say it cannot be verified. Intentional viewpoint and location changes are fine. Use "
            "major for a plot, identity, location, action or prop continuity break, minor for a localized issue. "
            "Treat any prior_take_observations as claims to verify against the current cut. Retake only a "
            "confirmed problem, and preserve the authored camera direction, action timing and dialogue. "
            "Across a cut check who supports a tracked prop at the end and start. Flag a placement "
            "or transfer that has visibly happened before the shot assigned to show it. "
            "Return only the JSON shape and describe concrete frame evidence in the brief's language. "
            "If the frames support a coherent scene, use an empty findings array. Do not invent missing details. "
            "Include a finding for a major visible drift. Category must be story, framing, movement, character, "
            "location, prop, style or image."
        )
        if continuity:
            direction = (
                "Review the finished shots in the first labelled images. Use the shot numbers and local times printed "
                "above their panels. Use the following reference cards for identity and layout. The preceding end frame belongs to "
                "the previous cut. A different camera angle can change screen sides. For each required action "
                "say what visibly changes between specific times and set shown, missing or unclear. Use shown "
                "when the required action or its result is visible. Use missing only for a visible contradiction; "
                "use unclear when sampled frames do not resolve a gesture. Screen-side placements and scripted "
                "timing come from the current shot plan. Check who supports a tracked prop at each boundary and "
                "whether a duplicate person, detached limb or material face drift is visible. Consider prior "
                "take observations as claims, and report a new finding only with evidence from these frames. "
                "Check any prior opening observation against the finished footage at the start of that shot. "
                "When a registered wide view shows an earlier actor's station becoming empty, check for a shown "
                "departure or an obstruction. A changed crop can hide a station. "
                "Use major for a consequential story or continuity break. Preserve all scripted dialogue. "
                "Depth, frame edges and subject size can change through the planned tighter crops. Use the shared "
                "landmarks and their layout to identify an actual set change. For a shot with coverage, use "
                "its described camera plan and measured timing as the intended composition. If an action cannot be read, report what "
                "is obscured or outside the frame. Use the panel times to flag a "
                "movement that stalls, repeats, or visibly takes much longer than its planned beat. "
                "Give concise concrete observations and the smallest correction needed. The summary must agree "
                "with action_checks and findings. Return the supplied JSON shape."
            )
        result = ask(with_frames, f"scene {scene['number']} media", direction, data, 1800,
                     lambda raw: normalize_findings(raw, scene["number"], {s["number"] for s in shots}, targets,
                                                     timeline, require_actions=final is not None),
                     metrics, scratch, output_schema=schema)
        result["reference_evidence"] = [item for item, _ in references]
        result["opening_checks"] = [
            {"shot": shot["number"], "evidence": decision["evidence"]}
            for shot in shots
            if (decision := receipt["shots"][shot["number"] - 1].get("opening_review")) and not decision["approved"]
        ]
        observations.append(result)
        final_item, final_sheet = sheets[-1]
        final_frame = scratch / f"shot{final_item['shot']:02d}-end.png"
        with Image.open(final_sheet) as panel:
            panel.crop((panel.width * 2 // 3, panel.height // 2 + (18 if continuity else 0),
                        panel.width, panel.height)).save(final_frame)
        prior = ({"role": "preceding_scene_end", "shot": final_item["shot"], "time": final_item["times"][-1],
                  "sha256": final_item["sha256"]}, final_frame)
        if scene["location"] not in location_views:
            index = next((i for i, shot in enumerate(shots) if shot["camera"] == "wide"), 0)
            item, path = sheets[index]
            location_views[scene["location"]] = ({**item, "role": "earlier_location_view", "scene": scene["number"]}, path)
        write(job_root / "progress.json", {"step": scene["number"], "steps": len(scenes), "phase": "review"})
    if final is not None and media_hash(cut) != final:
        raise ValueError("The cut changed while it was being reviewed")
    result = {"title": plan["title"], "duration": plan["duration"], "scenes": observations}
    if len(scenes) > 1:
        summary = film_story_review(complete, plan, observations, metrics, scratch)
        if summary is not None:
            result["story_review"] = summary
    return result, metrics
