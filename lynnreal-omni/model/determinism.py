"""Configure the deterministic H3 backward path before any GPU model work."""

import os


def enable(trainer):
    import torch

    if os.environ.get("CUBLAS_WORKSPACE_CONFIG") != ":4096:8" or os.environ.get("NCCL_CUMEM_ENABLE") != "1":
        raise RuntimeError("Start the worker with CUBLAS_WORKSPACE_CONFIG=:4096:8 and NCCL_CUMEM_ENABLE=1")
    torch.use_deterministic_algorithms(True)
    forward = trainer._fa3_forward

    def deterministic_fa3(*args, **kwargs):
        if torch.is_grad_enabled():
            kwargs["deterministic"] = True
        return forward(*args, **kwargs)

    trainer._fa3_forward = deterministic_fa3
