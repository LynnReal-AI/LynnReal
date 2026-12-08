import argparse
import os
import shutil
import subprocess
import sys
import threading
import time
import traceback
from contextlib import ExitStack, contextmanager
from pathlib import Path

from .code_video.service import OPERATION as MESH_FILM
from .production import REVIEW_OPERATIONS, ReviewPending, review_available
from .state import HOUR, TERMINAL, Store, config, lock, read, sampling_receipt, write


def operator_failure(path, offset, code):
    if code in (-6, -11):
        return True
    with path.open("rb") as stream:
        stream.seek(max(offset, path.stat().st_size - 65536))
        tail = stream.read().lower()
    return any(message in tail for message in (
        b"compilationerror", b"ptxas error", b"no kernel image", b"invalid device function",
        b"invalid configuration argument", b"cuda error: an illegal instruction",
        b"cublas_status_not_supported", b"undefined symbol",
    ))


def planner_activity(folder):
    sources = [folder / "progress.json", folder / "qwen-reply.json", folder / "approved-storyboard.json"]
    outputs = list((folder / "qwen-output").glob("[0-9]*.json"))
    if outputs:
        sources.append(max(outputs, key=lambda item: int(item.stem)))
    activity = 0
    for path in sources:
        try:
            activity = max(activity, path.stat().st_mtime_ns)
        except FileNotFoundError:
            pass
    return activity


def run_planner(command, environment, log, folder, stall_seconds):
    """Keep a long plan running while Qwen or its validated storyboard is advancing."""
    from .planner_worker import close_qwen_group

    last_activity = planner_activity(folder)
    deadline = time.monotonic() + stall_seconds
    with subprocess.Popen(command, env=environment, stdout=log, stderr=log, start_new_session=True) as child:
        try:
            while True:
                try:
                    status = child.wait(timeout=min(15, stall_seconds))
                except subprocess.TimeoutExpired:
                    if read(folder / "state.json")["status"] == "canceled":
                        raise ValueError("Production was canceled")
                    activity = planner_activity(folder)
                    if activity > last_activity:
                        last_activity = activity
                        deadline = time.monotonic() + stall_seconds
                    if time.monotonic() >= deadline:
                        raise subprocess.TimeoutExpired(command, stall_seconds)
                    continue
                if status:
                    raise subprocess.CalledProcessError(status, command)
                return
        finally:
            close_qwen_group(child)


def announce(store, kinds, done, settings):
    from .models import discover

    paths = {kind: store.root / "workers" / (kind + ".json") for kind in kinds}
    try:
        while not done.is_set():
            current = discover(settings) if settings["video"].get("backend") == "omni2" else settings
            mesh_film = mesh_runtime_ready(current)
            for kind, path in paths.items():
                heartbeat = {"time": time.time()}
                if kind == "video":
                    heartbeat["features"] = [] if settings["video"].get("backend") == "omni2" else ["retake_ending"]
                    if "llm" not in kinds:
                        heartbeat["features"].append("separate_llm")
                elif "video" not in kinds:
                    heartbeat["features"] = ["storyboard_choice"]
                if mesh_film:
                    heartbeat.setdefault("features", []).append(MESH_FILM)
                write(path, heartbeat)
            done.wait(8)
    finally:
        for path in paths.values():
            path.unlink(missing_ok=True)


