import hashlib
import json
import re
import shutil
import struct
import tempfile
import time
import uuid
from pathlib import Path, PurePosixPath
from urllib.parse import quote, urlsplit

import httpx

from .state import DIRECTOR_MODEL, DISTILL_MODELS, MODEL, VIDEO_MODELS, available_video_models, lock, read, write
from .omni_release import REPOSITORIES, inspect as inspect_release, packages

LLM_MODEL = "qwen3.8-27B-vision-generation"
ENCODER_MODEL = "LynnReal-Omni 文本编码器"
HUBS = {"huggingface": "huggingface.co", "mirror": "hf-mirror.com"}
REPO = re.compile(r"[\w.-]+/[\w.-]+", re.ASCII)
REVISION = re.compile(r"[\w.-]+(?:/[\w.-]+)*", re.ASCII)
GIB = 2**30
TRANSIENT_DOWNLOAD_STATUS = {408, 429, 500, 502, 503, 504}


def model_name(name, precision):
    return f"{name} {precision}" if precision in {"fp8", "int8", "nvfp4"} else name


def precision(path):
    if not path or not path.is_dir():
        return None
    for name in ("config.json", "quantization_config.json", "quantize_config.json", "hf_quant_config.json"):
        try:
            data = read(path / name)
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        config = data.get("quantization_config") or data.get("quantization") or data
        if not isinstance(config, dict):
            continue
        hints = " ".join(str(config.get(key, "")) for key in
                         ("quant_algo", "quant_method", "format", "weight_dtype", "scheme")).lower()
        for label, aliases in (("nvfp4", ("nvfp4", "float4")), ("fp8", ("fp8", "float8")),
                               ("int8", ("int8", "w8a8")), ("mixed", ("mixed_precision",))):
            if any(alias in hints for alias in aliases):
                return label
        if config.get("load_in_8bit"):
            return "int8"
        groups = config.get("config_groups") or {}
        formats = {(weights.get("type"), weights.get("num_bits"))
                   for group in groups.values() if isinstance(group, dict)
                   for weights in (group.get("weights"),) if isinstance(weights, dict)} if isinstance(groups, dict) else set()
        if ("float", 8) in formats:
            return "fp8"
        if ("int", 8) in formats:
            return "int8"
    declared = re.search(r"(?:^|[-_ .])(nvfp4|fp8|int8)(?:[-_ .]|$)", path.name, re.I)
    dtypes = set()
    for weights in sorted(path.glob("*.safetensors")):
        try:
            with weights.open("rb") as stream:
                size, = struct.unpack("<Q", stream.read(8))
                if 0 < size <= 16 * 1024**2:
                    header = json.loads(stream.read(size))
                    dtypes.update(value["dtype"] for key, value in header.items()
                                  if key.endswith(".weight") and isinstance(value, dict) and "dtype" in value)
        except (OSError, ValueError, struct.error):
            continue
    if any(value.startswith("F8") for value in dtypes):
        return "fp8"
    if "I8" in dtypes:
        return "int8"
    if declared:
        return declared.group(1).lower()
    if "BF16" in dtypes:
        return "bf16"
    if "F16" in dtypes:
        return "fp16"
    if "F32" in dtypes:
        return "fp32"
    return None


def roots(settings, kind):
    listing = settings.get("models", {}).get("roots", {}).get(kind, [])
    for root in map(Path, listing):
        if root.is_dir():
            yield root
            yield from sorted(item for item in root.iterdir() if item.is_dir())


def discover(settings):
    result = {**settings, "video": dict(settings.get("video", {})), "llm": dict(settings.get("llm", {}))}
    if isinstance(harness := settings.get("harness"), dict) and harness.get("root"):
        result["harness"] = {
            "native_scene_takes": True,
            "native_verified_cut_positions": True,
            "native_joint_prop_actions": True,
            "native_contact_direction": True,
            "native_checked_openings": True,
            **harness,
        }
    video, llm = result["video"], result["llm"]
    if video.get("backend") == "omni2":
        options = settings.get("models", {})
        video["packages"] = packages([
            *options.get("roots", {}).get("video", ()),
            options.get("install_root", Path(settings["state"]).parent / "models"),
        ])
    elif not Path(video.get("checkpoint") or ".missing-checkpoint").is_dir():
        for option in roots(settings, "video"):
            if (option / "export_receipt.json").is_file() and (option / "transformer/config.json").is_file():
                video.update(checkpoint=str(option), conditioning_root=str(option))
                break
    if not Path(llm.get("model") or ".missing-llm").is_dir():
        candidates = []
        for option in roots(settings, "llm"):
            if not (option / "config.json").is_file():
                continue
            name = re.sub(r"[^a-z0-9]", "", option.name.lower())
            if "qwen" in name and "27b" in name:
                priority = 0 if option.name.casefold() == DIRECTOR_MODEL.casefold() else 1 if "visiongeneration" in name else 2
                candidates.append((priority, option))
        if candidates:
            llm["model"] = str(min(candidates)[1])
    if Path(llm.get("model", ".")).name.casefold() == DIRECTOR_MODEL.casefold():
        llm.setdefault("backend", "director")
        llm.setdefault("endpoint", "http://127.0.0.1:8000")
    return result


