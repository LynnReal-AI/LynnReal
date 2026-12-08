"""Anonymous studio projects and their short-drama workspace layout."""
from pathlib import Path
import tempfile
import time
import uuid

from .state import MODEL, lock, read, write


def first_episode(root):
    episodes = root / "剧集"
    episodes.mkdir(exist_ok=True)
    if any(episodes.iterdir()):
        return
    episode = episodes / "EP001"
    episode.mkdir()
    with (episode / "剧本.md").open("x", encoding="utf-8") as f:
        f.write("# EP001 剧本\n")



def root(store, owner):
    folder = store.root / "workspaces" / owner / "projects"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    return folder


def folder(store, owner, identity):
    try:
        valid = uuid.UUID(identity).hex == identity
    except ValueError:
        valid = False
    if not valid:
        raise FileNotFoundError(identity)
    return root(store, owner) / identity


def projects(store, owner):
    result = []
    for path in root(store, owner).iterdir():
        if path.name.startswith("."):
            continue
        try:
            result.append(read(path / "short-drama.json"))
        except FileNotFoundError:
            continue
    return sorted(result, key=lambda project: project["created"], reverse=True)


def create(store, owner, title):
    base = root(store, owner)
    with lock(base / ".projects.lock"):
        if len(projects(store, owner)) >= 100:
            raise ValueError("工作区已达到项目数量上限。")
        identity = uuid.uuid4().hex
        project = {"id": identity, "title": title, "created": time.time(), "episode": "EP001",
                   "production": {"target_video_model": MODEL, "video_prompt_dialect": "minimax-h3",
                                  "video_prompt_language": "zh-CN", "audio_generation": "same_pass"}}
        with tempfile.TemporaryDirectory(prefix=".new-", dir=base) as temporary:
            draft = Path(temporary) / "project"
            draft.mkdir(mode=0o700)
            write(draft / "short-drama.json", project)
            first_episode(draft)
            draft.rename(base / identity)
        return project


def read_episode(store, owner, identity):
    project = folder(store, owner, identity)
    record = read(project / "short-drama.json")
    path = project / "剧集" / record["episode"] / "storyboard.json"
    try:
        storyboard = read(path)
    except FileNotFoundError:
        storyboard = None
    return {"project": record, "storyboard": storyboard}


def publish_storyboard(store, owner, identity, job_id, created, plan):
    project = folder(store, owner, identity)
    record = read(project / "short-drama.json")
    episode = project / "剧集" / record["episode"]
    with lock(episode / ".storyboard.lock"):
        current = episode / "storyboard.json"
        if current.exists() and read(current)["created"] > created:
            return
        write(current, {"id": job_id, "created": created, "plan": plan})