def run_job(cfg_path, setting, store, folder, kind, *, tracked=True, conditioner=None, planner=None):
    if kind == "video" and setting.get("runtime_by_gpu"):
        from .hardware import video_runtime

        setting = video_runtime(setting)
    entrypoint = "drama.planner" if kind == "llm" else "drama.video_worker"
    native = kind == "video" and setting.get("backend") == "omni2"
    if native:
        entrypoint = "drama.omni_worker"
    command = [setting["python"], "-u", "-m", entrypoint, "--config", str(cfg_path), str(folder / "input.json")]
    environment = dict(os.environ, **setting.get("env", {}))
    if kind == "video":
        environment.update(setting.get("accelerator_env", {}))
    if native:
        environment["CUDA_VISIBLE_DEVICES"] = (environment.get("CUDA_VISIBLE_DEVICES") or "0").split(",")[0]
    environment.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1",
                       TOKENIZERS_PARALLELISM="false", CUDA_MODULE_LOADING="LAZY")
    environment.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
    environment.setdefault("OMP_NUM_THREADS", "4")
    started = time.monotonic()
    if tracked:
        store.update(folder, "running", error=None, waiting_review=None)
    operation = None
    try:
        job_request = read(folder / "input.json") if tracked else None
        if job_request is not None:
            operation = job_request.get("operation")
            if planner is not None and job_request.get("_benchmark_tensor_parallel_size"):
                planner.close()
        if kind == "video" and operation == MESH_FILM:
            if conditioner is not None:
                conditioner.close()
            if planner is not None:
                planner.close()
            environment["CUDA_VISIBLE_DEVICES"] = (environment.get("CUDA_VISIBLE_DEVICES") or "0").split(",")[0]
            command = [setting["python"], "-u", "-m", "drama.code_video.service",
                       "--config", str(cfg_path), str(folder / "input.json")]
            with (folder / "worker.log").open("ab") as log:
                run_planner(command, environment, log, folder,
                            int(config(cfg_path).get("code_video", {}).get("stall_seconds", 2400)))
            if not (folder / "video.mp4").is_file():
                raise FileNotFoundError("Mesh render did not complete its video")
            row = read(folder / "state.json")
            if row.get("project"):
                from .assets import publish_video

                try:
                    publish_video(store, row["owner"], folder / "video.mp4", row)
                except OSError:
                    print("Warning: could not add the rendered film to the project library.", flush=True)
            store.update(folder, "done", elapsed_seconds=round(time.monotonic()-started, 2))
            return True
        if tracked and kind == "video" and operation == "harness_render":
            from .creation import render, reviewed_omni

            reusable = reviewed_omni(job_request)
            if conditioner is not None and not reusable:
                conditioner.close()
            render(cfg_path, folder, job_request, wait_for_reviews=False,
                   conditioner=conditioner if reusable else None)
            job = read(folder / "state.json")
            if job.get("project"):
                from .assets import publish_video

                try:
                    publish_video(store, job["owner"], folder / "video.mp4", job)
                except OSError:
                    print("Warning: could not also copy the completed short to the project library.", flush=True)
            from .film_review import queue_review

            try:
                review = queue_review(store, folder, job)
            except (OSError, ValueError):
                with (folder / "worker.log").open("a") as log:
                    traceback.print_exc(file=log)
                review = {}
            store.update(folder, "done", elapsed_seconds=round(time.monotonic()-started, 2), **review)
            return True
        if conditioner is not None:
            if kind == "video":
                conditioner.prepare(folder / "input.json", setting, environment)
            else:
                conditioner.close()
        log_path = folder / "worker.log"
        with log_path.open("ab") as log:
            timeout = setting.get("timeout_seconds", 10800 if kind == "video" else 600)
            if kind == "llm":
                from .long_story import LONG_CREATION_SECONDS

                if operation == "harness_review" and job_request["seconds"] >= LONG_CREATION_SECONDS:
                    timeout = max(timeout, 480 + job_request["seconds"] * 10)
                elif operation == "harness_asset_review":
                    from .asset_review import asset_review_timeout

                    timeout = max(timeout, asset_review_timeout(job_request["cards"]))
            offset = log.tell()
            try:
                if planner is not None and operation in {MESH_FILM, "harness_plan", "harness_review", "harness_take_review",
                                                          "storyboard_choice", "harness_asset_review", "chat"} and not (
                    job_request.get("_benchmark_tensor_parallel_size")
                ):
                    planner.run(folder / "input.json", setting["python"], environment, timeout, planner_activity)
                elif kind == "llm":
                    run_planner(command, environment, log, folder, timeout)
                else:
                    subprocess.run(command, env=environment, check=True, stdout=log, stderr=log, timeout=timeout)
            except subprocess.CalledProcessError as error:
                if (kind != "video" or environment.get("DRAMA_DISABLE_VIDEO_ACCELERATION") == "1"
                        or not operator_failure(log_path, offset, error.returncode)):
                    raise
                log.write(b"Warning: optional GPU operator failed. Retrying with PyTorch in a fresh worker.\n")
                log.flush()
                fallback = dict(environment, DRAMA_DISABLE_VIDEO_ACCELERATION="1")
                subprocess.run(command, env=fallback, check=True, stdout=log, stderr=log, timeout=timeout)
        result = {"elapsed_seconds": round(time.monotonic() - started, 2)}
        if kind == "llm":
            result["plan"] = read(folder / "plan.json")
            if operation == MESH_FILM:
                store.update(folder, "queued", kind="video", **result)
                return True
        else:
            expected = ("video.mp4",)
            if not tracked:
                request = read(folder / "input.json")
                profile = request.get("_precision_profile", setting.get("precision_profile", {}))
                if profile.get("embeddings_only"):
                    expected = ("embeddings.pt", "metrics.json")
                elif profile.get("denoise_kernel_audit_step") is not None:
                    expected = ("kernel-audit.json",)
            if any(not (folder / filename).is_file() for filename in expected):
                raise FileNotFoundError("Sampler did not create its requested artifacts")
            if tracked:
                # Persist the actual sampler inputs and kernels with the result.
                if receipt := sampling_receipt(folder):
                    result["sampling"] = receipt
        if tracked:
            store.update(folder, "done", **result)
        return True
    except ReviewPending as pending:
        if read(folder / "state.json")["status"] != "canceled":
            store.update(folder, "queued", error=None, waiting_review=pending.identity)
        return False
    except (subprocess.SubprocessError, OSError, ValueError) as exc:
        with (folder / "worker.log").open("a") as log:
            log.write(f"Worker failed: {type(exc).__name__}\n")
            if operation in {MESH_FILM, "harness_plan", "harness_render", "harness_review", "storyboard_choice", "harness_asset_review", "harness_take_review"}:
                traceback.print_exc(file=log)
        if tracked and read(folder / "state.json")["status"] != "canceled":
            store.update(folder, "failed", error="本次生成未完成，请缩短时长或稍后重试。")
        return False


