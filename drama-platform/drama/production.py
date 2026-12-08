"""Continue a canvas short film on the server, independent of the browser."""

from time import time

from .code_video.service import OPERATION as MESH_FILM
from .state import TERMINAL, lock, read


MAX_RECOVERIES = 3
PRODUCTION_VERSION = 7
REVIEW_OPERATIONS = {"harness_review", "harness_take_review", "harness_asset_review", "storyboard_choice"}


class ReviewPending(Exception):
    def __init__(self, identity):
        super().__init__("The rendered candidate is waiting for visual review")
        self.identity = identity


def review_available(store, row):
    if not (identity := row.get("waiting_review")):
        return True
    try:
        return read(store.folder(identity) / "state.json")["status"] in TERMINAL
    except FileNotFoundError:
        return True


def defer_review(target):
    row = read(target / "state.json")
    if row["status"] not in TERMINAL:
        raise ReviewPending(row["id"])


def defer_planning_for_review(store):
    queued = [row for _, row in store.list()
              if row["kind"] == "llm" and row["status"] == "queued" and row.get("operation") in REVIEW_OPERATIONS]
    if queued:
        raise ReviewPending(min(queued, key=lambda row: row["created"])["id"])


def scene_render_version(plan, harness=None):
    harness = harness or {}
    if (plan.get("continuous_coverage") and harness.get("native_scene_takes")
            and harness.get("native_verified_cut_positions")):
        if not harness.get("native_joint_prop_actions"):
            return 17
        if harness.get("native_contact_direction"):
            return 35 if plan.get("scene_blocking") else 29
        detector = harness.get("set_person_detector") or harness.get("alternate_coverage", {}).get("person_detector")
        if harness.get("native_registered_set_views", bool(detector)):
            return 25
        if any(shot.get("dialogue") for shot in plan["shots"]):
            return 24
        closing = plan["shots"][-1]
        return 23 if closing.get("transition") == "match" and closing.get("camera_move") else 21
    if plan.get("continuous_coverage") and any(shot.get("reuse_wide_camera") is True for shot in plan["shots"]):
        return 11
    return PRODUCTION_VERSION


def render_request(plan, profile, dit, *, harness=None):
    return {**profile, "plan_id": plan["id"], "kind": "video", "operation": "harness_render",
            "mode": "t2v", "prompt": plan["plan"]["title"], "seconds": plan["seconds"],
            "dit": dit, "project": plan.get("project"), "production_direction": True,
            "production_version": scene_render_version(
                plan["plan"], harness if profile.get("reference_mode") == "omni" else None)}


def production_view(store, plan):
    delivery = plan.get("delivery")
    if not delivery:
        return None
    result = {"status": delivery.get("status", "planning"), "profile": delivery["profile"]}
    if identity := delivery.get("render_id"):
        result["render_id"] = identity
        try:
            video = read(store.folder(identity) / "state.json")
        except FileNotFoundError:
            return result
        result["render_status"] = video["status"]
    return result


def recovery_progress(folder):
    saved = 0
    try:
        saved = len(read(folder / "approved-storyboard.json")["shots"])
    except FileNotFoundError:
        pass
    try:
        progress = read(folder / "progress.json")
        return max(saved, int(progress.get("milestone", progress.get("step", 0))))
    except FileNotFoundError:
        return saved


def recovery_count(row, step):
    return 0 if step > row.get("recovery_step", 0) else row.get("recoveries_at_step", 0)


def recovery_pending(row, folder):
    return row["status"] == "failed" and recovery_count(row, recovery_progress(folder)) < MAX_RECOVERIES


def recover(store, folder, row, now):
    if row["status"] != "failed":
        return
    step = recovery_progress(folder)
    count = recovery_count(row, step)
    service = {"requires": MESH_FILM} if row.get("operation") == MESH_FILM else {}
    if (count >= MAX_RECOVERIES or now - row.get("updated", now) < min(60, 3 * 2**count)
            or not store.ready(row["kind"], **service)):
        return
    if (row.get("operation") == "harness_render" and read(folder / "input.json")["reference_mode"] == "stage3d"
            and not store.ready("llm")):
        return
    store.update(folder, "queued", error=None, recoveries=row.get("recoveries", 0) + 1,
                 recovery_step=max(step, row.get("recovery_step", 0)), recoveries_at_step=count + 1)


def supervise(store, video_models, admit_video, *, harness=None):
    """Advance registered productions and retry failed stages under the queue lock."""
    with lock(store.root / "gateway.lock", blocking=False):
        rows = list(store.list())
        children = {row["production_plan_id"]: (folder, row) for folder, row in rows
                    if row.get("operation") == "harness_render" and row.get("production_plan_id")}
        now = time()
        for folder, plan in rows:
            if plan.get("operation") == MESH_FILM:
                recover(store, folder, plan, now)
                continue
            delivery = plan.get("delivery")
            if plan.get("operation") != "harness_plan" or not delivery:
                continue
            if delivery.get("status") in {"done", "stopped"}:
                continue
            if plan["status"] == "failed":
                recover(store, folder, plan, now)
                continue
            if plan["status"] != "done":
                continue
            if child := children.get(plan["id"]):
                video_folder, video = child
                if video["owner"] != plan["owner"]:
                    continue
                render_status = "rendering"
                if video["status"] == "done":
                    render_status = "done"
                elif video["status"] == "canceled":
                    render_status = "stopped"
                elif video["status"] == "failed":
                    render_status = "rendering" if recovery_pending(video, video_folder) else "blocked"
                    recover(store, video_folder, video, now)
                updated = {**delivery, "render_id": video["id"], "status": render_status}
                if updated != delivery:
                    store.update(folder, delivery=updated)
                continue
            profile = delivery["profile"]
            if profile["model"] not in video_models:
                waiting = "model_unavailable"
            elif not admit_video(plan["owner"], min(24, len(plan["plan"]["shots"]))):
                waiting = "waiting_video"
            else:
                payload = render_request(plan, profile, video_models[profile["model"]], harness=harness)
                video = store.new(plan["owner"], {**payload, "production_plan_id": plan["id"]}, [],
                                  cost=min(24, len(plan["plan"]["shots"])))
                store.update(folder, delivery={**delivery, "render_id": video["id"], "status": "rendering"})
                continue
            if delivery.get("status") != waiting:
                store.update(folder, delivery={**delivery, "status": waiting})
