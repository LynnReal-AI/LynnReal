"""Single-file Omni 2 Lite diffusion loader and depth-aware video VAE."""
import json
import logging
import threading
from pathlib import Path

import torch
import comfy.model_management
import comfy.sd
import comfy.utils
import comfy.ldm.minimax.vae as h3vae
import folder_paths
from safetensors import safe_open

from .streaming import GIB, streamed_block


class Clock:
    """H3 supplies sorted unique times. Resolve the whole batch once per forward."""
    def __init__(self, groups):
        self.rows = []
        self.local = threading.local()
        self.length = 0
        for group in groups:
            self.rows.append((group, slice(self.length, self.length+len(group))))
            self.length += len(group)

    def locate(self, times):
        if getattr(self.local, "times", None) is not times:
            values = times.flatten().tolist()
            for group, sl in self.rows:
                if len(group)==len(values) and max(abs(a-b) for a,b in zip(group,values)) < 2e-6:
                    self.local.sl = sl
                    self.local.times = times
                    break
            else:
                raise ValueError(f"Lite has no modulation for {values}. Restore the original Euler/simple "
                                 "step count and shifts 12/3, or use the full model.")
        return self.local.sl


class Modulation(torch.nn.Module):
    def __init__(self, table, clock, source, indices=None):
        super().__init__()
        self.table, self.clock = table, clock
        self.expand, self.hidden, self.modalities = source.expand, source.hidden, source.modalities
        self.indices = indices
        if indices is not None and (indices.shape != (clock.length,) or int(indices.min()) < 0
                                    or int(indices.max()) >= len(table)):
            raise ValueError("Invalid Lite row index")
        if table.ndim != 2 or table.shape[1] != self.expand*self.hidden*self.modalities or (
                indices is None and table.shape[0] != clock.length):
            raise ValueError("Wrong Lite table shape")

    def forward(self, times):
        sl = self.clock.locate(times)
        rows = self.table[sl] if self.indices is None else self.table.index_select(0,self.indices[sl])
        v = rows.to(times.device)
        return v.view(-1,self.expand*self.hidden).chunk(self.expand,dim=-1)


def load_lite(path):
    from . import group_pairs, projected
    with safe_open(path, framework="pt", device="cpu") as f:
        meta = f.metadata() or {}
        if meta.get("omni2_lite") not in ("1","2"):
            raise ValueError("Select a converted Omni 2 Lite file")
        clock = Clock(json.loads(meta["clocks"]))
        state, tables, aux, indices = {}, {}, {}, {}
        for k in f.keys():
            v = f.get_tensor(k)
            if k.startswith("aux."):
                aux[k[4:]] = v
            elif k.startswith("indices."):
                indices[k[8:]] = v
            elif k.startswith("lite."):
                tables[k[5:]] = v
            else:
                state[k] = v
    # The native H3 curve path with identity knots exposes the original FP32
    # timesteps to every AdalnProj. Only the modulation modules are replaced.
    state["adaln_t_table"] = torch.tensor([[0.],[1.]])
    for key, table in tables.items():
        state[key+".adaln_proj.linear.weight"] = table[:1].T.float()
        state[key+".adaln_proj.linear.bias"] = torch.zeros(table.shape[1])
    patcher = comfy.sd.load_diffusion_model_state_dict(
        state, model_options={"dtype":torch.bfloat16}, metadata=meta, disable_dynamic=True)
    if patcher is None:
        raise RuntimeError("This ComfyUI build needs MiniMax H3 support")
    # H3 estimates memory from the flattened AV latent. Flash's compressed
    # blocks and bounded projections need less workspace than the stock model.
    device = patcher.load_device
    if (meta["variant"].startswith("flash") and device.type == "cuda"
            and comfy.model_management.get_total_memory(device) >= 39 * GIB):
        patcher.model.memory_usage_factor = min(patcher.model.memory_usage_factor, 0.08)
    core = patcher.model.diffusion_model
    if not core.use_adaln_curves or len(tables)!=len(core.blocks)+1:
        raise ValueError("Unexpected H3 modulation layout")
    for owner, table in tables.items():
        parent = core.get_submodule(owner)
        parent.adaln_proj = Modulation(table, clock, parent.adaln_proj, indices.get(owner))
    pairs = group_pairs(aux)
    for i, block in enumerate(core.blocks):
        prefix = f"blocks.{i}."
        lane = {name[len(prefix):]: pairs.pop(name) for name in list(pairs) if name.startswith(prefix)}
        patcher.add_object_patch("diffusion_model."+prefix+"forward", streamed_block(block,lane,trace=i == 0))
    for name, branch in pairs.items():
        layer = core.get_submodule(name)
        patcher.add_object_patch("diffusion_model."+name+".forward", projected(layer.forward, branch))
    logging.info("Omni 2 Lite %s · %d modulation rows · adaptive dense attention",meta["variant"],clock.length)
    return patcher


class LiteLoader:
    CATEGORY = "LynnReal/Omni 2"
    RETURN_TYPES = ("MODEL",)
    FUNCTION = "load"

    @classmethod
    def INPUT_TYPES(cls):
        files = [p for p in folder_paths.get_filename_list("diffusion_models")
                 if Path(p).name.startswith("omni2_") and p.endswith("_lite.safetensors")]
        return {"required":{"unet_name":(files,)}}

    def load(self, unet_name):
        return (load_lite(folder_paths.get_full_path_or_raise("diffusion_models",unet_name)),)


_BUILD_LOCK = threading.Lock()


class LightVAE(comfy.sd.VAE):
    def encode(self, *args, **kwargs):
        try:
            return super().encode(*args, **kwargs)
        finally:
            # Reference latents stay valid while Qwen uses the same device.
            comfy.model_management.unload_model_and_clones(
                self.patcher, unload_additional_models=False)


class LightVAELoader:
    CATEGORY = "LynnReal/Omni 2"
    RETURN_TYPES = ("VAE",)
    FUNCTION = "load"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required":{"vae_name":([p for p in folder_paths.get_filename_list("vae")
                                        if "light_vae" in p],)}}

    def load(self, vae_name):
        path = folder_paths.get_full_path_or_raise("vae",vae_name)
        sd, metadata = comfy.utils.load_torch_file(path,return_metadata=True)
        depth = {int(k.split(".")[2]) for k in sd if k.startswith("decoder.transformer_blocks.")}
        if depth != set(range(26)):
            raise ValueError("Expected the 26-block H3 Light VAE")
        # ComfyUI currently instantiates a 36-block decoder. Scope the 1.0
        # depth override to this thread and only to this constructor call.
        with _BUILD_LOCK:
            original = h3vae.ViT3DDecoder.__init__
            owner = threading.get_ident()
            def init(decoder,*args,**kwargs):
                if threading.get_ident() == owner:
                    kwargs["num_layers"] = len(depth)
                original(decoder,*args,**kwargs)
            h3vae.ViT3DDecoder.__init__ = init
            try:
                vae = LightVAE(sd=sd,metadata=metadata)
            finally:
                h3vae.ViT3DDecoder.__init__ = original
        vae.throw_exception_if_invalid()
        core = vae.first_stage_model
        if len(core.decoder.transformer_blocks) != len(depth):
            raise RuntimeError("Unexpected decoder depth")
        core.tile_size, core.tile_overlap_min = 272,16
        logging.info("Omni 2 Light VAE · 26 blocks · tiles 272 / overlap 16")
        return (vae,)