def preflight(settings, kinds):
    for kind in kinds:
        item = settings[kind]
        if kind == "video" and item.get("runtime_by_gpu"):
            from .hardware import video_runtime

            item = video_runtime(item)
        required = ("python", "checkpoint", "sampler", "conditioning_root") if kind == "video" else (
            "python", "model", "adapter"
        )
        if kind == "video" and item.get("backend") == "omni2":
            required = ("python", "runtime_code")
        elif kind == "llm" and item.get("backend") == "director":
            required = ("python", "model")
        for path in required:
            if not Path(item[path]).exists():
                raise FileNotFoundError(f"Missing runtime dependency in {kind}.{path}")
    if any(kind == "video" or settings[kind].get("backend") not in {"sglang", "director"} for kind in kinds):
        subprocess.run(["nvidia-smi", "-L"], check=True, timeout=10)
    if "llm" in kinds and settings["llm"].get("backend", "packed") == "packed":
        llm = settings["llm"]
        check = (
            "from importlib.metadata import version\n"
            "import torch\n"
            f"count = {int(llm.get('tensor_parallel_size', 1))}\n"
            "if (torch.cuda.device_count() != count or any(torch.cuda.get_device_capability(i) != (9, 0) for i in range(count))\n"
            "        or version('vllm') != '0.29.0'):\n"
            "    raise SystemExit('The packed 27B worker requires its configured Hopper GPUs and vLLM 0.29.0')\n"
        )
        subprocess.run([llm["python"], "-c", check], env=dict(os.environ, **llm.get("env", {})),
                       check=True, timeout=45)


def probe(cfg_path, settings, store):
    preflight(settings, ("video",))
    folder = store.root / "probes" / os.environ.get("HOSTNAME", "manual")
    folder.mkdir(parents=True, exist_ok=True)
    write(folder / "input.json", dict(kind="video", mode="t2v", seconds=4, height=540, seed=42,
                                     prompt="A red paper boat rocks gently in a shallow rain puddle.",
                                     references=[]))
    return run_job(cfg_path, settings["video"], store, folder, "video", tracked=False)


@contextmanager
def stage_local_weights(setting, log):
    directory = setting.get("local_weight_cache")
    processes = []

    def start(command):
        try:
            with log.open("ab") as stream:
                processes.append(subprocess.Popen(command, stdin=subprocess.DEVNULL,
                                                  stdout=stream, stderr=subprocess.STDOUT))
        except OSError as exc:
            print(f"Worker-local weight staging unavailable: {type(exc).__name__}", flush=True)

    if directory and setting.get("reuse_staged_weights", True):
        try:
            cache = Path(directory)
            cache.mkdir(mode=0o700, parents=True, exist_ok=True)
            if manifest := setting.get("pruned_weight_manifest"):
                start([sys.executable, "-m", "drama.pruned_weights", "stage", setting["checkpoint"], str(manifest),
                       "--local-root", str(cache)])
            else:
                stage = Path(setting["sampler"]) / "stage_omni20_weights.py"
                start([sys.executable, str(stage), setting["checkpoint"], "--local-root", str(cache)])
        except OSError as exc:
            print(f"Worker-local weight staging unavailable: {type(exc).__name__}", flush=True)
    component_roots = [Path(setting["conditioning_root"])]
    if setting.get("distill", {}).get("release"):
        from .distill import sources

        if bound := sources(setting["distill"]):
            component_roots.append(bound[0])
    for component, storage in (("text_encoder", setting.get("local_text_weight_cache")),
                               ("vae", setting.get("local_codec_weight_cache")),
                               ("audio_vae", setting.get("local_codec_weight_cache"))):
        if storage:
            for source in dict.fromkeys((root / component).resolve() for root in component_roots):
                start([sys.executable, "-m", "drama.text_cache", str(source), str(storage)])
    try:
        yield
    finally:
        for process in processes:
            if process.poll() is not None:
                continue
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def mesh_runtime_ready(settings):
    from .code_video.service import runtime

    return runtime(settings) is not None


