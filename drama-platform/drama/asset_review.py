"""Have the visual planner qualify reusable reference images before shot generation."""

import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from time import monotonic, sleep

from .creation import media_hash
from .production import defer_review
from .state import lock, read, write
from .story_plan import ask, text


def validate_asset_choices(output, cards):
    choices = output["assets"]
    if not isinstance(choices, dict) or choices.keys() != cards.keys():
        raise ValueError("Return one decision per reference ID")
    result = {}
    for key, decision in choices.items():
        selected = decision["selected"]
        approved = decision["approved"]
        images = cards[key]["images"]
        if selected not in images or type(approved) is not bool:
            raise ValueError("Choose an image belonging to this reference and state whether it qualifies")
        comparisons = {}
        if len(images) > 1:
            comparisons = decision["candidate_issues"]
            if not isinstance(comparisons, dict) or comparisons.keys() != set(images):
                raise ValueError("Assess the blockers for each supplied candidate before selecting one")
            if any(not isinstance(problems, list) or len(problems) > 8 for problems in comparisons.values()):
                raise ValueError("Candidate issues must be arrays of concise visible problems")
            comparisons = {name: [text(issue, "candidate issue", limit=210) for issue in problems]
                           for name, problems in comparisons.items()}
            if len(comparisons[selected]) > min(map(len, comparisons.values())) or approved != (not comparisons[selected]):
                raise ValueError("Choose the candidate with the fewest visible specification failures")
        evidence = text(decision["evidence"], "visible reference detail", limit=300)
        if evidence.casefold().rstrip(".") in {"visible detail", "visible evidence", "evidence", "reason"}:
            raise ValueError(f"Describe a visible feature of the selected image for {key}")
        result[key] = {
            "selected": selected,
            "approved": approved,
            "evidence": evidence,
            "correction": text(decision.get("correction", ""), "reference revision", empty=approved, limit=300),
            **({"candidate_issues": comparisons} if comparisons else {}),
        }
    return result


PROP_OBSERVATION_FIELDS = ("object", "body", "parts", "surroundings")
GEOMETRY_COUNTS = ("straight_edges", "through_openings")


