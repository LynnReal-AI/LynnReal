"""Project a frozen story and its available media for the creation canvas."""

from .state import read


ASSET_ROLES = {"character": "cast", "location": "locations", "prop": "props"}


def workbench(plan, root, identity, *, rendered):
    story = plan.get("story", {})
    base = f"/api/creation"
    review = root / "asset-review.json"
    decisions = (read(review).get("assets") or {}) if rendered and review.is_file() else {}
    assets = []
    for kind, catalog in ASSET_ROLES.items():
        for key, card in story.get(catalog, {}).items():
            name = f"{kind}-{key}"
            image = root / "asset-refs" / name / "card.png"
            row = {"id": key, "kind": kind, **card}
            if rendered and image.is_file():
                row["image"] = f"{base}/card/{identity}/{name}"
            if rendered and (root / "stage3d" / f"{name}.glb").is_file():
                row["mesh"] = f"{base}/mesh/{identity}/{name}"
            if kind == "character" and rendered and image.with_name("voice.wav").is_file():
                row["voice_audio"] = f"{base}/voice/{identity}/{key}"
            if name in decisions:
                row["review"] = decisions[name]
            assets.append(row)
    shots = []
    for shot in plan.get("shots", ()):
        number = shot["number"]
        folder = root / f"shot{number:02d}"
        row = {"number": number}
        if rendered and (root / "stage3d" / f"shot-{number}.png").is_file():
            row["layout"] = f"{base}/shot/{identity}/{number}/layout"
        if rendered and (folder / "adopted-take.json").is_file():
            take = read(folder / "adopted-take.json")
            row["take_review"] = {key: take[key] for key in ("status", "evidence", "take") if key in take}
        if rendered and (folder / "storyboard.png").is_file():
            row["image"] = f"{base}/shot/{identity}/{number}/storyboard"
        if rendered and (folder / "video.mp4").is_file() and (
            (folder / "metrics.json").is_file() or (root / "production.json").is_file()
        ):
            row["video"] = f"{base}/shot/{identity}/{number}/video"
        shots.append(row)
    return {"assets": assets, "shots": shots}


def board_plan(folder, rendered, fallback=None):
    files = ("SHOT_PLAN.json",) if rendered else ("plan.json", "approved-storyboard.json", "workbench-plan.json")
    for filename in files:
        if (folder / filename).is_file():
            return read(folder / filename)
    return fallback