def serve(cfg_path, settings, store, kinds):
    from .models import discover

    preflight(settings, kinds)
    native = settings["video"].get("backend") == "omni2"
    if native:
        settings["video"]["packages"] = discover(settings)["video"]["packages"]
    done = threading.Event()
    with ExitStack() as held:
        for kind in sorted(kinds):
            held.enter_context(lock(store.root / "workers" / (kind + ".lock"), blocking=False))
        if "video" in kinds:
            held.enter_context(stage_local_weights(settings["video"], store.root / "workers" / "weights.log"))
        conditioner = planner = None
        if "llm" in kinds and settings["llm"].get("resident_planner", False):
            from .planner_worker import ResidentPlanner

            planner = ResidentPlanner(cfg_path, store.root / "workers" / "planner.log")
            held.callback(planner.close)
        if "video" in kinds and settings["video"].get("resident_conditioner", False):
            from .conditioning_worker import ResidentConditioner

            conditioner = ResidentConditioner(cfg_path, store.root / "workers" / "conditioner.log")
            held.callback(conditioner.close)
        for folder, row in store.list():
            if row["kind"] in kinds and row["status"] == "running":
                try:
                    with lock(folder / ".run.lock", blocking=False):
                        if read(folder / "state.json")["status"] == "running":
                            store.update(folder, "queued")
                except (BlockingIOError, FileNotFoundError):
                    continue
        heartbeat = threading.Thread(target=announce, args=(store, kinds, done, settings), daemon=True)
        heartbeat.start()
        try:
            while True:
                data = list(store.list())
                mesh_waiting = any(row["status"] == "queued" and row.get("operation") == MESH_FILM
                                   for _, row in data)
                if native and mesh_waiting:
                    settings["video"]["packages"] = discover(settings)["video"]["packages"]
                mesh_film = mesh_runtime_ready(settings) if mesh_waiting else False
                pending = [(folder, row) for folder, row in data if row["kind"] in kinds and row["status"] == "queued"
                           and (mesh_film or row.get("operation") != MESH_FILM)
                           and review_available(store, row)]
                if pending:
                    folder, row = min(pending, key=lambda item: (
                        item[1].get("operation") not in REVIEW_OPERATIONS, item[1]["created"],
                    ))
                    try:
                        with lock(folder / ".run.lock", blocking=False):
                            if read(folder / "state.json")["status"] == "queued":
                                run_job(cfg_path, settings[row["kind"]], store, folder, row["kind"],
                                        conditioner=conditioner, planner=planner)
                    except (BlockingIOError, FileNotFoundError):
                        time.sleep(1)
                else:
                    time.sleep(1)
                # Each worker removes only results in its own queue.
                for folder, row in data:
                    if (row["kind"] in kinds and row["status"] in TERMINAL
                            and time.time() - row["created"] > settings.get("retention_hours", 24) * HOUR):
                        shutil.rmtree(folder, ignore_errors=True)
        finally:
            done.set()
            heartbeat.join()


if __name__ == "__main__":
    from .models import discover

    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--kinds", default="llm,video")
    args = parser.parse_args()
    keys = tuple(args.kinds.split(","))
    if not set(keys) <= {"llm", "video", "probe"} or ("probe" in keys and keys != ("probe",)):
        parser.error("Choose llm, video, llm,video or probe")
    settings = discover(config(args.config))
    store = Store(settings["state"])
    if keys == ("probe",):
        raise SystemExit(0 if probe(args.config, settings, store) else 1)
    serve(args.config, settings, store, keys)