def inventory(settings):
    video, llm = settings["video"], settings["llm"]
    checkpoint = Path(video["checkpoint"]) if video.get("checkpoint") else None
    text = Path(video["conditioning_root"]) / "text_encoder" if video.get("conditioning_root") else None
    llm_path = Path(llm["model"]) if llm.get("model") else None
    result = []
    if video.get("backend") == "omni2":
        found = video.get("packages", {})
        for name, row in found.items():
            result.append(dict(kind="video", name=name, precision=row["precision"], source="local", usable=True,
                               default=name == next(iter(found)), on_disk=True))
        if found:
            result.append(dict(kind="encoder", name=ENCODER_MODEL, precision="bf16",
                               source="local", usable=True, default=True, on_disk=True))
    if checkpoint and (checkpoint / "transformer/config.json").is_file():
        detected = precision(checkpoint / "transformer") or precision(checkpoint) or "bf16"
        for name, dtype in VIDEO_MODELS.items():
            result.append(dict(kind="video", name=name, precision=dtype, source="local", usable=True,
                               default=dtype == detected, on_disk=dtype == detected))
        available = available_video_models(video)
        for name, dtype in DISTILL_MODELS.items():
            if name in available:
                result.append(dict(kind="video", name=name, precision=dtype, source="local", usable=True,
                                   default=False, on_disk=dtype == "bf16"))
    if text and text.is_dir():
        detected = precision(text) or "bf16"
        for dtype in ("bf16", "nvfp4"):
            result.append(dict(kind="encoder", name=model_name(ENCODER_MODEL, dtype),
                               precision=dtype, source="local", usable=True, default=dtype == detected,
                               on_disk=dtype == detected))
    if llm_path and (llm_path / "config.json").is_file():
        director = llm.get("backend") == "director"
        if director:
            from .sglang import director_ready
        name = DIRECTOR_MODEL if director else LLM_MODEL
        result.append(dict(kind="llm", name=name, precision=precision(llm_path), source="local",
                           usable=director_ready(llm) if director else bool(llm.get("adapter")),
                           default=True, on_disk=True))
    seen = {item.resolve() for item in (checkpoint, text, llm_path) if item}
    for kind in ("video", "encoder", "llm"):
        if video.get("backend") == "omni2" and kind == "video":
            continue
        for option in roots(settings, kind):
            component = option / "transformer" if kind == "video" and (option / "transformer").is_dir() else option
            if option.resolve() in seen or not (component / "config.json").is_file():
                continue
            detected = precision(component)
            if detected is None:
                continue
            seen.add(option.resolve())
            # A separate checkpoint needs an inference binding before it appears in the generation picker.
            name = {"video": MODEL, "encoder": ENCODER_MODEL, "llm": LLM_MODEL}[kind]
            result.append(dict(kind=kind, name=model_name(name, detected), precision=detected,
                               source="local", usable=False, on_disk=True))
    return result


def repo_id(value):
    if "://" in value:
        url = urlsplit(value)
        if (url.scheme != "https" or url.netloc not in HUBS.values() or url.query or url.fragment):
            raise ValueError("请输入 Hugging Face 仓库名称或仓库链接。")
        value = url.path.strip("/")
    if not REPO.fullmatch(value) or any(p in {".", ".."} for p in value.split("/")):
        raise ValueError("仓库格式为 用户名/仓库名。")
    return value


def allowed_file(name):
    path = PurePosixPath(name)
    if (path.is_absolute() or path.as_posix() != name or any(part.startswith(".") for part in path.parts) or "\\" in name
            or any(ord(c) < 32 for c in name)):
        return False
    return (path.suffix == ".safetensors" or path.name in {
        "config.json", "model_index.json", "generation_config.json", "adapter_config.json",
        "preprocessor_config.json", "processor_config.json", "tokenizer.json", "tokenizer_config.json",
        "special_tokens_map.json", "added_tokens.json", "vocab.json", "merges.txt", "tokenizer.model",
        "spiece.model", "chat_template.jinja", "scheduler_config.json", "quantize_config.json",
        "quantization_config.json", "hf_quant_config.json", "export_receipt.json", "sampling.json",
        "omni2_config.json", "modular_model_index.json", "projections.json", "chat_template.json",
        "video_preprocessor_config.json", "LICENSE", "NOTICE",
    } or path.name.endswith(".safetensors.index.json"))