def inspect_props(complete, with_images, cards, brief, label, metrics, checkpoint):
    from .stage3d import json_object

    images = [name for card in cards.values() for name in card["images"]]

    def verify_counts(row):
        result = {}
        for field in GEOMETRY_COUNTS:
            count = row.get(field)
            if count is not None and (type(count) is not int or not 0 <= count <= 64):
                raise ValueError("Use a nonnegative count or null if unspecified")
            result[field] = count
        if row.get("flat_outline") is not True:
            result["straight_edges"] = None
        return result

    def verify_targets(result):
        rows = result["targets"]
        if not isinstance(rows, list) or len(rows) != len(cards):
            raise ValueError("Give one geometry target for each prop")
        targets = {row["id"]: verify_counts(row) for row in rows}
        for geometry in targets.values():
            count = geometry["straight_edges"]
            if count is not None and count < 3:
                geometry["straight_edges"] = None
        if targets.keys() != cards.keys():
            raise ValueError("Use the exact catalog IDs")
        for row in rows:
            key = row["id"]
            quote = row.get("opening_evidence", "") or ""
            quote = quote.strip().casefold()
            sources = (brief.casefold(), cards[key]["direction"].casefold())
            topology = re.search(r"\b(?:holes?|openings?|apertures?|perforations?|cutouts?|solid|dis[ck]s?)\b|孔|镂空|实心|圆盘", quote)
            if not (quote and any(quote in source for source in sources) and topology):
                targets[key]["through_openings"] = None
            parts = row.get("fixed_parts", [])
            if not isinstance(parts, list) or len(parts) > 4:
                raise ValueError("List up to four explicitly counted parts")
            counts = {}
            for part in parts:
                name = text(part["part"], "part name", limit=80)
                evidence = text(part["evidence"], "part-count quote", limit=160).casefold()
                count = part["count"]
                if type(count) is not int or not 0 <= count <= 64:
                    raise ValueError("Use a nonnegative integer for a required part count")
                if any(evidence in source for source in sources):
                    counts[name] = count
            if counts:
                targets[key]["part_counts"] = counts
        return targets

    requirements = ask(complete, f"required geometry {label}", (
        "Read the brief and card descriptions. Return targets, an array containing one entry per prop "
        "ID. Set flat_outline to true only for an explicitly flat body with a polygonal profile, "
        "such as a triangular plate or a rectangular picture frame. For that flat profile record its "
        "outside straight edges, excluding the edges of notches. For a box, thick prism, or other "
        "volume set flat_outline to false and straight_edges to null; describe its volume in the "
        "subsequent geometry comparison. Record a required count of through-openings only when the source "
        "describes that topology. Quote that exact phrase in opening_evidence when the count is specified. "
        "A solid disk with an edge notch has no central "
        "opening. A named frame has an aperture unless it is described as filled. Infer a count "
        "when the physical description clearly fixes it. Ordinary containers can have mouths, torn materials can "
        "have gaps, and transparent strips can have perforations. Leave their counts null unless constrained by "
        "the actual description. Use null for unspecified geometry. In fixed_parts, transcribe any other "
        "explicit numeric requirements for visible components. Give the named part, its exact count, and "
        "an exact quote of the count from the source, including for details such as teeth, latches and buttons."
    ), {"brief": brief, "props": {key: card["direction"] for key, card in cards.items()},
        "shape": {"targets": [{"id": next(iter(cards)), "flat_outline": False,
                               "straight_edges": None, "through_openings": None, "opening_evidence": None,
                               "fixed_parts": [{"part": "part name", "count": 2, "evidence": "source quote"}]}]}},
       700, verify_targets, metrics, checkpoint)

    def verify_inventory(result):
        if name in result and isinstance(result[name], dict):
            result = result[name]
        if "object" not in result and "object_type" in result:
            result = {**result, "object": result["object_type"]}
        if any(field not in result for field in PROP_OBSERVATION_FIELDS):
            raise ValueError("Use exactly object, body, parts and surroundings for the single photo")
        observed = {field: text(result[field], field, limit=360) for field in PROP_OBSERVATION_FIELDS}
        observed.update(verify_counts(result))
        if named_parts:
            counts = result.get("part_counts", {})
            if not isinstance(counts, dict):
                raise ValueError("Report the visible count for each named part")
            observed["part_counts"] = {}
            for part in named_parts:
                value = counts.get(part)
                if value is not None and (type(value) is not int or not 0 <= value <= 64):
                    raise ValueError("Use a nonnegative count or null for an obscured part")
                observed["part_counts"][part] = value
        return observed

    inventory = {}
    parts_by_image = {image: tuple(requirements[key].get("part_counts", {}))
                      for key, card in cards.items() for image in card["images"]}
    for index, name in enumerate(images, 1):
        named_parts = parts_by_image[name]
        inventory[name] = ask(lambda q: with_images(q, [name]), f"object geometry {label}-{index}", (
            "Inventory the physical object in this single image from its appearance. Describe the outline, "
            "thickness and whether the body is flat, solid, hollow or open. Describe each long outside edge "
            "and whether the top has a flat edge or a pointed apex. Set flat_outline to true only "
            "when a planar polygonal profile of a flat object is clear. Count straight edges of that "
            "profile in its own plane. Use a null edge count for a volume, a curved profile, or an "
            "unclear shape. Count openings through the "
            "interior, including a central opening connected to the edge by a narrow split. A shallow notch "
            "at the edge or a painted marking is not an opening through the interior. "
            "The sides of a cup and an embossed mark do not form holes through the object. Identify "
            "attachments, materials and colored markings. Record any frame, background or graphic that "
            "is separate from the object in surroundings. Return one JSON entry indexed by the given image "
            "filename. Inside that entry use the exact field names from shape. For part_counts, use only "
            "counts you can see in this image. Use null for an obscured or ambiguous part."
        ), {"image": name, "shape": {name: {"object": "visible object type",
                  "body": "physical outline and structure", "parts": "visible details and locations",
                  "surroundings": "background or overlays", "flat_outline": False,
                  "straight_edges": None, "through_openings": None,
                  **({"part_counts": dict.fromkeys(named_parts)} if named_parts else {})}}},
           530, verify_inventory, metrics, checkpoint)

    fields = ("physical_geometry", "identifying_details")

    def verify_comparison(result):
        rows = result["comparisons"]
        if not isinstance(rows, list) or len(rows) != len(images):
            raise ValueError("Return exactly one comparison per image in the comparisons array")
        candidates = {row["image"]: row for row in rows}
        if candidates.keys() != set(images):
            raise ValueError("Give the exact image filenames from images_in_order in the image field")
        choices = {}
        for key, card in cards.items():
            options = card["images"]
            issues, evidence, repairs = {}, {}, {}
            for name in options:
                candidate = candidates[name]
                issues[name], evidence[name], repairs[name] = [], [], []
                for field in fields:
                    comparison = candidate[field]
                    if comparison["status"] not in ("match", "mismatch", "unclear"):
                        raise ValueError("Use match, mismatch or unclear for each observed requirement")
                    statement = text(comparison["evidence"], "observed geometry comparison", limit=300)
                    evidence[name].append(statement)
                    if comparison["status"] != "match":
                        issues[name].append(statement)
                for field in GEOMETRY_COUNTS:
                    expected = requirements[key][field]
                    if expected is None:
                        continue
                    visible = inventory[name][field]
                    if visible != expected:
                        feature = field.replace("_", " ")
                        mismatch = f"Expected {expected} {feature}. Observed {visible}."
                        evidence[name].append(mismatch)
                        issues[name].append(mismatch)
                        repairs[name].append(f"Use exactly {expected} {feature}.")
                for part, expected in requirements[key].get("part_counts", {}).items():
                    visible = inventory[name]["part_counts"][part]
                    if visible != expected:
                        mismatch = f"Required {part} count is {expected}. Observed count is {visible}."
                        evidence[name].append(mismatch)
                        issues[name].append(mismatch)
                        repairs[name].append(f"Show {part} clearly, with a count of exactly {expected}.")
            selected = min(options, key=lambda name: (len(issues[name]),
                candidates[name]["physical_geometry"]["status"] != "match"))
            approved = not issues[selected]
            direction = text(candidates[selected]["correction"], "prop revision", empty=True, limit=350)
            correction = " ".join([direction, *repairs[selected]]).strip()
            if not approved and not correction:
                raise ValueError("Provide a correction when a candidate fails")
            choices[key] = {
                "selected": selected, "approved": approved,
                "evidence": " ".join(evidence[selected]),
                "candidate_issues": issues,
                "correction": "" if approved else correction,
            }
        return choices

    comparison_fields = json_object({
        "status": {"enum": ["match", "mismatch", "unclear"]},
        "evidence": {"type": "string", "minLength": 1, "maxLength": 280},
    })
    comparison_schema = json_object({"comparisons": {
        "type": "array", "minItems": len(images), "maxItems": len(images),
        "items": json_object({"image": {"enum": images}, **dict.fromkeys(fields, comparison_fields),
                              "correction": {"type": "string", "maxLength": 300}}),
    }})
    # Compare the blind observations against the specification in a separate text-only pass.
    decisions = ask(complete, f"object specification {label}", (
        "Compare the observed reports to the requested physical prop in each card and any explicit "
        "requirement in the brief. Treat the reports as the only image evidence. For physical_geometry, "
        "compare the object type, depth and structure as well as the outline. A matching color or outline "
        "cannot compensate for a different topology or object type. A flat disk is solid unless a hole "
        "is specified. A frame follows its named outside outline. The required counts came from the "
        "brief independently of the pictures. A null count leaves it unspecified. Transparent material, ordinary "
        "open container mouths and described tears can match the intended design even when they look like a gap. "
        "For identifying_details compare the "
        "named colors, components, markings, count and placement. Count a surrounding frame or graphic "
        "as a prop feature only if the inventory says it is physically attached. Use unclear when an "
        "essential requirement cannot be verified. Ignore decoration that does not contradict the brief. "
        "For each field give the expected and observed feature, then its status. For a failing image, "
        "write a new image prompt describing only the intended object. Lead with its exact outline, "
        "the placement and number of parts, and the desired view. For a shape that has been confused with "
        "another object, describe its edges and connections in plain visual terms. Keep the requested "
        "material and colors. Keep the correction to a short sentence. For a passing image use an empty correction. "
        "Return a JSON object with only the key comparisons, an array with one entry per filename in images_in_order. "
        "Copy the filename exactly to the image field."
    ), {"brief": brief, "images_in_order": images,
        "specifications": {name: card["direction"] for card in cards.values() for name in card["images"]},
        "required_counts": requirements, "inventory": inventory, "shape": {"comparisons": [{
            "image": images[0],
            **{field: {"status": "match | mismatch | unclear", "evidence": "expected and observed feature"}
               for field in fields},
            "correction": "visual revision if this candidate fails",
        }]}}, 350 + 380 * len(images), verify_comparison, metrics, checkpoint, output_schema=comparison_schema)
    return decisions, inventory


