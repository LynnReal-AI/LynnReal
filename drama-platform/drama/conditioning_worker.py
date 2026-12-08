"""Keep the BF16 text encoder ready on high-memory inference workers."""
import argparse
import json
import os
import socket
import subprocess
from contextlib import ExitStack
from pathlib import Path
from time import monotonic

from .state import DISTILL_MODELS, config, read, write


class ResidentConditioner:
    def __init__(self, config_path, log):
        self.config_path = config_path
        self.log = log
        self.process = self.connection = self.stream = None
        self.unavailable = False

    def start(self, python, env):
        connection, child = socket.socketpair()
        try:
            command = [python, "-u", "-m", "drama.conditioning_worker", "--config",
                       str(self.config_path), "--socket-fd", str(child.fileno())]
            with self.log.open("ab") as log:
                self.process = subprocess.Popen(command, env=env, pass_fds=(child.fileno(),),
                                                stdin=subprocess.DEVNULL, stdout=log, stderr=log)
        except BaseException:
            connection.close()
            raise
        finally:
            child.close()
        connection.settimeout(240)
        self.connection = connection
        self.stream = connection.makefile("rw", encoding="utf-8")
        status = json.loads(self.stream.readline()).get("status")
        if status == "unsupported":
            self.unavailable = True
            self.close()
        elif status != "listening":
            raise ValueError("The resident encoder did not start")

    def close(self):
        if self.stream is not None:
            self.stream.close()
            self.connection.close()
            self.stream = self.connection = None
        if self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=4)
            self.process = None

    def prepare(self, path, settings, env):
        from .placement import GIB, free_ram
        from .video_worker import request_item

        if self.unavailable:
            return
        try:
            if free_ram() < settings.get("min_ram_gib", 82) * GIB:
                self.close()
                return
            request = read(path)
            encoder = request.get("_precision_profile", settings.get("precision_profile", {})).get("encoder", "bf16")
            item = request_item(path, request)
            w, h = item["native_resolution"]
            profile = request.get("_precision_profile", settings.get("precision_profile", {}))
            allow_refs = settings.get("warm_reference_conditioner", False)
            if (encoder != "bf16" or profile.get("low_memory_inference")
                    or (item["mode"] != "t2v" and not allow_refs)
                    or w * h * item["frames"] > 1280 * 736 * 96):
                self.close()
                return
            if self.process is None or self.process.poll() is not None:
                self.close()
                self.start(settings["python"], env)
            if self.unavailable:
                return
            self.stream.write(json.dumps(str(path)) + "\n")
            self.stream.flush()
            report = json.loads(self.stream.readline())
            if report.get("status") == "ready":
                if report.get("residency") == "cpu":
                    host_free = free_ram()
                    report["host_available_gib"] = host_free / GIB
                    report["retained"] = host_free >= settings.get("min_ram_gib", 82) * GIB
                    if not report["retained"]:
                        self.close()
                elif report.get("gpu_available_bytes", 0) < 20 * GIB:
                    report["retained"] = False
                    self.close()
                write(path.with_name("encoder_warmup.json"), report)
            elif report.get("status") != "archived":
                self.close()
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            print(f"Resident text encoder unavailable: {type(exc).__name__}", flush=True)
            self.close()


def serve(config_path, descriptor):
    import sys

    import torch

    from .distill_release import binding
    from .hardware import gpu_family, use_native_attention_libraries
    from .models import discover
    from .placement import GIB, constrained_inference, free_ram
    from .replay import matching_t2v_fixture
    from .text_encoder import load_conditioning_prefix, one_way_conditioning_offload, restore_cpu_conditioning_weights
    from .video_worker import conditioning_directory, native_audio_references, request_item

    settings = discover(config(config_path))["video"]
    policy = settings.get("resident_conditioner")
    with socket.socket(fileno=descriptor) as connection, connection.makefile("rw", encoding="utf-8") as stream:
        def send(report):
            stream.write(json.dumps(report) + "\n")
            stream.flush()

        if not torch.cuda.is_available():
            send({"status": "unsupported"})
            return
        gpu_free = torch.cuda.mem_get_info(0)[0]
        if constrained_inference(free_ram(), gpu_free, settings):
            send({"status": "unsupported"})
            return
        residency = "cpu" if policy == "cpu" or (policy == "auto" and gpu_free < 120 * GIB) else "cuda"
        if (residency == "cuda" and gpu_free < 120 * GIB) or (residency == "cpu" and free_ram() < 96 * GIB):
            send({"status": "unsupported"})
            return
        torch.cuda.set_device(0)
        torch.set_num_threads(4)
        if gpu_family(torch.cuda.get_device_capability()) == "blackwell" or os.environ.get("DRAMA_NATIVE_ATTENTION") == "1":
            use_native_attention_libraries()
        sys.path.insert(0, str(Path(settings["sampler"]).resolve(strict=True)))
        import infer
        import sample_omni20 as sampler
        import tdm30_runtime as tdm

        checkpoint = Path(settings["checkpoint"])
        resident = {}
        identity = None
        with torch.no_grad(), ExitStack() as session:
            send({"status": "listening"})
            for row in stream:
                path = Path(json.loads(row))
                job = read(path)
                request = request_item(path, job)
                profile = job.get("_precision_profile", settings.get("precision_profile", {}))
                distilled = profile.get("model") in DISTILL_MODELS
                if not distilled and matching_t2v_fixture(checkpoint, request, infer):
                    send({"status": "archived"})
                    continue
                exports = settings.get("distill") or {}
                tdm.WEIGHTS = (binding(exports)[1] if distilled and exports.get("release")
                               else Path(settings["conditioning_root"]))
                layout = (tdm.WEIGHTS.resolve(), bool(request["references"]),
                          request["mode"] in {"i2v", "fl2v"}, tuple(request.get("aligned_indices", ())),
                          request.get("reference_image_short_edge"))
                if layout != identity:
                    resident.clear()
                    session.close()
                    tdm.release_memory()
                    session.enter_context(load_conditioning_prefix(
                        tdm, local_cache=settings.get("local_text_weight_cache"),
                    ))
                    if residency == "cpu":
                        if settings.get("one_way_text_offload", True):
                            session.enter_context(one_way_conditioning_offload(tdm))
                        session.enter_context(restore_cpu_conditioning_weights(tdm))
                    identity = layout
                cache = conditioning_directory(path, settings)
                cache.mkdir(mode=0o700, parents=True, exist_ok=True)
                started = monotonic()
                warm = bool(resident)
                with native_audio_references(tdm, request):
                    _, receipt = sampler.encode_prompt(request, tdm, cache=cache, resident=resident,
                                                        resident_device=residency)
                torch.cuda.synchronize()
                send({"status": "ready", "warm_weights": warm, "cache_hit": receipt["cache_hit"],
                      "seconds": monotonic() - started, "allocated_bytes": torch.cuda.memory_allocated(),
                      "gpu_available_bytes": torch.cuda.mem_get_info(0)[0],
                      "residency": residency})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--socket-fd", type=int, required=True)
    args = parser.parse_args()
    serve(args.config, args.socket_fd)
