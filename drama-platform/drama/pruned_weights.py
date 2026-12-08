"""Verify and stage the checkpoint ranges used with precomputed AdaLN."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from time import monotonic

from .state import lock, read, write


def transfer(stream, length, *sinks):
    while length:
        block = stream.read(min(length, 8 * 2**20))
        if not block:
            raise ValueError("Truncated checkpoint data")
        for sink in sinks:
            sink(block)
        length -= len(block)


def header_bytes(header):
    payload = json.dumps(header, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    payload += b" " * (-len(payload) % 8)
    return len(payload).to_bytes(8, "little") + payload


def shard_manifest(path, expected, names, skip):
    with path.open("rb") as stream:
        prefix = stream.read(8)
        header_size = int.from_bytes(prefix, "little")
        if len(prefix) != 8 or not 0 < header_size <= 100_000_000:
            raise ValueError(f"Invalid safetensors header in {path.name}")
        raw_header = stream.read(header_size)
        if len(raw_header) != header_size:
            raise ValueError(f"Truncated safetensors header in {path.name}")
        header = json.loads(raw_header)
        entries = sorted(((name, item) for name, item in header.items() if name != "__metadata__"),
                         key=lambda entry: entry[1]["data_offsets"])
        if names is not None and {name for name, _ in entries} != names:
            raise ValueError(f"Tensor keys differ from the index for {path.name}")
        skipped = {name for name, _ in entries if skip(name)}
        filtered = {"__metadata__": header["__metadata__"]} if "__metadata__" in header else {}
        ranges = []
        kept = 0
        end_of_header = len(prefix) + header_size
        for name, item in entries:
            if name in skipped:
                continue
            start, end = item["data_offsets"]
            length = end - start
            filtered[name] = dict(item, data_offsets=[kept, kept + length])
            kept += length
            if length:
                start += end_of_header
                if ranges and ranges[-1][0] + ranges[-1][1] == start:
                    ranges[-1][1] += length
                else:
                    ranges.append([start, length])

        header_out = header_bytes(filtered)
        raw_sha, keep_sha = sha256(prefix + raw_header), sha256(header_out)
        cursor = 0
        for name, item in entries:
            start, end = item["data_offsets"]
            if cursor != start or end < start:
                raise ValueError(f"Invalid tensor offsets in {path.name}")
            sinks = (raw_sha.update,) if name in skipped else (raw_sha.update, keep_sha.update)
            transfer(stream, end - start, *sinks)
            cursor = end
        if stream.read(1) or raw_sha.hexdigest() != expected:
            raise ValueError(f"Source checkpoint hash differs for {path.name}")
        return dict(header=filtered, ranges=ranges, bytes=len(header_out) + kept,
                    source_bytes=end_of_header + cursor, sha256=keep_sha.hexdigest())


def export_identity(checkpoint):
    return sha256((checkpoint / "export_receipt.json").read_bytes()).hexdigest()


def build_manifest(checkpoint, output):
    from .temporal import is_temporal

    receipt_path = checkpoint / "export_receipt.json"
    receipt_raw = receipt_path.read_bytes()
    receipt = json.loads(receipt_raw)
    transformer = checkpoint / "transformer"
    index = read(transformer / "diffusion_pytorch_model.safetensors.index.json")["weight_map"]
    skipped = {key for key in index if is_temporal(key)}
    by_shard = receipt["transformer_shards"]
    if set(index.values()) != by_shard.keys() or not skipped:
        raise ValueError("The checkpoint index differs from the exported shard list")
    keys = {name: set() for name in by_shard}
    for key, name in index.items():
        keys[name].add(key)

    def item(name):
        if Path(name).name != name or not name.endswith(".safetensors"):
            raise ValueError("Invalid transformer shard filename")
        return shard_manifest(transformer / name, by_shard[name]["sha256"], keys[name], is_temporal)

    start = monotonic()
    with ThreadPoolExecutor(max_workers=4) as workers:
        shards = dict(zip(by_shard, workers.map(item, by_shard), strict=True))
    adapter = checkpoint / "student/adapter_model.safetensors"
    adapter_record = shard_manifest(
        adapter, receipt["live70_adapter_checksums"][adapter.name], None,
        lambda name: is_temporal(name.removeprefix("base_model.model.")),
    )
    if receipt_raw != receipt_path.read_bytes():
        raise ValueError("Checkpoint export changed during the verification")
    manifest = dict(format=2, checkpoint_export_sha256=sha256(receipt_raw).hexdigest(),
                    shards=shards, adapter=adapter_record)
    write(output, manifest)
    print(json.dumps(dict(manifest=str(output), shards=len(shards),
                          transformer_original_bytes=sum(s["source_bytes"] for s in shards.values()),
                          transformer_pruned_bytes=sum(s["bytes"] for s in shards.values()),
                          adapter_original_bytes=adapter_record["source_bytes"],
                          adapter_pruned_bytes=adapter_record["bytes"],
                          manifest_seconds=monotonic() - start)), flush=True)


def stage_identity(checkpoint, manifest_path, local):
    raw = manifest_path.read_bytes()
    manifest = json.loads(raw)
    if manifest["format"] not in (1, 2) or manifest["checkpoint_export_sha256"] != export_identity(checkpoint):
        raise ValueError("Pruned weight manifest belongs to a different checkpoint")
    digest = sha256(raw).hexdigest()
    for name in manifest["shards"]:
        if Path(name).name != name or not name.endswith(".safetensors"):
            raise ValueError("Invalid transformer shard filename")
    return manifest, digest, local / ("adaln-pruned-" + digest[:24])


def staged(checkpoint, manifest_path, local):
    manifest, digest, directory = stage_identity(checkpoint, manifest_path, local)
    try:
        if read(directory / "VERIFIED.json")["manifest_sha256"] != digest:
            return None
        files = {f"transformer/{name}": row for name, row in manifest["shards"].items()}
        files["student/adapter_model.safetensors"] = manifest["adapter"]
        if all((directory / name).stat().st_size == row["bytes"] for name, row in files.items()):
            return directory
    except (OSError, ValueError, KeyError):
        pass
    return None


def copy_shard(source, output, record):
    digest = sha256()
    with source.open("rb") as stream, output.open("wb") as destination:
        if "header" in record:
            header = header_bytes(record["header"])
            destination.write(header)
            digest.update(header)
            for start, length in record["ranges"]:
                stream.seek(start)
                transfer(stream, length, destination.write, digest.update)
        else:
            transfer(stream, record["bytes"], destination.write, digest.update)
        if destination.tell() != record["bytes"] or digest.hexdigest() != record["sha256"]:
            raise ValueError(f"Staged bytes differ for {source.name}")
    output.chmod(0o400)


def stage(checkpoint, manifest_path, local):
    manifest, digest, output = stage_identity(checkpoint, manifest_path, local)
    local.mkdir(mode=0o700, parents=True, exist_ok=True)
    with lock(output.with_suffix(".lock")):
        if existing := staged(checkpoint, manifest_path, local):
            return existing
        files = {f"transformer/{name}": row for name, row in manifest["shards"].items()}
        files["student/adapter_model.safetensors"] = manifest["adapter"]
        total = sum(row["bytes"] for row in files.values())
        if shutil.disk_usage(local).free < total + 2 * 2**30:
            raise OSError("Insufficient worker-local space for the pruned checkpoint")
        start = monotonic()
        with TemporaryDirectory(prefix=".adaln-pruned-", dir=local) as temp:
            directory = Path(temp)
            for name in ("transformer", "student"):
                (directory / name).mkdir()

            def copy(item):
                name, row = item
                copy_shard(checkpoint / name, directory / name, row)

            with ThreadPoolExecutor(max_workers=4) as workers:
                list(workers.map(copy, files.items()))
            receipt = dict(manifest_sha256=digest, staged_bytes=total, stage_seconds=monotonic() - start)
            write(directory / "VERIFIED.json", receipt)
            directory.rename(output)
        print(json.dumps(receipt), flush=True)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("build", "stage"))
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--local-root", type=Path)
    args = parser.parse_args()
    if args.operation == "build":
        build_manifest(args.checkpoint, args.manifest)
    else:
        if args.local_root is None:
            parser.error("Staging needs a local cache directory")
        stage(args.checkpoint, args.manifest, args.local_root)


if __name__ == "__main__":
    main()