def download(client, root, repo, revision, source, token, limit, report, destination=None):
    host = HUBS[source]
    origin = f"https://{host}"
    auth = {"Authorization": f"Bearer {token}"} if token else {}
    metadata_path = f"/api/models/{repo}/revision/{quote(revision, safe='')}"
    official = f"https://{HUBS['huggingface']}"
    library = root.parents[1]
    with lock(library / ".downloads.lock", blocking=False):
        report(0, 0)
        if destination is not None and destination.exists():
            if inspect_release(destination) and (destination / ".download.json").is_file():
                existing = read(destination / ".download.json")
                if existing["repo"] == repo and existing["revision"] == revision:
                    return existing["commit"]
            raise ValueError("已有同名模型目录。请先使用本地模型，或更改本机模型目录。")
        reply = None
        if source == "mirror" and not token:
            try:
                reply = client.get(origin + metadata_path, params={"blobs": "true"})
                if not reply.is_success or "json" not in reply.headers.get("content-type", ""):
                    reply = None
            except httpx.HTTPError:
                pass
        if reply is None:
            reply = client.get(official + metadata_path, params={"blobs": "true"}, headers=auth)
        if reply.status_code in (401, 403):
            raise ValueError("仓库需要有效的 Hugging Face Token 和访问权限。")
        reply.raise_for_status()
        metadata = reply.json()
        commit = metadata["sha"]
        if not re.fullmatch(r"[a-f0-9]{40}", commit):
            raise ValueError("无法确认模型版本。")
        files = [(row["rfilename"], row.get("size"), (row.get("lfs") or {}).get("sha256"))
                 for row in metadata["siblings"] if allowed_file(row["rfilename"])]
        if not any(name.endswith(".safetensors") for name, _, _ in files) or not all(
            type(size) is int and size >= 0 for _, size, _ in files
        ):
            raise ValueError("仓库缺少可下载的 Safetensors 权重或文件大小。")
        total = sum(size for _, size, _ in files)
        usage = sum(file.stat().st_size for file in library.glob("*/*/snapshot/**/*") if file.is_file())
        stage_root = destination.parent if destination is not None else root
        if destination is not None:
            usage += sum(file.stat().st_size for installed in stage_root.iterdir()
                         if (installed / ".download.json").is_file()
                         for file in installed.rglob("*.safetensors") if file.is_file())
        if total > limit - usage or total + GIB > shutil.disk_usage(stage_root).free:
            raise ValueError("模型超过当前下载空间。")
        report(0, total)
        with tempfile.TemporaryDirectory(dir=stage_root, prefix=".download-") as folder:
            path = Path(folder)
            done = 0
            for name, size, sha256 in files:
                target = path / name
                target.parent.mkdir(parents=True, exist_ok=True)
                suffix = f"/{repo}/resolve/{commit}/{quote(name, safe='/')}"
                if source == "mirror" and not token:
                    try:
                        fetch(client, target, origin + suffix, {}, size, sha256)
                    except (httpx.TransportError, httpx.HTTPStatusError):
                        fetch(client, target, official + suffix, auth, size, sha256)
                else:
                    fetch(client, target, official + suffix, auth, size, sha256)
                done += size
                report(done, total)
            if destination is not None:
                inspected = inspect_release(path)
                if not inspected or inspected[0] != REPOSITORIES[repo]["name"]:
                    raise ValueError("下载的文件与预期模型格式不符。")
                write(path / ".download.json", {"repo": repo, "revision": revision, "commit": commit})
                path.rename(destination)
            else:
                path.rename(root / "snapshot")
    return commit


def copy_checkpoint(response, target, size, sha256):
    response.raise_for_status()
    done = 0
    digest = hashlib.sha256() if sha256 else None
    with target.open("wb") as stream:
        for block in response.iter_bytes(1024 * 1024):
            done += len(block)
            if done > size:
                raise ValueError("文件大小与仓库记录不一致。")
            stream.write(block)
            if digest:
                digest.update(block)
    if done != size:
        raise ValueError("模型下载不完整。")
    if digest and digest.hexdigest() != sha256:
        raise ValueError("文件校验失败。")


def fetch(client, target, url, headers, size, sha256):
    for attempt in range(3):
        try:
            with client.stream("GET", url, headers=headers) as response:
                copy_checkpoint(response, target, size, sha256)
            return
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            if attempt == 2 or (isinstance(exc, httpx.HTTPStatusError)
                                and exc.response.status_code not in TRANSIENT_DOWNLOAD_STATUS):
                raise
            time.sleep(2**attempt)


