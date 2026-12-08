"""Run the trained mixed-precision Qwen and its vision LoRA with tensor parallelism."""
import os

from run_diffusion_focus_sample_v191 import PackedBackend
from vllm.v1.worker.gpu_worker import Worker


def install_precision():
    from evaluate_autonomous_diffusion_v269 import lora_only_reduction
    from vllm_exact_fused_fp8_v148 import install as keep_fp8
    from vllm_hopper_nvfp4_activations_v153 import install as quantize_fp4_activations
    from vllm_vision_precision_v12 import install as keep_vision

    lora_only_reduction()
    keep_fp8()
    keep_vision()
    quantize_fp4_activations()


class QwenWorker(Worker):
    def init_device(self):
        install_precision()
        return super().init_device()


class ParallelPackedBackend(PackedBackend):
    def __init__(self, cfg, adapter_shas):
        import torch
        from probe_original_packed_engine_v145 import MAX_PIXELS
        from transformers import AutoProcessor
        from vllm import LLM

        shards = cfg["tensor_parallel_size"]
        if shards != torch.cuda.device_count():
            raise ValueError("Qwen tensor parallelism requires every assigned GPU")
        os.environ["VLLM_ENABLE_V1_MULTIPROCESSING"] = "0"
        os.environ["VLLM_BATCH_INVARIANT"] = "0"
        os.environ["VLLM_ALLREDUCE_USE_FLASHINFER"] = "0"
        base = cfg["original_NVFP4_target"]
        self.cfg = dict(cfg, tool_prompt_limit=cfg["max_length"])
        self.adapter_shas = adapter_shas
        self.processor = AutoProcessor.from_pretrained(base, local_files_only=True)
        pixels = dict(shortest_edge=65536, longest_edge=MAX_PIXELS)
        self.processor.image_processor.size = pixels
        graph = cfg.get("decode_graph", False)
        speculative_tokens = cfg.get("speculative_tokens", 0)
        method = cfg.get("speculative_method", "mtp")
        fuse_allreduce_rms = cfg.get("fuse_allreduce_rms", False)
        compilation = {"pass_config": {"fuse_allreduce_rms": fuse_allreduce_rms}}
        if graph:
            # Replay the repetitive decode steps. Compiler fusion is opt-in.
            batch_sizes = (1, 2, 4, 8)
            capture_sizes = list(batch_sizes)
            if method == "dflash" or cfg.get("speculative_batch_graphs"):
                capture_sizes = sorted(set(batch_sizes) | {(speculative_tokens + 1) * size for size in batch_sizes})
            if fuse_allreduce_rms:
                compilation["compile_ranges_endpoints"] = [capture_sizes[-1]]
            compilation.update(mode=3 if fuse_allreduce_rms else 0, cudagraph_mode="FULL_DECODE_ONLY",
                               cudagraph_capture_sizes=capture_sizes,
                               cudagraph_specialize_lora=True)
        speculative = None
        if speculative_tokens:
            speculative = {"method": method, "num_speculative_tokens": speculative_tokens}
            if method == "mtp" and cfg.get("draft_local_argmax"):
                speculative["use_local_argmax_reduction"] = True
            if cfg.get("speculative_model"):
                # vLLM checks the draft path for DFlash before checking its MTP architecture.
                speculative["model"] = cfg["speculative_model"]
        self.engine = LLM(
            model=base, quantization="modelopt_mixed", dtype="bfloat16",
            tensor_parallel_size=shards, distributed_executor_backend="mp",
            worker_cls="drama.qwen_parallel.QwenWorker", max_model_len=cfg["max_length"] + 144,
            disable_custom_all_reduce=not cfg.get("custom_all_reduce", False),
            compilation_config=compilation, speculative_config=speculative,
            max_num_seqs=8, max_num_batched_tokens=8192, enforce_eager=not graph,
            gpu_memory_utilization=cfg.get("gpu_memory_utilization", .88),
            kv_cache_memory_bytes=4 * 2**30, enable_prefix_caching=False,
            attention_config={"backend": "FLASH_ATTN"},
            limit_mm_per_prompt={"image": 24, "video": 0}, skip_mm_profiling=True,
            mm_processor_cache_gb=0, mm_processor_kwargs={"size": pixels},
            disable_log_stats=True, seed=cfg["seed"], enable_lora=True,
            max_lora_rank=32, max_loras=1, lora_dtype="bfloat16", enable_tower_connector_lora=True,
        )
        self.request = None
