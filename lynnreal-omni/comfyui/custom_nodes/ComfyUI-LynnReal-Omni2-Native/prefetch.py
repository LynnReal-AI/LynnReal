"""Bounded read-ahead for the memory-mapped Refiner. Pages remain reclaimable by the OS."""
import logging
import mmap
import os
from pathlib import Path
import threading
import time

import numpy as np

GIB = 1 << 30
_lock = threading.Lock()
_pending = {}


def reclaimable(stats, inactive):
    # A second sequential pass moves clean pages to the active LRU. They
    # are still reclaimable. Exclude pages backing other live mappings.
    inactive_bytes = int(stats.get(inactive, 0))
    if "file" not in stats:
        return inactive_bytes
    excluded = sum(int(stats.get(k, 0)) for k in (
        "file_mapped", "shmem", "file_dirty", "file_writeback", "unevictable"))
    return max(0, int(stats["file"]) - excluded)


def headroom():
    import psutil
    available = psutil.virtual_memory().available
    # Containerized GPU workers often see the host's RAM in psutil.
    root = Path("/sys/fs/cgroup")
    for folder, limit, used, inactive in (
        (root, "memory.max", "memory.current", "inactive_file"),
        (root / "memory", "memory.limit_in_bytes", "memory.usage_in_bytes", "total_inactive_file"),
    ):
        try:
            cap = int((folder / limit).read_text())
            current = int((folder / used).read_text())
            stats = dict(line.split() for line in (folder / "memory.stat").read_text().splitlines())
            available = min(available, cap - current + reclaimable(stats, inactive))
        except (OSError, ValueError):
            continue
    return max(0, available)


def _warm(path, stop, budget, cancelled):
    started = time.monotonic()
    done = 0
    try:
        # Buffered reads on some network mounts populate a separate cache.
        # Touch the same mmap pages safetensors will use. NumPy releases the GIL
        # during the reduction so disk faults do not block sampler dispatch.
        with path.open("rb") as f, mmap.mmap(f.fileno(), budget, access=mmap.ACCESS_READ) as view:
            while done < budget and not stop.is_set():
                if done % (256 << 20) == 0 and (cancelled() or headroom() < 8 * GIB):
                    break
                count = min(32 << 20, budget - done)
                np.add.reduce(np.frombuffer(view, np.uint8, count, done)[::mmap.PAGESIZE])
                done += count
    except (OSError, ValueError, MemoryError) as exc:
        logging.info("Omni 2 read-ahead skipped: %s", exc)
    finally:
        logging.info("Omni 2 read-ahead %s: %.2f GiB in %.2fs",
                     path.name, done / GIB, time.monotonic() - started)
        with _lock:
            if _pending.get(path) is stop:
                del _pending[path]


def start(path, cancelled=lambda: False):
    if os.environ.get("LYNNREAL_PREFETCH", "auto").lower() in {"0", "off", "false"}:
        return
    path = Path(path)
    with _lock:
        if path in _pending:
            return
        try:
            # Leave room for CPU offload, the text encoder and decoder workspace.
            budget = min(path.stat().st_size, headroom() - 32 * GIB)
        except OSError:
            return
        if budget < GIB:
            return
        stop = threading.Event()
        _pending[path] = stop
        threading.Thread(target=_warm, args=(path, stop, budget, cancelled), daemon=True,
                         name="Omni2-Refiner-read-ahead").start()


def stop(path):
    with _lock:
        event = _pending.get(Path(path))
        if event is not None:
            event.set()


def requested(prompt, loader_id):
    """Inspect only our own branch, keeping the sampler cache independent of UI switches."""
    for node in (prompt or {}).values():
        if node.get("class_type") != "LynnRealOmni2Refiner":
            continue
        pins = node["inputs"]
        if pins.get("model") != [str(loader_id), 0]:
            continue
        enabled = pins.get("enabled", False)
        if isinstance(enabled, list):
            switch = prompt.get(str(enabled[0]), {})
            enabled = (switch.get("class_type") == "LynnRealOmni2Toggle"
                       and switch["inputs"].get("enable_1080p"))
        if enabled is True:
            return True
    return False
