"""Isolated, per-session hosting for the MIT-licensed Infinite Canvas runtime."""
import asyncio
from contextlib import contextmanager
import os
from pathlib import Path
import re
import shutil
import signal
import tempfile
import time
from dataclasses import dataclass

import httpx
import uvicorn
import websockets
from fastapi import Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse

from .models import LLM_MODEL
from .state import MODEL, available_video_models, read, write

CANVAS_ORIGIN = "http://127.0.0.1:18445"
MODEL_ORIGIN = "http://127.0.0.1:8000"
PUBLIC = Path(__file__).resolve().parents[1] / "vendor" / "canvas" / "dist" / "ui"
BRIDGE_API = re.compile(r"/(?:llm/v1/(?:models|chat/completions)|media/v1/(?:presets|videos(?:/queue|/[0-9a-f]{32}(?:/content)?)?))/?$")
CANVAS_API = re.compile(r"/api/(?:storage|assets|models|channels|archive|episode-render|workspace-config|canvas-traces|prompt-catalog)(?:/|$)")
STATIC = {"config.js", "canvas-theme.js", "logo.svg", "plugin-files-sw.js",
          "studio-tools.js", "studio-tools.css", "comfy-workflow.js", "story-workbench.js"}
CANVAS_PAGES = {"/", "/canvas", "/canvas/", "/create", "/create/"}
CATALOG_PATH = "/api/prompt-catalog/"
PROXY_HEADERS = {"content-type", "content-length", "range", "accept", "if-none-match", "if-modified-since",
                 "prefer", "x-canvas-client-id"}
RESPONSE_HEADERS = {"content-type", "content-length", "content-range", "accept-ranges", "etag", "x-accel-buffering",
                    "x-canvas-updated-at"}


def canvas_scope(path):
    return (path in CANVAS_PAGES
            or path in {"/health", "/config", "/events", "/api/network", "/api/tools", "/api/tools/list"}
            or path.startswith(("/canvas/", "/api/plugins", "/api/storage-inspection"))
            or CANVAS_API.match(path) is not None)


def model_target(value):
    from urllib.parse import urlsplit

    target = urlsplit(value)
    if (target.scheme, target.netloc) != ("http", "127.0.0.1:8000") or not BRIDGE_API.fullmatch(target.path):
        return None
    return target.path + ("?" + target.query if target.query else "")


def canvas_page(path):
    if path in CANVAS_PAGES or path == "/canvas/index.html":
        return FileResponse(PUBLIC / "index.html", media_type="text/html")
    source = (PUBLIC / path.lstrip("/")).resolve()
    if not source.is_relative_to(PUBLIC) or not source.is_file():
        return None
    if path.lstrip("/") in STATIC or path.startswith(("/assets/", "/agents/", "/icons/")):
        return FileResponse(source)
    return None


def channels(video):
    return [
        {"id": "studio-text", "name": LLM_MODEL, "baseUrl": MODEL_ORIGIN + "/llm/v1", "groups": [
            {"id": "studio-text", "name": "创作模型", "apiKey": "local-bridge",
             "models": [{"name": LLM_MODEL, "capability": "text", "scriptId": "openai-chat-text"}]}
        ]},
        {"id": "studio-video", "name": MODEL, "baseUrl": MODEL_ORIGIN + "/media/v1", "groups": [
            {"id": "studio-video", "name": "视频模型", "apiKey": "local-bridge",
             "models": [{"name": name, "capability": "video", "scriptId": "yingchang-h3-ref2va"}
                        for name in available_video_models(video)]}
        ]},
    ]


class BridgeServer(uvicorn.Server):
    @contextmanager
    def capture_signals(self):
        yield


class ModelResponse(Response):
    def __init__(self, app, target):
        super().__init__()
        self.app = app
        self.target = target

    async def __call__(self, scope, receive, send):
        path, _, query = self.target.partition("?")
        headers = [(key, value) for key, value in scope["headers"] if key.decode("ascii") in PROXY_HEADERS]
        headers.extend([(b"origin", CANVAS_ORIGIN.encode("ascii")), (b"accept-encoding", b"identity")])
        await self.app(dict(scope, path=path, raw_path=path.encode("ascii"),
                            query_string=query.encode("ascii"), headers=headers), receive, send)


@dataclass
class Instance:
    process: asyncio.subprocess.Process
    client: httpx.AsyncClient
    server: uvicorn.Server
    background: asyncio.Task
    socket: Path
    last_used: float
    active: int = 0


