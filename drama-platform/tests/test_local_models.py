import hashlib
import json
from pathlib import Path
from urllib.parse import unquote

import httpx

from drama import models
from drama.omni_release import BASE_BUNDLE, BUNDLES, FULL_COMPONENTS, packages
from drama.omni_worker import arguments
from drama.state import DISTILL_MODEL, MODEL


def fixture_files(model):
    _, _, backend, mode, steps = BUNDLES[model]
    recipe = dict(backend=backend, mode=mode, steps=steps)
    if mode == "adapter":
        recipe.update(base_model=BASE_BUNDLE, adapter="adapter_model.safetensors",
                      projection_state="projection_state/projections.json")
        files = {
            "adapter_config.json": {},
            "adapter_model.safetensors": b"adapter",
            "projection_state/projections.json": {"parameters": {"a": {"file": "shard.safetensors"}}},
            "projection_state/shard.safetensors": b"projections",
        }
    else:
        files = {
            "modular_model_index.json": {},
            "processor/tokenizer_config.json": {},
            "tokenizer/tokenizer_config.json": {},
            "scheduler/scheduler_config.json": {},
            "audio_scheduler/scheduler_config.json": {},
        }
        for component in FULL_COMPONENTS:
            files[f"{component}/config.json"] = {}
            files[f"{component}/model.safetensors.index.json"] = {"weight_map": {"a": "model.safetensors"}}
            files[f"{component}/model.safetensors"] = b"weights"
    files["omni2_config.json"] = recipe
    files[".ipynb_checkpoints/config.json"] = {"private": "not part of the release"}
    return {name: value if isinstance(value, bytes) else json.dumps(value).encode()
            for name, value in files.items()}


def test_recommended_downloads_are_validated_and_join_local_inventory(tmp_path, monkeypatch):
    settings = {"state": str(tmp_path / "state"), "video": {"backend": "omni2"}, "llm": {}}
    library = models.ModelLibrary(settings)
    client = httpx.Client
    monkeypatch.setattr(models.shutil, "disk_usage", lambda _: type("Disk", (), {"free": 500 * models.GIB})())

    repositories = {row["repo"]: fixture_files(row["name"]) for row in models.REPOSITORIES.values()}
    hosts = set()

    def hf_response(request):
        hosts.add(request.url.host)
        path = unquote(request.url.path)
        if path.startswith("/api/models/"):
            repo = path.removeprefix("/api/models/").split("/revision/")[0]
            return httpx.Response(200, json={"sha": "a" * 40, "siblings": [
                {"rfilename": name, "size": len(value), "lfs": {"sha256": hashlib.sha256(value).hexdigest()}}
                for name, value in repositories[repo].items()
            ]})
        repo, file = path[1:].split("/resolve/" + "a" * 40 + "/")
        return httpx.Response(200, content=repositories[repo][file])

    monkeypatch.setattr(models.httpx, "Client", lambda **kwargs: client(transport=httpx.MockTransport(hf_response), **kwargs))
    owner = "a" * 64
    for name in (DISTILL_MODEL, MODEL, *(key for key in BUNDLES if key not in (MODEL, DISTILL_MODEL))):
        repo = "stdstu123/" + BUNDLES[name][0]
        row, target = library.submit(owner, repo, "main", "mirror", "video")
        library.run(row, target, "test-token-only")
        assert row["status"] == "done", row.get("message")
        assert row["usable"] == (name != DISTILL_MODEL)
        assert "token" not in json.loads((target / "download.json").read_text())
    found = library.listing(owner, refresh=True)
    assert {row["name"] for row in found["models"] if row["kind"] == "video"} == BUNDLES.keys()
    assert all(row["repo"] in repositories for row in found["recommended"])
    assert hosts == {"huggingface.co"}
    assert not list(library.install_root.rglob(".ipynb_checkpoints"))

    (library.install_root / BASE_BUNDLE / "vae/model.safetensors").unlink()
    assert MODEL not in packages([library.install_root])
    assert DISTILL_MODEL not in packages([library.install_root])


def test_white_guidance_keeps_appearance_first_and_native_geometry(tmp_path):
    request = {"mode": "white", "height": 540, "seconds": 4, "seed": 23,
               "references": [{"name": "guide.mp4", "kind": "video"}, {"name": "look.jpg", "kind": "image"}]}
    flags = arguments(tmp_path / "input.json", request, {"path": "models/base"}, tmp_path / "native.mp4")
    assert flags[:2] == ["--task", "white-with-image"]
    assert flags[flags.index("--height") + 1] == "544"
    assert flags[flags.index("--frames") + 1] == "96"
    assert flags[-4:] == ["--ref", f"image:{tmp_path / 'look.jpg'}", "--ref", f"structure:{tmp_path / 'guide.mp4'}"]