class ModelLibrary:
    def __init__(self, settings):
        self.settings = settings
        options = settings.get("models", {})
        self.root = Path(options.get("download_root") or Path(settings["state"]) / "model-downloads")
        self.install_root = Path(options.get("install_root") or Path(settings["state"]).parent / "models")
        self.limit = int(options.get("download_limit_gib", 350)) * GIB
        self.cached = None

    def listing(self, owner, *, refresh=False):
        downloads = []
        for path in (self.root / owner).glob("*/download.json"):
            try:
                row = read(path)
            except (OSError, ValueError):
                continue
            if row["status"] == "downloading" or (row["status"] == "queued" and time.time() - row["created"] > 120):
                try:
                    with lock((self.root / ".downloads.lock"), blocking=False):
                        # A stopped gateway can leave an unfinished receipt.
                        if (path.parent / "snapshot").is_dir() or (
                            destination := self.destination(row)
                        ) is not None and (destination / ".download.json").is_file():
                            row = {**row, "status": "done"}
                        else:
                            row = {**row, "status": "failed", "message": "下载中断，请重试。"}
                except BlockingIOError:
                    pass
            downloads.append(row)
        if refresh or self.cached is None or time.monotonic() - self.cached[0] > 30:
            discovered = discover(self.settings)
            if discovered["video"].get("backend") == "omni2":
                self.settings["video"].update(packages=discovered["video"]["packages"])
            self.cached = time.monotonic(), inventory(discovered)
        options = self.settings["video"].get("nvfp4_encoder", "nvfp4-auto")
        return {"models": self.cached[1], "downloads": sorted(downloads, key=lambda x: x["created"], reverse=True),
                "sources": list(HUBS), "encoder_backend": options, "recommended": list(REPOSITORIES.values())}

    def destination(self, row):
        if row["kind"] == "video" and row["repo"] in REPOSITORIES:
            return self.install_root / row["repo"].split("/")[1]
        return None

    def submit(self, owner, repo, revision, source, kind):
        repo = repo_id(repo)
        if not REVISION.fullmatch(revision) or any(p in {".", ".."} for p in revision.split("/")):
            raise ValueError("模型版本格式不正确。")
        root = self.root / owner
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        with lock(root / ".submit.lock"):
            existing = list(root.glob("*/download.json"))
            if len(existing) >= 20:
                for path in existing:
                    row = read(path)
                    if row["status"] == "failed":
                        shutil.rmtree(path.parent)
                if len(list(root.glob("*/download.json"))) >= 20:
                    raise ValueError("已达到模型下载记录上限。")
            identity = uuid.uuid4().hex
            target = root / identity
            target.mkdir(mode=0o700)
            row = dict(id=identity, repo=repo, revision=revision, source=source, kind=kind,
                       status="queued", created=time.time(), downloaded=0, total=0)
            write(target / "download.json", row)
        return row, target

    def run(self, row, target, token):
        index = target / "download.json"

        def report(done, total):
            row.update(status="downloading", downloaded=done, total=total)
            write(index, row)

        try:
            destination = self.destination(row)
            if destination is not None:
                destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with httpx.Client(follow_redirects=True, timeout=httpx.Timeout(75, connect=15),
                              max_redirects=8) as client:
                row["commit"] = download(client, target, row["repo"], row["revision"], row["source"], token,
                                         self.limit, report, destination=destination)
            path = destination or target / "snapshot"
            folder = {"video": "transformer", "encoder": "text_encoder"}.get(row["kind"])
            component = path / folder if folder and (path / folder).is_dir() else path
            row.update(status="done", precision=(REPOSITORIES[row["repo"]]["precision"] if destination
                                                  else precision(component)), usable=False)
            if destination is not None and self.settings["video"].get("backend") == "omni2":
                discovered = discover(self.settings)
                self.settings["video"].update(packages=discovered["video"]["packages"])
                row["usable"] = REPOSITORIES[row["repo"]]["name"] in discovered["video"]["packages"]
                self.cached = None
        except BlockingIOError:
            row.update(status="failed", message="已有模型正在下载，请稍后重试。")
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code
            message = {
                401: "仓库需要有效的 Hugging Face Token 和访问权限。",
                403: "下载源拒绝访问，请检查仓库权限或切换下载源。",
                404: "找不到这个模型版本或权重文件。",
                429: "下载源已限流，请稍后重试或使用 Hugging Face Token。",
            }.get(code, "模型下载失败，请检查仓库、权限和下载源。")
            row.update(status="failed", message=message)
        except (OSError, ValueError, KeyError, httpx.HTTPError) as exc:
            message = str(exc) if type(exc) is ValueError else ""
            row.update(status="failed", message=message or "模型下载失败，请检查仓库、权限和下载源。")
        write(index, row)
