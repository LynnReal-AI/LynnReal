import shutil
import tempfile
import time
import uuid
from pathlib import Path

from .state import lock, read, write

MEDIA = {"image": ("file.jpg", "image/jpeg"), "video": ("file.mp4", "video/mp4"),
         "audio": ("file.wav", "audio/wav")}


def root(store, owner):
    base = store.root / "workspaces" / owner / "assets"
    base.mkdir(parents=True, exist_ok=True, mode=0o700)
    return base


def entry(store, owner, address):
    if address.startswith("assets/"):
        address = address.removeprefix("assets/")
    try:
        identity = uuid.UUID(address).hex
    except ValueError as exc:
        raise FileNotFoundError(address) from exc
    path = root(store, owner) / identity
    record = read(path / "asset.json")
    return record, path / MEDIA[record["type"]][0]


def listing(store, owner, project=None):
    rows = []
    for path in root(store, owner).glob("*/asset.json"):
        try:
            row = read(path)
        except FileNotFoundError:
            continue
        if project is None or row.get("project") == project:
            rows.append(row)
    return sorted(rows, key=lambda item: item["mtime"], reverse=True)


def add(store, owner, source, kind, name, project):
    base = root(store, owner)
    with lock(base / ".assets.lock"):
        if len(listing(store, owner)) >= 100:
            raise ValueError("素材库已达到 100 项。")
        identity = uuid.uuid4().hex
        filename, mime = MEDIA[kind]
        record = {
            "id": identity, "path": f"assets/{identity}", "name": Path(name or filename).name[:160],
            "type": kind, "size": source.stat().st_size, "mtime": time.time(),
            "mime": mime,
            "project": project, "dir": False,
        }
        with tempfile.TemporaryDirectory(prefix=".new-", dir=base) as folder:
            pending = Path(folder) / "asset"
            pending.mkdir()
            shutil.move(source, pending / filename)
            write(pending / "asset.json", record)
            pending.rename(base / identity)
        return record


def publish_video(store, owner, source, job):
    base = root(store, owner)
    identity = job["id"]
    target = base / identity
    with lock(base / ".assets.lock"):
        if target.exists() or len(listing(store, owner)) >= 100:
            return
        record = {
            "id": identity, "path": f"assets/{identity}",
            "name": f"{job['mode']}-{identity[:8]}.mp4", "project": job["project"],
            "type": "video", "mime": "video/mp4", "size": source.stat().st_size,
            "mtime": time.time(), "dir": False,
        }
        with tempfile.TemporaryDirectory(prefix=".new-", dir=base) as folder:
            draft = Path(folder) / "asset"
            draft.mkdir()
            try:
                (draft / "file.mp4").hardlink_to(source)
            except OSError:
                shutil.copyfile(source, draft / "file.mp4")
            write(draft / "asset.json", record)
            draft.rename(target)