def inspect_assets(folder, request, complete):
    from .stage3d import json_object

    reviewed, metrics, component_inventory = {}, [], {}
    props, other = {}, {}
    for key, card in request["cards"].items():
        (props if key.startswith("prop-") and not request.get("turnaround") else other)[key] = card

    def with_images(query, images):
        message = query["messages"][-1]
        message["content"] = [
            {"type": "text", "text": message["content"]},
            *({"type": "image", "image": str(folder / name)} for name in images),
        ]
        return complete(query)

    checkpoint = folder / "review"
    checkpoint.mkdir(mode=0o700, exist_ok=True)
    targets = list(props.items())
    for start in range(0, len(targets), 2):
        choices, observations = inspect_props(
            complete, with_images, dict(targets[start:start + 2]), request.get("brief", ""), start // 2 + 1, metrics, checkpoint
        )
        component_inventory.update(observations)
        reviewed.update(choices)

    targets = list(other.items())
    start = 0
    while start < len(targets):
        cards = {}
        images = []
        while len(cards) < 3 and start < len(targets):
            key, card = targets[start]
            if cards and len(images) + len(card["images"]) > 9:
                break
            cards[key] = card
            images.extend(card["images"])
            start += 1
        string = {"type": "string", "maxLength": 300}
        blocker = {"type": "string", "maxLength": 210}
        choices_schema = {}
        for key, card in cards.items():
            choices_schema[key] = json_object({"selected": {"enum": card["images"]},
                "approved": {"type": "boolean"}, "evidence": string, "correction": string,
                **({"candidate_issues": json_object({name: {"type": "array", "items": blocker, "maxItems": 8}
                                                      for name in card["images"]})}
                   if len(card["images"]) > 1 else {})})
        schema = json_object({"assets": json_object(choices_schema)})
        choices = ask(lambda query: with_images(query, images), f"reference images through {start}", (
            "Inspect production reference images in the declared candidate order and choose one image "
            "for each ID. Judge the requested medium on its own terms. A person reference should show one "
            "clear identity, face shape, hair and the fixed outfit. If the card calls for empty hands, flag held "
            "items or a loose prop sharing the character's silhouette. When the card direction specifies a turnaround, "
            "identify the view actually shown by each panel from left to right before approving. Verify a distinct "
            "front, profile and back where the subject is asymmetric. On a person, check face direction, ear visibility "
            "and which surfaces of the outfit are visible. Treat two backs as a missing profile. Verify the same "
            "finished treatment across all views. A featureless proxy mesh fails a live-action or finished illustrated "
            "reference. Look for the actual face, material texture and silhouette specified by the card. Verify the same "
            "proportions, identity, clothing or prop geometry across all views on white. Check prop connections and distinctive details. "
            "Compare cast IDs and flag near-identical "
            "faces unless required by the story. A set reference should be empty and show the fixed landmarks "
            "and their spatial relationship. Flag an incidental portable object obscuring the foreground or "
            "resembling part of the fixed set. Check the specified time of day, weather and color of light "
            "against the actual sky, windows and lit surfaces in the set image. Describe concrete visible "
            "evidence and give a specific correction "
            "if none qualifies. For several candidates, give the main visible blockers for each in candidate_issues "
            "and select the closest match even if none qualifies. Return only the supplied JSON shape."
        ), {"style": request["style"], "cards": cards, "shape": {"assets": {
            key: {"selected": item["images"][0], "approved": True, "evidence": "visible detail", "correction": "",
                  **({"candidate_issues": {name: [] for name in item["images"]}} if len(item["images"]) > 1 else {})}
            for key, item in cards.items()
        }}}, max(1500, 500 + 150 * len(cards) + 110 * len(images)),
            lambda raw: validate_asset_choices(raw, cards), metrics, checkpoint, output_schema=schema)
        reviewed.update(choices)
    return {"assets": reviewed, "observed_objects": component_inventory}, metrics


