"""Schedule independent scene runs on allocated devices."""

from concurrent.futures import ThreadPoolExecutor
import os
from queue import Empty, SimpleQueue

from .hardware import local_gpu_families
from .placement import GIB, free_ram


def scene_runs(shots):
    runs = []
    for shot in shots:
        if not runs or (
            shot["scene"] != runs[-1][-1]["scene"]
            and shot["location"] != runs[-1][-1]["location"]
            and shot["transition"] != "match"
        ):
            runs.append([])
        runs[-1].append(shot)
    return runs


def worker_devices(rendering, harness, run_count):
    cap = min(int(harness.get("max_scene_workers", 4)), run_count)
    if cap < 2:
        return []
    visible = rendering.get("env", {}).get("CUDA_VISIBLE_DEVICES", os.environ.get("CUDA_VISIBLE_DEVICES"))
    cards = local_gpu_families()
    devices = visible.split(",") if visible is not None else [card[1] for card in cards]
    devices = [device.strip() for device in devices if device.strip() and device.strip() != "-1"]
    if cards:
        devices = [device for device in devices
                   if any(card[0] == device or card[1].startswith(device) for card in cards)]
    memory_cap = max(1, int(free_ram() / GIB - 16) // 82)
    return devices[:min(cap, memory_cap)]


def render_runs(runs, devices, render):
    if len(devices) < 2:
        return render([shot for run in runs for shot in run], None)

    pending = SimpleQueue()
    for run in runs:
        pending.put(run)

    def worker(device):
        completed = []
        while True:
            try:
                run = pending.get_nowait()
            except Empty:
                return completed
            completed.extend(render(run, device))

    with ThreadPoolExecutor(max_workers=len(devices)) as pool:
        results = list(pool.map(worker, devices))
    return sorted((row for group in results for row in group), key=lambda row: row["number"])
