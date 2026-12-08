import fcntl
import json
import os
import tempfile
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

MODEL = "lynnreal-omni 2.0"
DIRECTOR_MODEL = "qwen3.8-27B-Director-W4A4-W8A8"
DISTILL_MODEL = "lynnreal-omni-2-distill-8-step-lora"
DISTILL_MODELS = {DISTILL_MODEL: "bf16", f"{DISTILL_MODEL} int8": "int8", f"{DISTILL_MODEL} fp8": "fp8"}
VIDEO_MODELS = {MODEL: "bf16", f"{MODEL} int8": "int8", f"{MODEL} fp8": "fp8"}
RESOLUTIONS = {540: (960, 540), 720: (1280, 720), 768: (1344, 768), 1080: (1920, 1080)}
MODES = {"t2v": 0, "i2v": 1, "fl2v": 2, "ref2v": None, "white": None, "edit": None}
ASPECTS = {"16:9": (16, 9), "9:16": (9, 16), "7:4": (7, 4), "4:3": (4, 3), "3:4": (3, 4),
           "1:1": (1, 1), "21:9": (21, 9)}
TERMINAL = {"done", "failed", "canceled"}
HOUR = 3600
SAMPLING_FIELDS = (
    "seed", "prompt_sha256", "embedding_sha256", "resolution", "frames", "fps", "forwards", "dit", "encoder", "model",
    "set_anchor_fraction", "set_anchor_strength",
    "dit_quantized_linears", "encoder_quantized_linears", "encoder_nvfp4_late_steps",
    "archived_conditioning", "reference_cache_hit", "staged_pruned_weights",
    "attention", "sglang_quantized_linears", "triton_fp8_linears", "timestep_projection_bytes_removed",
    "timestep_prebuild_seconds", "timestep_prebuild_used",
    "fused_norm_adaln_calls", "fused_norm_reduction_calls", "fused_residual_norm_calls", "chunked_rmsnorm_layers",
    "inplace_lora_layers", "fused_lora_calls", "fused_qk_rotary_calls",
    "packed_resident_bytes", "resident_weight_readers", "removed_encoder_bytes", "local_codec_weights",
    "lossless_bf16_saved_bytes", "lossless_bf16_cache_hits",
    "dit_quantization_seconds", "dit_quantization_cache_hits",
    "dit_original_weight_bytes", "dit_quantized_weight_bytes", "dit_quantized_weight_fraction",
    "dit_streamed_bf16_steps", "dit_grouped_weight_cache",
    "low_memory_inference", "gpu_available_bytes", "host_available_bytes", "text_encoder_weights_removed",
    "text_encoder_offloaded_layers", "reference_audio_rows", "reference_video_rows",
    "parallel_devices", "parallel_mode", "parallel_qkv", "parallel_ffn", "parallel_ffn_norm", "ffn_chunk_tokens",
    "conditioning_seconds", "model_load_seconds", "denoise_seconds", "vram_peak", "vram_phases",
    "shared_text_encoder_used", "shared_text_encoder_warning",
    "dit_resident_storage", "dit_streamed_bf16_bytes_per_step",
    "torch_scaled_fp8_linears", "grouped_triton_linears", "weight_only_linears",
    "native_int8_gemm_linears", "dit_packed_bytes", "dit_packed_adapter_bytes", "packed_bf16_activation_linears",
    "dit_packed_bf16_steps", "dit_packed_audio_ffn_steps", "dit_packed_audio_attention_steps",
    "int8_qkv_activation_hits",
)


def available_video_models(settings):
    if settings.get("backend") == "omni2":
        return {name: row["precision"] for name, row in settings.get("packages", {}).items()}
    from .distill import sources

    return VIDEO_MODELS | DISTILL_MODELS if sources(settings.get("distill")) else VIDEO_MODELS


def video_profile(settings, dit, text_encoder):
    encoder = "bf16" if text_encoder == "bf16" else settings.get("nvfp4_encoder", "nvfp4-auto")
    profile = dict(settings.get("precision_profile", {}), dit=dit, encoder=encoder)
    if dit != "bf16":
        profile.update(preserve_attention=True, bf16_edges=4)
        profile.update(settings.get("dit_profiles", {}).get(dit, {}))
    if encoder == "bf16":
        profile.pop("calibration", None)
    else:
        profile["encoder_preserve_attention"] = True
        profile.update(settings.get("nvfp4_profile", {}))
        if calibration := settings.get("encoder_calibration", {}).get(encoder):
            profile["calibration"] = calibration
    return profile


def read(path):
    return json.loads(path.read_bytes())


def sampling_receipt(folder):
    try:
        metrics = read(folder / "metrics.json")
    except FileNotFoundError:
        return None
    return {name: metrics[name] for name in SAMPLING_FIELDS if name in metrics}


def write(path, data):
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".write-")
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(data, stream, ensure_ascii=False)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def config(path=None):
    return read(Path(path or os.environ["DRAMA_CONFIG"]))


@contextmanager
def lock(path, *, blocking=True):
    with path.open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        yield


class Store:
    def __init__(self, root):
        self.root = Path(root)
        self.jobs = self.root / "jobs"
        for path in (self.root, self.jobs, self.root / "workers"):
            path.mkdir(parents=True, mode=0o700, exist_ok=True)

    def list(self):
        for folder in self.jobs.iterdir():
            if not folder.name.startswith("."):
                try:
                    yield folder, read(folder / "state.json")
                except FileNotFoundError:
                    continue

    def folder(self, identity):
        try:
            valid = uuid.UUID(identity).hex == identity
        except ValueError:
            valid = False
        if not valid:
            raise FileNotFoundError(identity)
        return self.jobs / identity

    def new(self, owner, request, files, *, cost=1, initial_status="queued"):
        identity = uuid.uuid4().hex
        state = dict(id=identity, owner=owner, created=time.time(), status=initial_status,
                     kind=request["kind"], prompt=request["prompt"], internal={"cost": cost},
                     **{k: request[k] for k in ("mode", "height", "seconds", "seed", "aspect_ratio", "project", "operation", "render_id", "production_plan_id", "delivery") if k in request})
        if request["kind"] == "video" and "_precision_profile" in request:
            precision = request["_precision_profile"]
            state["requested_precision"] = {name: precision.get(name, "bf16") for name in ("dit", "encoder")}
            if precision.get("model"):
                state["requested_precision"]["model"] = precision["model"]
        target = self.folder(identity)
        with tempfile.TemporaryDirectory(dir=self.jobs, prefix=".job-") as name:
            stage = Path(name)
            work = stage / "request"
            work.mkdir()
            for path in files:
                path.rename(work / path.name)
            write(work / "input.json", request)
            write(work / "state.json", state)
            work.rename(target)
        return state

    def update(self, folder, status=None, **fields):
        data = read(folder / "state.json")
        if status is not None:
            data["status"] = status
        data.update(fields, updated=time.time())
        write(folder / "state.json", data)
        return data

    def ready(self, kind, *, requires=None):
        path = self.root / "workers" / (kind + ".json")
        try:
            heartbeat = read(path)
            return time.time() - heartbeat["time"] < 35 and (requires is None or requires in heartbeat.get("features", ()))
        except FileNotFoundError:
            return False
