"""Verify worker-local copies of safetensors model components."""
from concurrent.futures import ThreadPoolExecutor
import argparse
import hashlib
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from .state import lock, read, write


def snapshot(source):
    shards = sorted(source.glob("*.safetensors"))
    if not shards:
        raise ValueError("The model component has no safetensors shards")
    metadata = [source / "config.json"]
    metadata.extend(path for name in ("model.safetensors.index.json", "generation_config.json",
                                      "diffusion_pytorch_model.safetensors.index.json")
                    if (path := source / name).is_file())
    files = {}
    for path in sorted(shards + metadata):
        stat = path.stat()
        files[path.name] = [stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_ino]
    return {"source": str(source), "files": files}


def destination(storage, state):
    key = hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()
    return Path(storage) / f"text-encoder-{key}"


def verified_copy(source, storage):
    state = snapshot(Path(source).resolve(strict=True))
    local = destination(storage, state)
    try:
        record = read(local / "VERIFIED.json")
        if record["snapshot"] == state and record["sha256"].keys() == state["files"].keys() and all(
            (local / name).stat().st_size == info[0] for name, info in state["files"].items()
        ):
            return local
    except (OSError, ValueError, KeyError):
        pass
    return None


def stage_text_encoder(source, storage):
    source = Path(source).resolve(strict=True)
    storage = Path(storage)
    storage.mkdir(mode=0o700, parents=True, exist_ok=True)
    state = snapshot(source)
    local = destination(storage, state)
    with lock(local.with_suffix(".lock")):
        if verified_copy(source, storage) == local:
            return local
        total = sum(info[0] for info in state["files"].values())
        if shutil.disk_usage(storage).free < total:
            raise OSError("Insufficient space for the worker-local component")
        with TemporaryDirectory(prefix=".text-encoder-", dir=storage) as directory:
            stage = Path(directory)

            def copy(name):
                digest = hashlib.sha256()
                with (source / name).open("rb") as reader, (stage / name).open("wb") as writer:
                    while chunk := reader.read(8 * 1024 * 1024):
                        digest.update(chunk)
                        writer.write(chunk)
                with (stage / name).open("rb") as data:
                    if hashlib.file_digest(data, "sha256").digest() != digest.digest():
                        raise ValueError("Worker-local component checksum differs")
                (stage / name).chmod(0o400)
                print(f"Verified {source.name} file {name}", flush=True)
                return name, digest.hexdigest()

            with ThreadPoolExecutor(max_workers=4) as pool:
                digests = dict(pool.map(copy, state["files"]))
            if snapshot(source) != state:
                raise ValueError("Source model component changed during staging")
            write(stage / "VERIFIED.json", {"snapshot": state, "sha256": digests})
            stage.rename(local)
    return local


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("storage", type=Path)
    arguments = parser.parse_args()
    stage_text_encoder(arguments.source, arguments.storage)
