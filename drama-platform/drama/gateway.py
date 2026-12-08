import asyncio
import base64
import binascii
import io
import hashlib
import json
import math
import secrets
import shutil
import tempfile
import time
from contextlib import suppress
from pathlib import Path
from typing import Literal

from fastapi import BackgroundTasks, FastAPI, Form, HTTPException, Request, UploadFile, WebSocket
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from pydantic import BaseModel, Field, SecretStr
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers

from . import assets, production, projects
from .canvas import Canvas, canvas_page, canvas_scope
from .code_video import service as mesh_film
from .long_story import MAX_CREATION_SECONDS
from .media import AUDIO_FORMATS, MediaError, dimensions, normalize
from .models import LLM_MODEL, ModelLibrary, discover
from .state import (
    ASPECTS, DISTILL_MODELS, HOUR, MODEL, MODES, RESOLUTIONS, TERMINAL,
    Store, available_video_models, config, lock, read, sampling_receipt, video_profile,
)

settings = discover(config())
store = Store(settings["state"])
web = Path(__file__).resolve().parents[1] / "web"
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
canvas = Canvas(settings, app)
model_library = ModelLibrary(settings)
app.router.add_event_handler("shutdown", canvas.shutdown)
COOKIE = "drama_session"
MAX_UPLOAD = 64 * 1024 * 1024
MAX_ACTIVE = int(settings.get("queue_limit", 4))
MAX_PER_SESSION = 2
TTL = int(settings.get("retention_hours", 24)) * HOUR
VIDEO_STATUS_TIMEOUT = 6
video_status_reads = {}
PAGE = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
    "/noto-ui.woff": ("noto-ui.woff", "font/woff"),
}


class Plan(BaseModel):
    brief: str = Field(min_length=1, max_length=5000)
    seconds: int = Field(default=30, ge=4, le=120)
    project: str | None = Field(default=None, max_length=32)


class DeliveryProfile(BaseModel):
    reference_mode: Literal["direct", "omni", "image", "stage3d"] = "direct"
    height: Literal[540, 720, 1080] = 540
    seed: int = Field(default=42, ge=0, le=2**32-1)
    model: str = Field(default=MODEL, max_length=100)


class CreationPlan(Plan):
    seconds: int = Field(default=30, ge=4, le=MAX_CREATION_SECONDS)
    previous_plan: str | None = Field(default=None, max_length=32)
    delivery: DeliveryProfile | None = None