def asset_review_timeout(cards):
    image_count = sum(len(card["images"]) if isinstance(card, dict) else len(card[1]) for card in cards.values())
    return max(480, 180 + 75 * image_count)


def ask_about_assets(store, root, owner, style, cards, label, timeout=None, *, brief="", turnaround=False, defer=False):
    from PIL import Image

    if not cards or (not defer and not store.ready("llm")):
        return None
    sources, manifest = {}, {}
    for key, (direction, paths) in cards.items():
        filenames = []
        for index, source in enumerate(paths, 1):
            name = f"{key}-{index}.jpg"
            filenames.append(name)
            sources[name] = source
        manifest[key] = {"direction": direction, "images": filenames}
    fingerprint = {name: media_hash(source) for name, source in sources.items()}
    checkpoint = root / f"asset-review-{label}.json"
    with lock(root / ".asset-review.lock"):
        target = None
        if checkpoint.is_file():
            saved = read(checkpoint)
            if saved["images"] != fingerprint:
                raise ValueError("The supplied reference images changed during review")
            previous = store.folder(saved["id"])
            try:
                if read(previous / "state.json")["status"] not in {"failed", "canceled"}:
                    target = previous
            except FileNotFoundError:
                pass
        if target is None:
            with TemporaryDirectory(dir=store.jobs, prefix=".art-review-") as temp:
                thumbs = []
                for name, source in sources.items():
                    with Image.open(source) as image:
                        picture = image.convert("RGB")
                        picture.thumbnail((720, 480))
                        path = Path(temp) / name
                        picture.save(path, quality=93)
                        thumbs.append(path)
                queued = store.new(owner, {"kind": "llm", "operation": "harness_asset_review",
                                           "prompt": "Review production reference cards",
                                           "style": style, "cards": manifest, "brief": brief,
                                           "turnaround": turnaround}, thumbs, cost=0)
            target = store.folder(queued["id"])
            write(checkpoint, {"id": queued["id"], "images": fingerprint})
    if defer:
        defer_review(target)
    deadline = monotonic() + (timeout if timeout is not None else asset_review_timeout(cards))
    while monotonic() < deadline and target.is_dir():
        if (root / "state.json").is_file() and read(root / "state.json")["status"] == "canceled":
            raise ValueError("Production was canceled")
        row = read(target / "state.json")
        if row["status"] == "done":
            return read(target / "plan.json")["assets"]
        if row["status"] in {"failed", "canceled"}:
            break
        sleep(3)
    return None