class Canvas:
    def __init__(self, settings, app):
        self.options = settings.get("canvas", {})
        self.video = settings.get("video", {})
        self.state = Path(settings["state"])
        self.app = app
        self.directory = None
        self.guard = asyncio.Lock()
        self.instances = {}

    @property
    def configured(self):
        return self.options.get("enabled", False)

    def model_app(self, owner):
        async def bridge(scope, receive, send):
            if scope["type"] != "http" or not BRIDGE_API.fullmatch(scope["path"]):
                await JSONResponse({"error": "Unknown model route"}, 404)(scope, receive, send)
                return
            scope = dict(scope, extensions={**scope.get("extensions", {}), "drama.canvas_owner": owner})
            await self.app(scope, receive, send)

        return bridge

    async def shutdown(self):
        async with self.guard:
            for owner in list(self.instances):
                await self.stop(owner)
            if self.directory is not None:
                shutil.rmtree(self.directory, ignore_errors=True)
                self.directory = None

    async def stop(self, owner):
        instance = self.instances.pop(owner)
        if instance.process.returncode is None:
            try:
                os.killpg(instance.process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                await asyncio.wait_for(instance.process.wait(), 4)
            except asyncio.TimeoutError:
                try:
                    os.killpg(instance.process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                await instance.process.wait()
        await instance.client.aclose()
        instance.server.should_exit = True
        try:
            await asyncio.wait_for(instance.background, 7)
        except asyncio.TimeoutError:
            pass
        shutil.rmtree(instance.socket.parent, ignore_errors=True)

    async def acquire(self, owner):
        async with self.guard:
            instance = self.instances.get(owner)
            if instance is not None and instance.process.returncode is None:
                instance.last_used = time.monotonic()
                instance.active += 1
                return instance
            if instance is not None:
                await self.stop(owner)
            now = time.monotonic()
            for uid, idle in list(self.instances.items()):
                if idle.process.returncode is not None or (idle.active == 0 and now - idle.last_used > 300):
                    await self.stop(uid)
            if len(self.instances) >= int(self.options.get("instances", 6)):
                idle = [(item.last_used, uid) for uid, item in self.instances.items() if item.active == 0]
                if not idle:
                    raise RuntimeError("All Canvas instances are busy")
                await self.stop(min(idle)[1])
            instance = await self.start(owner)
            instance.active += 1
            return instance

    async def start(self, owner):
        if self.directory is None:
            self.directory = Path(tempfile.mkdtemp(prefix="drama-canvas-"))
        sockets = self.directory / owner[:24]
        sockets.mkdir(mode=0o700)
        workspace = self.state / "workspaces" / owner / "canvas"
        workspace.mkdir(mode=0o700, parents=True, exist_ok=True)
        home = workspace / ".runtime"
        home.mkdir(mode=0o700, exist_ok=True)
        channel_path = workspace / "private" / "channels" / "channels.json"
        channel_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        stored = read(channel_path) if channel_path.exists() else {"key": "channels", "value": []}
        value = channels(self.video)
        if value != stored["value"]:
            write(channel_path, {**stored, "value": value})
        endpoint = sockets / "gateway.sock"
        server = BridgeServer(uvicorn.Config(self.model_app(owner), uds=str(endpoint), access_log=False,
                                               server_header=False, lifespan="off", timeout_graceful_shutdown=4))
        background = asyncio.create_task(server.serve())
        origin = sockets / "studio.sock"
        client = httpx.AsyncClient(transport=httpx.AsyncHTTPTransport(uds=str(origin)), base_url=CANVAS_ORIGIN,
                                   timeout=httpx.Timeout(900.0, connect=4.0), trust_env=False)
        try:
            for _ in range(100):
                if server.started:
                    break
                if background.done():
                    raise RuntimeError("Canvas model bridge exited")
                await asyncio.sleep(.05)
            if not server.started:
                raise RuntimeError("Canvas model bridge did not start")
            command = [
                self.options["sandbox"], "--unshare-all", "--die-with-parent", "--cap-drop", "ALL",
                "--ro-bind", "/usr", "/usr", "--ro-bind", "/lib", "/lib", "--ro-bind", "/lib64", "/lib64",
                "--symlink", "usr/bin", "/bin", "--dev", "/dev", "--tmpfs", "/tmp",
                "--ro-bind", self.options["release"], "/app", "--ro-bind", self.options["node"], "/runtime",
                "--ro-bind", self.options["tools"], "/media-bin",
                "--ro-bind", str(Path(__file__).with_name("canvas_sidecar.py")), "/launcher.py",
                "--bind", str(workspace), "/workspace", "--bind", str(sockets), "/run/canvas",
                "--clearenv", "--setenv", "LANG", "C.UTF-8", "--setenv", "HOME", "/workspace/.runtime",
                "--setenv", "PATH", "/runtime/bin:/media-bin:/usr/bin:/bin",
                "--setenv", "INFINITE_CANVAS_CONFIG_DIR", "/workspace/.runtime/config",
                "--chdir", "/workspace", "/usr/bin/python3", "/launcher.py",
            ]
            with (home / "canvas.log").open("ab") as log:
                process = await asyncio.create_subprocess_exec(
                    *command, stdout=log, stderr=log, start_new_session=True, env={},
                )
        except BaseException:
            await client.aclose()
            server.should_exit = True
            await background
            shutil.rmtree(sockets, ignore_errors=True)
            raise
        instance = Instance(process, client, server, background, origin, time.monotonic())
        self.instances[owner] = instance
        try:
            for _ in range(80):
                if process.returncode is not None:
                    raise RuntimeError("Canvas process exited")
                if origin.exists():
                    try:
                        if (await client.get("/health")).is_success:
                            return instance
                    except httpx.HTTPError:
                        pass
                await asyncio.sleep(.25)
            raise RuntimeError("Canvas startup timed out")
        except BaseException:
            await self.stop(owner)
            raise

    async def forward(self, request: Request):
        path = request.url.path
        page = canvas_page(path)
        if page is not None:
            return page
        if path.startswith("/canvas/") and path not in {"/canvas/state", "/canvas/result", "/canvas/activate"}:
            return FileResponse(PUBLIC / "index.html", media_type="text/html")
        owner = request.state.owner
        if path.startswith("/api/canvas-traces"):
            return Response(status_code=410)
        if path.startswith(CATALOG_PATH) and request.method in {"GET", "HEAD"}:
            name = path.removeprefix(CATALOG_PATH)
            if self.options.get("catalog") and re.fullmatch(r"[a-z0-9-]+\.json", name):
                local = Path(self.options["catalog"]) / name
                if local.is_file():
                    return FileResponse(local, media_type="application/json")
            return Response(status_code=404)
        if path.startswith("/api/plugins"):
            if path == "/api/plugins/index" and request.method == "GET":
                return JSONResponse({"version": 1, "plugins": []})
            if path == "/api/plugins/config" and request.method == "GET":
                return JSONResponse({"registry": "", "skipThirdPartyPlugins": False})
            if path == "/api/plugins/install":
                return JSONResponse({"code": "PLUGIN_DEVELOPMENT_ONLY"}, status_code=403)
            if path in {"/api/plugins/config", "/api/plugins/local-directory"}:
                return JSONResponse({"code": "PLUGIN_OPERATION_FAILED"}, status_code=403)
        if path == "/api/channels":
            public = channels(self.video)
            for channel in public:
                for group in channel["groups"]:
                    group["hasApiKey"] = True
                    group["apiKey"] = ""
            return JSONResponse({"channels": public})
        if not self.configured:
            return JSONResponse({"error": "画布服务尚未启用"}, 503)
        target = None
        if path == "/api/network":
            url = request.query_params.get("url", "")
            target = model_target(url)
        if path == "/api/network" and target is None:
            return JSONResponse({"error": "请使用工作区内置模型"}, 403)
        if target:
            # Video jobs and their status belong to the gateway, independent of the editor process.
            return ModelResponse(self.model_app(owner), target)
        if path == "/api/storage-inspection/open-folder":
            return Response(status_code=403)
        try:
            instance = await self.acquire(owner)
        except (RuntimeError, OSError):
            return JSONResponse({"error": "画布暂时无法启动"}, 503)
        raw = request.scope["raw_path"].decode("ascii")
        if request.url.query:
            raw += "?" + request.url.query
        return await self.proxy_response(instance.client, request, raw, release=lambda: self.release(instance))

    def release(self, instance):
        instance.active -= 1
        instance.last_used = time.monotonic()

    async def proxy_response(self, client, request, raw, *, release):
        headers = {key: value for key, value in request.headers.items() if key in PROXY_HEADERS}
        headers["origin"] = CANVAS_ORIGIN
        headers["accept-encoding"] = "identity"
        upstream = None
        try:
            req = client.build_request(request.method, raw, headers=headers,
                                       content=request.stream() if request.method not in {"GET", "HEAD"} else None)
            upstream = await client.send(req, stream=True)
        except BaseException as exc:
            release()
            if isinstance(exc, (httpx.HTTPError, OSError)):
                return JSONResponse({"error": "画布请求暂时不可用"}, 502)
            raise

        async def stream():
            try:
                async for chunk in upstream.aiter_raw():
                    yield chunk
            finally:
                await upstream.aclose()
                release()

        outgoing = {key: value for key, value in upstream.headers.items() if key in RESPONSE_HEADERS}
        return StreamingResponse(stream(), status_code=upstream.status_code, headers=outgoing)

    async def websocket(self, socket: WebSocket, owner):
        if socket.headers.get("sec-fetch-site") == "cross-site":
            await socket.close(code=4403)
            return
        try:
            instance = await self.acquire(owner)
        except (OSError, RuntimeError):
            await socket.close(code=1013)
            return
        url = CANVAS_ORIGIN.replace("http:", "ws:") + socket.url.path
        if socket.url.query:
            url += "?" + socket.url.query
        try:
            async with websockets.unix_connect(path=str(instance.socket), uri=url,
                                               origin=CANVAS_ORIGIN, max_size=32*1024*1024,
                                               proxy=None) as peer:
                await socket.accept()
                async def read_user():
                    async for msg in socket.iter_text():
                        await peer.send(msg)

                async def read_canvas():
                    async for msg in peer:
                        if isinstance(msg, str):
                            await socket.send_text(msg)
                        else:
                            await socket.send_bytes(msg)

                runners = [asyncio.create_task(read_user()), asyncio.create_task(read_canvas())]
                _, pending = await asyncio.wait(runners, return_when=asyncio.FIRST_COMPLETED)
                for task in pending:
                    task.cancel()
                await asyncio.gather(*runners, return_exceptions=True)
        except (OSError, WebSocketDisconnect, websockets.WebSocketException):
            pass
        finally:
            self.release(instance)