class CreationRender(DeliveryProfile):
    plan_id: str = Field(min_length=32, max_length=32)
    retake_id: str | None = Field(default=None, max_length=32)
    retake_shot: int | None = Field(default=None, ge=1, le=MAX_CREATION_SECONDS // 4)
    retake_direction: str = Field(default="", max_length=500)
    retake_ending: str | None = Field(default=None, max_length=48)


class MeshFilm(Plan):
    style: Literal["3d", "realistic", "anime", "custom"] = "3d"
    custom_style: str = Field(default="", max_length=240)
    seed: int = Field(default=42, ge=0, le=2**32-1)
    appearance: str | None = Field(default=None, max_length=48)


@app.exception_handler(RequestValidationError)
async def bad_request(request, error):
    return JSONResponse({"detail": "请检查输入字段和取值。"}, status_code=422)


def anonymous(value):
    if len(value) != 64 or any(letter not in "0123456789abcdef" for letter in value):
        return None
    return hashlib.sha256(value.encode()).hexdigest()


@app.middleware("http")
async def request_policy(request: Request, call_next):
    internal_owner = request.scope.get("extensions", {}).get("drama.canvas_owner")
    is_canvas = canvas.configured and canvas_scope(request.url.path)
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        size = request.headers.get("content-length", "")
        if request.method != "DELETE" and (
            len(size) > 12 or not size.isdecimal() or int(size) > MAX_UPLOAD + 128 * 1024
        ):
            return JSONResponse({"detail": "请求超过 64 MB 或缺少长度。"}, status_code=413)
        same_origin_canvas = is_canvas and request.headers.get("sec-fetch-site") == "same-origin"
        if not internal_owner and (request.headers.get("sec-fetch-site") == "cross-site" or (
            request.headers.get("x-drama-request") != "1" and not same_origin_canvas
        )):
            return JSONResponse({"detail": "无效请求。"}, status_code=403)
    session = request.cookies.get(COOKIE, "")
    identity = internal_owner or anonymous(session)
    fresh = identity is None
    if fresh:
        session = secrets.token_hex(32)
        identity = anonymous(session)
    request.state.owner = identity
    result = await call_next(request)
    page = request.method == "GET" and result.headers.get("content-type", "").startswith("text/html")
    if fresh or (page and not internal_owner):
        result.set_cookie(COOKIE, session, max_age=7 * 24 * HOUR, httponly=True, samesite="lax",
                          secure=settings.get("secure_cookies", True))
    policy = "default-src 'self'; img-src 'self' blob:; media-src 'self' blob:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
    if is_canvas:
        policy = ("default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; "
                  "media-src 'self' blob: data:; connect-src 'self'; worker-src 'self' blob:; "
                  "frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
    static_asset = (canvas.configured and not fresh and request.method in {"GET", "HEAD"}
                    and request.url.path.startswith("/assets/") and result.status_code == 200)
    result.headers.update({
        "Cache-Control": "private, max-age=300" if static_asset else "private, no-store",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": policy,
    })
    return result


def visible(job, folder=None):
    fields = (
        "id", "created", "status", "kind", "prompt", "mode", "height", "seconds",
        "seed", "elapsed_seconds", "plan", "error", "aspect_ratio", "project", "operation",
        "requested_precision", "sampling", "review_job", "review_status", "recoveries",
    )
    result = {key: job[key] for key in fields if key in job}
    planning = job.get("operation") == "harness_plan"
    mesh = job.get("operation") == mesh_film.OPERATION
    if folder and (((job["status"] == "running" or job.get("waiting_review")) and (
        job["kind"] == "video" or planning or job.get("operation") == "harness_review"
    )) or (planning and job["status"] == "failed") or mesh):
        try:
            progress = read(folder / "progress.json")
            result["progress"] = {key: progress[key] for key in ("step", "steps", "phase", "scene") if key in progress}
        except FileNotFoundError:
            pass
        if planning and job["status"] == "failed" and result.get("progress", {}).get("phase") in {"storyboard", "treatment"}:
            scene = result["progress"].get("scene")
            location = f"第 {scene} 场分镜" if type(scene) is int else "故事大纲或分镜"
            result["error"] = f"{location}未通过校验。可以继续任务，已完成的步骤会保留。"
    if job.get("delivery"):
        result["delivery"] = production.production_view(store, job)
    if folder and (job.get("delivery") or job.get("production_plan_id") or mesh) and production.recovery_pending(job, folder):
        result.update(status="recovering", error=None)
    return result


def check_quota(request, kind, cost):
    check_owner_quota(request.state.owner, kind, cost)


def check_owner_quota(own, kind, cost):
    now = time.time()
    jobs = [row for _, row in store.list() if row["owner"] != "internal-canary"]
    active = [row for row in jobs if row["status"] not in TERMINAL]
    used = [row for row in jobs if row["owner"] == own and now - row["created"] < HOUR]
    if len(active) >= MAX_ACTIVE or sum(row["owner"] == own for row in active) >= MAX_PER_SESSION:
        raise HTTPException(429, "队列已满，请等当前任务完成。")
    if sum(row.get("internal", {}).get("cost", 1) for row in used) + cost > 24:
        raise HTTPException(429, "已达到当前工作区的小时额度。")
    if sum(now - row["created"] < HOUR and row["kind"] == kind for row in jobs) >= (
        12 if kind == "video" else 48
    ):
        raise HTTPException(429, "服务已达到当前的小时额度。")
    if not store.ready(kind):
        raise HTTPException(503, "推理节点还未就绪，请稍后重试。")


def supervise_creations():
    if not store.ready("llm") and not store.ready("video"):
        return

    def admit(owner_id, cost):
        try:
            check_owner_quota(owner_id, "video", cost)
        except HTTPException:
            return False
        return True

    production.supervise(store, available_video_models(settings["video"]), admit, harness=settings.get("harness"))


@app.on_event("startup")
async def start_creation_supervisor():
    import logging

    async def supervise():
        while True:
            try:
                await run_in_threadpool(supervise_creations)
            except BlockingIOError:
                pass
            except Exception:
                logging.getLogger(__name__).exception("Unable to advance short-film productions")
            await asyncio.sleep(3)

    app.state.creation_supervisor = asyncio.create_task(supervise())


@app.on_event("shutdown")
async def stop_creation_supervisor():
    app.state.creation_supervisor.cancel()
    with suppress(asyncio.CancelledError):
        await app.state.creation_supervisor


def enqueue(request, payload, files, cost):
    with lock(store.root / "gateway.lock"):
        check_quota(request, payload["kind"], cost)
        state = store.new(request.state.owner, payload, files, cost=cost)
        return visible(state)


@app.get("/api/status")
def status():
    acceleration = settings["video"].get("accelerator_status")
    fallback = acceleration is not None and (
        not acceleration["devices"] or any(not row["int8"] or not row["fp8"] for row in acceleration["devices"])
    )
    return {"model": MODEL, "video": store.ready("video"), "llm": store.ready("llm"),
            "accelerator_fallback": fallback}


@app.get("/api/jobs")
def jobs(request: Request):
    own = [visible(row, folder) for folder, row in store.list()
           if row["owner"] == request.state.owner and not row.get("continuation")]
    return sorted(own, key=lambda row: row["created"], reverse=True)[:60]


@app.get("/api/jobs/{identity}")
def job(request: Request, identity: str):
    try:
        row = read(store.folder(identity) / "state.json")
    except FileNotFoundError as exc:
        raise HTTPException(404, "任务不存在。") from exc
    if row["owner"] != request.state.owner:
        raise HTTPException(404, "任务不存在。")
    if continuation := row.get("continuation"):
        try:
            target = read(store.folder(continuation) / "state.json")
        except FileNotFoundError as exc:
            raise HTTPException(404, "任务不存在。") from exc
        if target["owner"] != row["owner"] or target.get("operation") != row.get("operation"):
            raise HTTPException(404, "任务不存在。")
        row, identity = target, continuation
    folder = store.folder(identity)
    if row["kind"] == "video" and row["status"] == "done" and "sampling" not in row:
        if receipt := sampling_receipt(folder):
            row["sampling"] = receipt
    return visible(row, folder)


@app.get("/api/jobs/{identity}/video")
def video(request: Request, identity: str):
    row = job(request, identity)
    path = store.folder(identity) / "video.mp4"
    if row["status"] != "done" or not path.is_file():
        raise HTTPException(404, "视频尚未生成。")
    return FileResponse(path, media_type="video/mp4", filename="lynnreal-omni.mp4",
                        content_disposition_type="inline")


@app.post("/api/plans", status_code=202)
def plan(request: Request, plan: Plan):
    brief = plan.brief.strip()
    if not brief:
        raise HTTPException(422, "请填写故事梗概。")
    project = validate_project(request, plan.project)
    return enqueue(request, {"kind": "llm", "prompt": brief, "seconds": plan.seconds, "project": project}, [], 1)


@app.get("/api/creation/status")
def creation_status():
    from .creation import harness_paths, image_provider
    from .shared_text_encoder import status as encoder_status

    models = [model for model in available_video_models(settings["video"]) if model in (MODEL, next(iter(DISTILL_MODELS)))]
    return {"harness": harness_paths(settings) is not None, "image": image_provider(settings) is not None,
            "stage3d": bool(settings.get("harness", {}).get("stage3d")),
            "code_video": {"configured": mesh_film.runtime(settings) is not None,
                           "llm": store.ready("llm", requires=mesh_film.OPERATION),
                           "video": store.ready("video", requires=mesh_film.OPERATION)},
            "retake_ending": store.ready("video", requires="retake_ending"),
            "llm": store.ready("llm"), "video": store.ready("video"), "text_encoder": encoder_status(settings),
            "models": models, "max_seconds": MAX_CREATION_SECONDS}


@app.post("/api/creation/plan", status_code=202)
def creation_plan(request: Request, body: CreationPlan):
    from .creation import harness_paths, image_provider

    if harness_paths(settings) is None:
        raise HTTPException(503, "创作 Agent 尚未配置。")
    if not (brief := body.brief.strip()):
        raise HTTPException(422, "请填写故事梗概。")
    delivery = None
    if body.delivery is not None:
        if body.delivery.reference_mode == "stage3d" and not settings.get("harness", {}).get("stage3d"):
            raise HTTPException(422, "3D 分镜尚未部署。")
        if body.delivery.reference_mode == "image" and image_provider(settings) is None:
            raise HTTPException(422, "请选择可用的参考图生成方式。")
        if body.delivery.model not in available_video_models(settings["video"]):
            raise HTTPException(422, "请选择工作区内置视频模型。")
        delivery = {"profile": body.delivery.model_dump(), "status": "planning"}
    project = validate_project(request, body.project)
    memory = None
    if body.previous_plan:
        previous = job(request, body.previous_plan)
        if previous.get("operation") != "harness_plan" or previous["status"] != "done":
            raise HTTPException(422, "请选择已完成的上一版分镜。")
        last = previous["plan"]
        memory = {key: last[key][:800] for key in ("title", "identity", "room")}
        memory["last_state"] = last["shots"][-1]["last"][:800]
        voices = {actor["name"]: actor["voice"] for actor in last.get("story", {}).get("cast", {}).values()
                  if actor.get("voice")}
        if voices:
            memory["voices"] = voices
    payload = {"kind": "llm", "operation": "harness_plan", "prompt": brief,
               "seconds": body.seconds, "project": project, "memory": memory}
    with lock(store.root / "gateway.lock"):
        if delivery:
            for folder, row in store.list():
                if (row["owner"] != request.state.owner or row.get("operation") != "harness_plan"
                        or row.get("continuation") or row["status"] == "canceled"
                        or row["prompt"] != brief or row.get("seconds") != body.seconds or row.get("project") != project
                        or row.get("delivery", {}).get("profile") != delivery["profile"]):
                    continue
                if read(folder / "input.json").get("memory") == memory:
                    return visible(row, folder)
            payload["delivery"] = delivery
        check_quota(request, "llm", 1)
        return visible(store.new(request.state.owner, payload, [], cost=1))


@app.post("/api/creation/render", status_code=202)
def creation_render(request: Request, body: CreationRender):
    from .creation import harness_paths, image_provider

    if harness_paths(settings) is None:
        raise HTTPException(503, "创作 Agent 尚未配置。")
    plan_row = job(request, body.plan_id)
    if plan_row.get("operation") != "harness_plan" or plan_row["status"] != "done":
        raise HTTPException(422, "请先生成分镜。")
    if not body.retake_id and (delivery := plan_row.get("delivery")) and delivery["status"] != "done":
        if identity := delivery.get("render_id"):
            return job(request, identity)
        raise HTTPException(409, "Agent 已登记成片任务，视频服务就绪后会自动继续。")
    if body.reference_mode == "image" and image_provider(settings) is None:
        raise HTTPException(422, "请先部署 Qwen2.1 Image，或选择 LynnReal-Omni 生成参考图。")
    models = available_video_models(settings["video"])
    if body.model not in models:
        raise HTTPException(422, "请选择工作区内置视频模型。")
    if body.reference_mode == "stage3d" and "stage3d" not in plan_row["plan"]:
        raise HTTPException(422, "请先通过 3D 分镜模式生成布局。")
    shots = plan_row["plan"]["shots"]
    if bool(body.retake_id) != bool(body.retake_shot) or (body.retake_direction.strip() and not body.retake_id):
        raise HTTPException(422, "请指定要补拍的镜头。")
    if body.retake_id:
        previous = job(request, body.retake_id)
        old = read(store.folder(body.retake_id) / "input.json")
        if (previous.get("operation") != "harness_render" or previous["status"] != "done"
                or old["plan_id"] != body.plan_id or not 1 <= body.retake_shot <= len(shots)):
            raise HTTPException(422, "补拍必须使用同一分镜的已完成成片。")
        if any(getattr(body, key) != old[key] for key in ("height", "model", "reference_mode")):
            raise HTTPException(422, "补拍须沿用原成片的分辨率、模型和参考方式。")
    harness = settings.get("harness") if body.reference_mode == "omni" else None
    version = (old.get("production_version", 0) if body.retake_id else
               production.scene_render_version(plan_row["plan"], harness))
    payload = {**body.model_dump(), "plan_id": plan_row["id"],
               "kind": "video", "operation": "harness_render", "mode": "t2v",
               "prompt": plan_row["plan"]["title"], "seconds": plan_row["seconds"], "dit": models[body.model],
               "project": plan_row.get("project"),
               "production_direction": old.get("production_direction", False) if body.retake_id else True,
               "production_version": version}
    if body.retake_ending:
        if not body.retake_id or body.reference_mode == "direct":
            raise HTTPException(422, "尾帧需要选定使用分镜参考的补拍镜头。")
        if not store.ready("video", requires="retake_ending"):
            raise HTTPException(503, "补拍尾帧服务尚未就绪。")
        row, image = media_entry(request, body.retake_ending)
        if row["type"] != "image":
            raise HTTPException(422, "请选择图片作为补拍尾帧。")
        with tempfile.TemporaryDirectory(dir=store.jobs, prefix=".retake-") as staging:
            ending = Path(staging) / "retake-ending.jpg"
            shutil.copyfile(image, ending)
            return enqueue(request, payload, [ending], 1)
    return enqueue(request, payload, [], 1 if body.retake_id else min(24, len(shots)))


@app.post("/api/creation/resume/{identity}", status_code=202)
def creation_resume(request: Request, identity: str):
    with lock(store.root / "gateway.lock"):
        row = job(request, identity)
        if row.get("operation") not in {"harness_plan", "harness_render", "harness_review", mesh_film.OPERATION} or row["status"] != "failed":
            raise HTTPException(422, "只能继续未完成的创作任务。")
        folder = store.folder(row["id"])
        if row["kind"] == "video" and row.get("operation") != mesh_film.OPERATION:
            source = store.folder(read(folder / "input.json")["plan_id"]) / "plan.json"
            if not source.is_file() and not (folder / "SHOT_PLAN.json").is_file():
                raise HTTPException(404, "原分镜已过期。")
        check_quota(request, row["kind"], 0)
        return visible(store.update(folder, "queued", error=None, recoveries_at_step=0))


@app.post("/api/creation/code-to-video-dit-render", status_code=202)
def start_mesh_film(request: Request, body: MeshFilm):
    if not (brief := body.brief.strip()):
        raise HTTPException(422, "请填写故事梗概。")
    custom_style = " ".join(body.custom_style.split())
    if body.style == "custom" and not custom_style:
        raise HTTPException(422, "请填写自定义风格。")
    if mesh_film.runtime(settings) is None or not store.ready("llm", requires=mesh_film.OPERATION):
        raise HTTPException(503, "网格创作服务尚未就绪。")
    project = validate_project(request, body.project)
    payload = {"kind": "llm", "operation": mesh_film.OPERATION, "mode": mesh_film.OPERATION,
               "prompt": brief, "height": mesh_film.HEIGHT, "seconds": body.seconds,
               "seed": body.seed, "style": body.style, "project": project}
    if body.style == "custom":
        payload["custom_style"] = custom_style
    cost = (body.seconds + 4) // 5
    if body.appearance is None:
        return enqueue(request, payload, [], cost)
    row, image = media_entry(request, body.appearance)
    if row["type"] != "image":
        raise HTTPException(422, "外观参考必须是图片。")
    with tempfile.TemporaryDirectory(dir=store.jobs, prefix=".mesh-reference-") as staging:
        reference = Path(staging) / "appearance.jpg"
        shutil.copyfile(image, reference)
        return enqueue(request, payload, [reference], cost)


def mesh_job(request, identity):
    row = job(request, identity)
    if row.get("operation") != mesh_film.OPERATION:
        raise HTTPException(404, "网格创作任务不存在。")
    folder = store.folder(row["id"])
    return row, folder, read(folder / "input.json")


@app.get("/api/creation/code-to-video-dit-render/{identity}")
def mesh_workbench(request: Request, identity: str):
    row, folder, inputs = mesh_job(request, identity)
    base = f"/api/creation/code-to-video-dit-render/{row['id']}/media"
    plan_path = folder / "plan.json"
    plan = read(plan_path) if plan_path.is_file() else {}
    coverage = folder / "renders" / inputs["style"] / "verification.json"
    close_views = {cut["to"] for cut in read(coverage).get("decoded_cuts", ())
                   if cut.get("opening_similarity_check") == "review"} if coverage.is_file() else set()
    shots = []
    for number, shot in enumerate(plan.get("shots", ()), 1):
        media = {}
        for asset in ("opening", "guide", "take"):
            path = mesh_film.shot_path(folder, inputs["style"], shot["id"], asset)
            if path is not None and path.is_file():
                media[asset] = f"{base}/{asset}?shot={number}"
        shots.append({**shot, "number": number, "similar_view": shot["id"] in close_views, **media})
    return {"title": plan.get("title"), "style": inputs["style"], "custom_style": inputs.get("custom_style", ""),
            "shots": shots,
            "appearance": f"{base}/appearance" if mesh_film.appearance_path(folder, inputs).is_file() else None,
            "mesh": f"{base}/mesh" if (folder / "structure/world.blend").is_file() else None,
            "program": f"{base}/program" if plan else None}


@app.get("/api/creation/code-to-video-dit-render/{identity}/media/{asset}")
def mesh_media(request: Request, identity: str,
               asset: Literal["mesh", "program", "appearance", "opening", "guide", "take"], shot: int = 0):
    _, folder, inputs = mesh_job(request, identity)
    if asset == "mesh":
        path, mime, attachment = folder / "structure/world.blend", "application/octet-stream", "world.blend"
    elif asset == "program":
        path, mime, attachment = folder / "scene.py", "text/plain", "scene.py"
    elif asset == "appearance":
        path = mesh_film.appearance_path(folder, inputs)
        mime, attachment = ("image/jpeg" if path.suffix == ".jpg" else "image/png"), None
    else:
        plan_path = folder / "plan.json"
        shots = read(plan_path)["shots"] if plan_path.is_file() else ()
        if not 1 <= shot <= len(shots):
            raise HTTPException(404, "镜头不存在。")
        path = mesh_film.shot_path(folder, inputs["style"], shots[shot - 1]["id"], asset)
        mime, attachment = ("image/png" if asset == "opening" else "video/mp4"), None
    if path is None or not path.is_file():
        raise HTTPException(404, "素材尚未生成。")
    return FileResponse(path, media_type=mime, filename=attachment)


@app.get("/api/creation/shot/{identity}/{number}/{asset}")
def creation_shot(request: Request, identity: str, number: int, asset: Literal["layout", "storyboard", "video"]):
    row = job(request, identity)
    if row.get("operation") != "harness_render" or not 1 <= number <= MAX_CREATION_SECONDS // 4:
        raise HTTPException(404, "镜头不存在。")
    root = store.folder(identity)
    if asset == "layout":
        path = root / "stage3d" / f"shot-{number}.png"
    else:
        path = root / f"shot{number:02d}" / ("video.mp4" if asset == "video" else "storyboard.png")
    if not path.is_file():
        raise HTTPException(404, "媒体尚未生成。")
    return FileResponse(path, media_type="video/mp4" if asset == "video" else "image/png")


@app.get("/api/creation/workbench/{identity}")
def creation_workbench(request: Request, identity: str):
    from .workbench import board_plan, workbench

    row = job(request, identity)
    identity = row["id"]
    operation = row.get("operation")
    if operation not in {"harness_plan", "harness_render"}:
        raise HTTPException(404, "制作任务不存在。")
    folder = store.folder(identity)
    rendered = operation == "harness_render"
    plan = board_plan(folder, rendered)
    if plan is None and rendered:
        plan_id = read(folder / "input.json")["plan_id"]
        plan = job(request, plan_id).get("plan")
    board = workbench(plan, folder, identity, rendered=rendered) if plan is not None else {"assets": [], "shots": []}
    if not rendered:
        if plan is not None:
            board["plan"] = plan
        try:
            board["creative_reply"] = read(folder / "creative-reply.json")
        except FileNotFoundError:
            pass
    return board


def creation_reply_snapshot(folder):
    from .creation import public_reply_text

    try:
        reply = read(folder / "qwen-reply.json")
    except FileNotFoundError:
        try:
            legacy = read(folder / "creative-reply.json")
        except FileNotFoundError:
            return None
        sections = [f"{label}\n{value}" for key, label in (
            ("story", "剧情构思"), ("camera", "镜头与声音"), ("continuity", "跨镜连续性"),
        ) if (value := public_reply_text(legacy.get(key, "")))]
        return {"text": "\n\n".join(sections), "finished": True}
    return {key: reply[key] for key in ("text", "reasoning", "finished") if key in reply}


@app.get("/api/creation/reply/{identity}")
async def creation_reply(request: Request, identity: str):
    row = await run_in_threadpool(job, request, identity)
    if row.get("operation") != "harness_plan":
        raise HTTPException(404, "创作回复不存在。")
    folder = store.folder(row["id"])

    async def events():
        def read_updates(number, opening):
            try:
                state = read(folder / "state.json")
            except FileNotFoundError:
                return True, True, None, None
            ended = state["status"] in TERMINAL
            terminal = ended
            if delivery := state.get("delivery"):
                terminal = (state["status"] == "canceled" or
                            (state["status"] == "failed" and not production.recovery_pending(state, folder)) or
                            delivery.get("status") in {"done", "stopped", "blocked"})
            reply = None if opening else creation_reply_snapshot(folder)
            outputs = folder / "qwen-output"
            try:
                output = read(outputs / f"{number}.json")
            except FileNotFoundError:
                output = None
            finished = ended or (outputs / f"{number + 1}.json").is_file()
            return terminal, finished, reply, output

        last = request.headers.get("last-event-id", "")
        number = int(last) + 1 if last.isascii() and last.isdecimal() and len(last) <= 6 else 1
        opening, previous, old_reply = number > 1, None, None
        last_sent = time.monotonic()
        yield ": connected\n\n"
        while not await request.is_disconnected():
            terminal, finished, reply, current = await run_in_threadpool(read_updates, number, opening)
            if reply is not None and reply != old_reply:
                opening, old_reply = reply["finished"], reply
                yield f"data: {json.dumps(dict(reply, id='opening'), ensure_ascii=False)}\n\n"
                last_sent = time.monotonic()
            if current is not None and (current != previous or finished):
                finished = current["finished"] or finished
                event = dict(current, id=number, finished=finished)
                if finished:
                    yield f"id: {number}\n"
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
                last_sent = time.monotonic()
                if finished:
                    number, previous = number + 1, None
                    continue
                previous = current
            if terminal:
                yield 'data: {"done":true}\n\n'
                return
            if time.monotonic() - last_sent >= 12:
                yield ": keep-alive\n\n"
                last_sent = time.monotonic()
            await asyncio.sleep(.12)

    return StreamingResponse(events(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})


@app.get("/api/creation/card/{identity}/{name}")
def creation_card(request: Request, identity: str, name: str):
    import re

    row = job(request, identity)
    if row.get("operation") != "harness_render" or re.fullmatch(r"(?:character-C|location-L|prop-P)[1-9][0-9]?", name) is None:
        raise HTTPException(404, "参考图不存在。")
    path = store.folder(identity) / "asset-refs" / name / "card.png"
    if not path.is_file():
        raise HTTPException(404, "参考图尚未生成。")
    return FileResponse(path, media_type="image/png")


@app.get("/api/creation/voice/{identity}/{character}")
def creation_voice(request: Request, identity: str, character: str):
    import re

    row = job(request, identity)
    if row.get("operation") != "harness_render" or re.fullmatch(r"C[1-9][0-9]?", character) is None:
        raise HTTPException(404, "角色录音不存在。")
    path = store.folder(identity) / "asset-refs" / f"character-{character}" / "voice.wav"
    if not path.is_file():
        raise HTTPException(404, "角色录音尚未生成。")
    return FileResponse(path, media_type="audio/wav")


@app.get("/api/creation/mesh/{identity}/{name}")
def creation_mesh(request: Request, identity: str, name: str):
    import re

    row = job(request, identity)
    if row.get("operation") != "harness_render" or re.fullmatch(r"(?:character-C|location-L|prop-P)[1-9][0-9]?", name) is None:
        raise HTTPException(404, "3D 模型不存在。")
    path = store.folder(identity) / "stage3d" / f"{name}.glb"
    if not path.is_file():
        raise HTTPException(404, "3D 模型尚未生成。")
    return FileResponse(path, media_type="model/gltf-binary", filename=path.name)


@app.get("/api/creation/review/{identity}")
def creation_review(request: Request, identity: str):
    row = job(request, identity)
    if row.get("operation") != "harness_render" or row["status"] != "done":
        raise HTTPException(404, "连续性记录尚未生成。")
    receipt = read(store.folder(identity) / "production.json")
    return {"cuts": receipt["continuity"]}


def owner(request):
    return request.state.owner


def validate_project(request, project):
    if project is not None:
        try:
            if not (projects.folder(store, owner(request), project) / "short-drama.json").is_file():
                raise FileNotFoundError(project)
        except FileNotFoundError as exc:
            raise HTTPException(404, "项目不存在。") from exc
    return project


class ProjectDraft(BaseModel):
    title: str = Field(min_length=1, max_length=100)


@app.get("/api/projects")
def project_list(request: Request):
    return projects.projects(store, owner(request))


@app.post("/api/projects", status_code=201)
def project_create(request: Request, draft: ProjectDraft):
    title = draft.title.strip()
    if not title:
        raise HTTPException(422, "请输入项目名称。")
    try:
        return projects.create(store, owner(request), title)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get("/api/projects/{identity}")
def project_detail(request: Request, identity: str):
    validate_project(request, identity)
    return projects.read_episode(store, owner(request), identity)


@app.get("/gw/api/me")
def workspace_identity():
    return {"name": "创作工作区", "role": "creator"}


@app.get("/gw/api/usage")
def workspace_usage(request: Request):
    own = [row for _, row in store.list() if row["owner"] == owner(request)]
    totals = {kind: sum(row["kind"] == kind for row in own) for kind in ("video", "llm")}
    return {"totals": totals, "completed": sum(row["status"] == "done" for row in own)}


@app.get("/gw/api/studio/status")
def studio_status():
    return {"state": "running"}


class ModelDownload(BaseModel):
    repo: str = Field(min_length=3, max_length=200)
    revision: str = Field(default="main", max_length=120)
    source: Literal["huggingface", "mirror"] = "huggingface"
    kind: Literal["video", "encoder", "llm"]
    token: SecretStr | None = Field(default=None, max_length=512)


@app.get("/gw/api/models")
def model_inventory(request: Request, refresh: bool = False):
    return model_library.listing(owner(request), refresh=refresh)


@app.post("/gw/api/models/downloads", status_code=202)
def model_download(request: Request, body: ModelDownload, background: BackgroundTasks):
    token = body.token.get_secret_value().strip() if body.token else ""
    if token and (not token.startswith("hf_") or not token[3:].isascii() or not token[3:].isalnum()):
        raise HTTPException(422, "请填写 Hugging Face 访问令牌。")
    try:
        row, target = model_library.submit(owner(request), body.repo.strip(), body.revision.strip(), body.source,
                                           body.kind)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    background.add_task(model_library.run, row, target, token)
    return row


@app.get("/gw/api/assets")
@app.get("/gw/api/assets/recent")
def list_assets(request: Request, project: str | None = None, limit: int = 60):
    project = validate_project(request, project)
    items = assets.listing(store, owner(request), project)
    persisted = {item["id"] for item in items}
    for folder, row in store.list():
        if (row["owner"] == owner(request) and row["id"] not in persisted
                and row["kind"] == "video" and row["status"] == "done"
                and (project is None or row.get("project") == project)):
            file = folder / "video.mp4"
            if file.is_file():
                items.append({"id": row["id"], "path": f"video/{row['id']}", "type": "video", "dir": False,
                              "name": f"{row['mode']}-{row['id'][:8]}.mp4", "mime": "video/mp4",
                              "size": file.stat().st_size, "mtime": row.get("updated", row["created"])})
    return {"path": "", "items": sorted(items, key=lambda item: item["mtime"], reverse=True)[:max(0,min(100,limit))]}


def media_entry(request, path):
    try:
        if path.startswith("video/"):
            identity = path.removeprefix("video/")
            row = job(request, identity)
            file = store.folder(identity) / "video.mp4"
            if row["kind"] != "video" or row["status"] != "done" or not file.is_file():
                raise FileNotFoundError(path)
            return {"name": "lynnreal-omni.mp4", "type": "video", "mime": "video/mp4"}, file
        return assets.entry(store, owner(request), path)
    except FileNotFoundError as exc:
        raise HTTPException(404, "素材不存在。") from exc


@app.get("/gw/api/assets/file")
@app.get("/media/files/{path:path}")
def asset_file(request: Request, path: str, download: int = 0):
    row, file = media_entry(request, path)
    return FileResponse(file, media_type=row["mime"], filename=row["name"] if download else None,
                        content_disposition_type="attachment" if download else "inline")


def normalize_upload(upload, stage, index, *, keep_audio=True):
    raw = stage / f"{index}.upload"
    try:
        with raw.open("wb") as stream:
            shutil.copyfileobj(upload.file, stream)
        return normalize(raw, upload.content_type or "", stage / f"ref{index}",
                         settings["media"], keep_audio=keep_audio, filename=upload.filename)
    except MediaError as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        raw.unlink(missing_ok=True)


@app.post("/gw/api/assets/upload", status_code=201)
def asset_upload(request: Request, file: UploadFile, project: str | None = Form(default=None)):
    project = validate_project(request, project)
    with lock(store.root / "ingress.lock"), tempfile.TemporaryDirectory(dir=store.jobs, prefix=".asset-") as folder:
        normalized, kind = normalize_upload(file, Path(folder), 0)
        try:
            return assets.add(store, owner(request), normalized, kind, file.filename, project)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc


def submit_video(request, prompt, mode, height, seconds, seed, references=(), saved=(), *,
                 aspect_ratio="16:9", project=None, precision=None):
    prompt = prompt.strip()
    count = len(references) + len(saved)
    expected = MODES[mode]
    if (not prompt or len(prompt) > 5000 or height not in RESOLUTIONS or not 4 <= seconds <= 15
            or aspect_ratio not in {*ASPECTS, "auto"} or count > (9 if mode == "ref2v" else 4)
            or (expected is not None and count != expected) or (expected is None and count == 0)):
        raise HTTPException(422, "请检查提示词、分辨率、画幅、时长和参考素材数量。")
    if seed is not None and (type(seed) is not int or not 0 <= seed < 2**53):
        raise HTTPException(422, "请检查采样种子。")
    project = validate_project(request, project)
    cost = 1 + (height - 540) // 180 + int((seconds - 4) // 4)
    with lock(store.root / "ingress.lock"), tempfile.TemporaryDirectory(dir=store.jobs, prefix=".upload-") as folder:
        check_quota(request, "video", cost)
        stage = Path(folder)
        inputs = [normalize_upload(upload, stage, i, keep_audio=mode != "white")
                  for i, upload in enumerate(references)]
        for i, path in enumerate(saved, start=len(inputs)):
            item, original = media_entry(request, path)
            name = stage / f"ref{i}{original.suffix}"
            if mode == "white" and item["type"] == "video":
                try:
                    name, _ = normalize(original, "video/mp4", stage / f"ref{i}", settings["media"], keep_audio=False)
                except MediaError as exc:
                    raise HTTPException(422, str(exc)) from exc
            else:
                shutil.copyfile(original, name)
            inputs.append((name, item["type"]))
        paths, kinds = zip(*inputs) if inputs else ((), ())
        if mode in {"i2v", "fl2v"} and any(kind != "image" for kind in kinds):
            raise HTTPException(422, "首帧和尾帧必须为图片。")
        if mode in {"white", "edit"} and (kinds.count("video") != 1 or (mode == "white" and count > 2)):
            raise HTTPException(422, "请提供一个源视频，外观参考使用图片。")
        if kinds.count("video") > 3:
            raise HTTPException(422, "一段最多使用三个视频参考。")
        if "audio" in kinds and (mode not in {"ref2v", "edit"} or all(kind == "audio" for kind in kinds)):
            raise HTTPException(422, "音频参考需搭配图像或视频，使用多参考或视频编辑模式。")
        if kinds.count("audio") > 3:
            raise HTTPException(422, "一段最多使用三个独立音频参考。")
        if aspect_ratio == "auto":
            try:
                visual = next((item for item in inputs if item[1] != "audio"), None)
                w, h = dimensions(*visual, settings["media"]) if visual else (16, 9)
            except (MediaError, OSError, IndexError, KeyError, ValueError) as exc:
                raise HTTPException(422, "无法读取参考素材的画幅。") from exc
            ratio = w / h
            aspect_ratio = min(ASPECTS, key=lambda key: abs(math.log(ratio / (ASPECTS[key][0] / ASPECTS[key][1]))))
        data = {"kind": "video", "mode": mode, "prompt": prompt, "height": height, "seconds": seconds,
                "seed": seed if seed is not None else secrets.randbits(32), "aspect_ratio": aspect_ratio,
                "project": project, "references": [{"name": path.name, "kind": kind} for path, kind in inputs]}
        if precision is not None:
            data["_precision_profile"] = precision
        return enqueue(request, data, paths, cost)


@app.post("/api/videos", status_code=202)
def create_video(
    request: Request, prompt: str = Form(max_length=5000),
    mode: Literal["t2v", "i2v", "fl2v", "ref2v", "white", "edit"] = Form(),
    height: int = Form(), seconds: float = Form(ge=4, le=15),
    seed: int | None = Form(default=None),
    references: list[UploadFile] = Form(default=[]), saved: list[str] = Form(default=[]),
    aspect_ratio: str = Form(default="16:9"), project: str | None = Form(default=None),
    model: str | None = Form(default=None),
    text_encoder: Literal["bf16", "nvfp4"] | None = Form(default=None),
):
    precision = video_precision(model or MODEL, text_encoder or "bf16") if model or text_encoder else None
    return submit_video(request, prompt, mode, height, seconds, seed, references, saved,
                        aspect_ratio=aspect_ratio, project=project, precision=precision)


class VideoTarget(BaseModel):
    aspect_ratio: str = "16:9"
    duration_seconds: float = Field(default=5, ge=4, le=15)
    short_edge: int = 540


class Condition(BaseModel):
    type: Literal["image", "video", "audio"] = "image"
    role: Literal["reference", "keyframe", "structure", "source"] = "reference"
    uri: str | None = Field(default=None, max_length=MAX_UPLOAD)
    path: str | None = Field(default=None, max_length=100)
    frame_index: int | None = None


class MediaVideo(BaseModel):
    task: Literal["t2va", "fl2va", "ref2va", "white", "edit"] = "ref2va"
    prompt: str = Field(min_length=1, max_length=5000)
    target: VideoTarget = Field(default_factory=VideoTarget)
    conditions: list[Condition] = Field(default=[], max_length=9)
    seed: int | None = Field(default=None, strict=True, ge=0, lt=2**53)
    project: str | None = None
    model: str = MODEL
    text_encoder: Literal["bf16", "nvfp4"] = "bf16"


@app.get("/media/v1/presets")
def media_presets():
    video = settings["video"]
    return {"video": {"tasks": ["t2va", "fl2va", "ref2va", "white", "edit"],
                      "aspect_ratios": ["auto", *ASPECTS], "short_edges": list(RESOLUTIONS),
                      "models": list(available_video_models(video)),
                      "text_encoders": ["bf16"] if video.get("backend") == "omni2" else ["bf16", "nvfp4"],
                      "max_ref_images": 9, "max_ref_audios": 3,
                      "duration_seconds": [4, 15], "configured": store.ready("video")}}


@app.get("/media/v1/videos/queue")
def media_queue():
    rows = [row for _, row in store.list() if row["kind"] == "video" and row["owner"] != "internal-canary"]
    waiting = sum(row["status"] == "queued" for row in rows)
    running = sum(row["status"] == "running" for row in rows)
    return {"available": store.ready("video"), "waiting": waiting, "running": running,
            "unfinished": waiting + running}


def video_precision(model, text_encoder):
    video = settings["video"]
    models = available_video_models(video)
    if video.get("backend") == "omni2":
        if not models:
            raise HTTPException(503, "请先在模型面板下载或扫描本机的 Omni 2 权重。")
        if text_encoder != "bf16":
            raise HTTPException(422, "当前发行权重使用自带的 BF16 文本编码器。")
        if model == MODEL and model not in models:
            model = next(iter(models))
        if model not in models:
            raise HTTPException(422, "本机没有此视频模型。")
        return {"dit": models[model], "encoder": "bf16", "model": model}
    if model not in models:
        raise HTTPException(422, "请选择工作区内置视频模型。")
    profile = video_profile(video, models[model], text_encoder)
    if model in DISTILL_MODELS:
        profile["model"] = model
    return profile


@app.post("/media/v1/videos", status_code=202)
def media_submit(request: Request, body: MediaVideo):
    precision = video_precision(body.model, body.text_encoder)
    task = body.task
    conditions = body.conditions
    if task == "fl2va":
        if any(item.role != "keyframe" for item in conditions):
            raise HTTPException(422, "首尾帧任务需要 keyframe 参数。")
        conditions = sorted(conditions, key=lambda item: item.frame_index == -1)
        if [item.frame_index for item in conditions] not in ([0], [0, -1]):
            raise HTTPException(422, "请提供首帧或首尾帧。")
    mode = {"t2va": "t2v", "fl2va": "fl2v", "ref2va": "ref2v", "white": "white", "edit": "edit"}[task]
    if task == "fl2va" and len(conditions) == 1:
        mode = "i2v"
    refs = []
    streams = []
    for condition in conditions:
        path = condition.path or condition.uri or ""
        if path.startswith("data:"):
            if refs:
                raise HTTPException(422, "上传素材和已有素材请分别提交。")
            metadata, _, encoded = path[5:].partition(",")
            media_type, _, encoding = metadata.partition(";")
            allowed = {"image": {"image/jpeg", "image/png", "image/webp"}, "video": {"video/mp4"},
                       "audio": AUDIO_FORMATS}[condition.type]
            if media_type not in allowed or encoding != "base64":
                raise HTTPException(422, "参考素材格式无效。")
            try:
                content = base64.b64decode(encoded, validate=True)
            except (binascii.Error, ValueError) as exc:
                raise HTTPException(422, "参考素材无法解码。") from exc
            streams.append(UploadFile(io.BytesIO(content), headers=Headers({"content-type": media_type})))
        else:
            if streams:
                raise HTTPException(422, "上传素材和已有素材请分别提交。")
            asset, _ = media_entry(request, path)
            if asset["type"] != condition.type:
                raise HTTPException(422, "参考素材类型和声明不一致。")
            refs.append(path)
    target = body.target
    return submit_video(request, body.prompt, mode, target.short_edge, target.duration_seconds, body.seed,
                        references=streams, saved=refs, aspect_ratio=target.aspect_ratio, project=body.project,
                        precision=precision)



@app.get("/media/v1/videos/{identity}")
async def media_job(request: Request, identity: str):
    try:
        store.folder(identity)
    except FileNotFoundError as exc:
        raise HTTPException(404, "视频任务不存在。") from exc
    key = (owner(request), identity)
    pending = video_status_reads.get(key)
    if pending is None:
        if len(video_status_reads) >= MAX_ACTIVE + 4:
            raise HTTPException(503, "任务状态暂时不可用，请稍后查询。")
        pending = asyncio.create_task(run_in_threadpool(job, request, identity))
        video_status_reads[key] = pending

        def forget(task):
            video_status_reads.pop(key, None)
            if not task.cancelled():
                task.exception()

        pending.add_done_callback(forget)
    try:
        row = await asyncio.wait_for(asyncio.shield(pending), VIDEO_STATUS_TIMEOUT)
    except TimeoutError as exc:
        raise HTTPException(503, "任务状态暂时不可用，请稍后查询。") from exc
    if row["kind"] != "video":
        raise HTTPException(404, "视频任务不存在。")
    if row["status"] == "done":
        row["platform"] = {"workspace_path": f"video/{identity}",
                           "url": f"/media/v1/videos/{identity}/content"}
    return row


@app.get("/media/v1/videos/{identity}/content")
def media_content(request: Request, identity: str):
    return video(request, identity)


@app.get("/media/health")
def media_health():
    return {"video": 200 if store.ready("video") else 503}


@app.api_route("/studio", methods=["GET", "HEAD"], include_in_schema=False)
@app.api_route("/studio/", methods=["GET", "HEAD"], include_in_schema=False)
@app.api_route("/portal", methods=["GET", "HEAD"], include_in_schema=False)
@app.api_route("/portal/", methods=["GET", "HEAD"], include_in_schema=False)
def portal():
    if canvas.configured:
        return RedirectResponse("/")
    return FileResponse(web / "index.html", media_type="text/html")


@app.api_route("/workspace", methods=["GET", "HEAD"], include_in_schema=False)
@app.api_route("/workspace/", methods=["GET", "HEAD"], include_in_schema=False)
@app.api_route("/legacy-portal/", methods=["GET", "HEAD"], include_in_schema=False)
def workspace():
    return FileResponse(web / "index.html", media_type="text/html")


@app.websocket("/events")
@app.websocket("/api/storage/events")
async def canvas_events(socket: WebSocket):
    identity = anonymous(socket.cookies.get(COOKIE, ""))
    if not identity or not canvas.configured:
        await socket.close(code=4401)
        return
    await canvas.websocket(socket, identity)


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant", "tool"]
    content: str | None = Field(default=None, max_length=6000)
    tool_calls: list[dict] | None = Field(default=None, max_length=8)
    tool_call_id: str | None = Field(default=None, max_length=100)


class ChatRequest(BaseModel):
    model: Literal["qwen3.8-27B-vision-generation", "qwen27b-v609"] = LLM_MODEL
    messages: list[ChatMessage] = Field(min_length=1, max_length=32)
    max_tokens: int = Field(default=512, ge=1, le=2048)
    stream: bool = False
    project: str | None = None
    tools: list[dict] = Field(default_factory=list, max_length=32)
    tool_choice: Literal["auto", "none"] = "auto"


@app.get("/llm/v1/models")
def llm_models():
    return {"object": "list", "data": [{"id": LLM_MODEL, "object": "model", "name": LLM_MODEL}]}


@app.post("/api/chat", status_code=202)
def chat_submit(request: Request, body: ChatRequest):
    messages = [row.model_dump(exclude_none=True) for row in body.messages]
    tools = body.tools if body.tool_choice == "auto" else []
    if (messages[-1]["role"] not in {"user", "tool"}
            or not messages[-1].get("content")
            or any(not row.get("content") and not row.get("tool_calls") for row in messages)
            or len(json.dumps([messages, tools], ensure_ascii=False)) > 32000):
        raise HTTPException(422, "请检查对话输入。")
    try:
        for row in messages:
            if row["role"] == "assistant":
                row.setdefault("content", "")
            for call in row.get("tool_calls", []):
                function = call["function"]
                if not isinstance(json.loads(function["arguments"]), dict) or not isinstance(function["name"], str):
                    raise ValueError
        for tool in tools:
            function = tool["function"]
            if tool["type"] != "function" or not isinstance(function["name"], str):
                raise ValueError
            parameters = function.get("parameters", {})
            if (not isinstance(parameters, dict)
                    or not isinstance(parameters.get("properties", {}), dict)
                    or not all(isinstance(item, dict) for item in parameters.get("properties", {}).values())
                    or not isinstance(parameters.get("required", []), list)
                    or not all(isinstance(item, str) for item in parameters.get("required", []))):
                raise ValueError
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(422, "请检查对话工具参数。") from exc
    project = validate_project(request, body.project)
    return enqueue(request, {"kind": "llm", "operation": "chat", "prompt": messages[-1]["content"],
                             "messages": messages, "tools": tools, "max_tokens": body.max_tokens,
                             "project": project}, [], 1)


def chat_reply(current, *, stream=False):
    result = current["plan"]
    message = {"role": "assistant", "content": result["text"]}
    calls = result.get("tool_calls", [])
    if calls:
        message["tool_calls"] = [dict(call, index=i) for i, call in enumerate(calls)] if stream else calls
    return {
        "id": current["id"], "object": "chat.completion.chunk" if stream else "chat.completion",
        "created": int(current["created"]), "model": LLM_MODEL,
        "choices": [{"index": 0, ("delta" if stream else "message"): message,
                     "finish_reason": "tool_calls" if calls else "stop"}],
    }


@app.post("/llm/v1/chat/completions")
async def llm_chat(request: Request, body: ChatRequest):
    queued = await run_in_threadpool(chat_submit, request, body)
    identity = queued["id"]
    if body.stream:
        async def events():
            for _ in range(240):
                if await request.is_disconnected():
                    return
                current = await run_in_threadpool(job, request, identity)
                if current["status"] == "done":
                    yield f"data: {json.dumps(chat_reply(current, stream=True), ensure_ascii=False)}\n\n"
                    yield "data: [DONE]\n\n"
                    return
                if current["status"] == "failed":
                    yield f"data: {json.dumps({'error':current['error']}, ensure_ascii=False)}\n\n"
                    return
                yield ": pending\n\n"
                await asyncio.sleep(3)

        return StreamingResponse(events(), media_type="text/event-stream")
    for _ in range(25):
        current = await run_in_threadpool(job, request, identity)
        if current["status"] == "done":
            return chat_reply(current)
        if current["status"] == "failed":
            raise HTTPException(502, current["error"])
        await asyncio.sleep(3)
    return JSONResponse({"id": identity, "status": current["status"], "url": f"/api/jobs/{identity}"}, 202)


@app.api_route("/{path:path}", methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
async def static(request: Request, path: str):
    route = "/" + path
    if canvas.configured:
        if request.method in {"GET", "HEAD"} and not canvas_scope(route):
            asset = canvas_page(route)
            if asset is not None:
                return asset
        if canvas_scope(route):
            return await canvas.forward(request)
    item = PAGE.get(route) if request.method in {"GET", "HEAD"} else None
    if item is None:
        return Response(status_code=404)
    name, mime = item
    return FileResponse(web / name, media_type=mime)
