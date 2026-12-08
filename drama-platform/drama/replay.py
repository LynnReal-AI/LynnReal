"""Replay the exact held-out sample geometry, noise and conditioning."""
import hashlib
from pathlib import Path


def frozen_entry(name, checkpoint, sampler, path, tdm, torch, infer, change_encoder):
    fixture = checkpoint / "code" / "fixtures" / name
    record = infer.read_json(fixture / "original_sampling.json")
    if infer.sha256(fixture / "prompt.txt") != record["prompt_sha256"]:
        raise ValueError("Frozen prompt checksum differs")
    if name == "t2v":
        entry, crop = infer.text_entry(fixture, record, None, path.parent / "conditioning",
                                      checkpoint, False, tdm, torch)
    else:
        entry, crop = infer.reference_entry(name, fixture, record, torch)
    if int(entry["layout"].sequence_length) != record["packed_tokens"]:
        raise ValueError("Frozen packed layout differs")
    y, x, height, width = crop
    if [width, height] != record["resolution"]:
        raise ValueError("Frozen crop differs")
    item = dict(id=name, mode=name, seed=record["seed"], frames=record["frames"], fps=record["fps"],
                crop=(x, y, x + width, y + height),
                native_resolution=tuple(reversed(entry["video_shape"][1:])))
    stats = None
    if change_encoder:
        # Replay text only if the archived text ABI can be reconstructed.
        archive = Path(record["original_case"])
        references = []
        aligned = []
        if name != "t2v":
            for index, row in enumerate(record["references"]):
                references.append({"path": str(archive / "references" / row["file"])})
                if row["role"] in {"body_pose", "white_structure_reference"}:
                    aligned.append(index)
        text_item = dict(item, mode="t2v" if name == "t2v" else "ref2v", prompt=entry["caption"],
                         references=references, aligned_indices=aligned)
        # BF16 and NVFP4 have separate cache namespaces, even with the same weights.
        cache = path.parent / "conditioning"
        vanilla = getattr(tdm.conditioning_layer, "bf16_scope", None)
        if vanilla is None:
            raise RuntimeError("The NVFP4 encoder has no BF16 replay scope")
        quantized = tdm.conditioning_layer
        tdm.conditioning_layer = vanilla
        try:
            bf_dir = cache / "bf16"
            bf_dir.mkdir(exist_ok=True)
            baseline, _ = sampler.encode_prompt(text_item, tdm, cache=bf_dir)
        finally:
            tdm.conditioning_layer = quantized
        baseline_prompt = baseline["prompt_embeds"]
        reference = entry["prompt"]
        if baseline_prompt.shape != reference.shape:
            raise ValueError("Regenerated BF16 conditioning shape differs from the archived reference")
        baseline_error = ((baseline_prompt.float() - reference.float()).norm()
                          / reference.float().norm().clamp_min(1e-8)).item()
        if baseline_error > .01:
            raise ValueError(f"Regenerated BF16 conditioning differs from original: {baseline_error:.5f}")
        candidate, _ = sampler.encode_prompt(text_item, tdm, cache=sampler.CONDITIONING_CACHE)
        if not torch.equal(candidate["text_token_tags"], baseline["text_token_tags"]):
            raise ValueError("NVFP4 changed the frozen conditioning layout")
        entry["baseline_prompt"] = reference
        entry["prompt"] = candidate["prompt_embeds"]
        relative_drift = ((entry["prompt"].float() - baseline_prompt.float()).norm()
                          / baseline_prompt.float().norm().clamp_min(1e-8)).item()
        stats = {"bf16_replay_relative_error": baseline_error,
                 "candidate_vs_regenerated_bf16_relative_error": relative_drift,
                 "candidate_relative_error": ((entry["prompt"].float() - reference.float()).norm()
                                              / reference.float().norm().clamp_min(1e-8)).item()}
    return entry, item, stats


def matching_t2v_fixture(checkpoint, item, infer):
    if item["mode"] != "t2v" or item["references"]:
        return None
    fixture = checkpoint / "code" / "fixtures" / "t2v" / "original_sampling.json"
    if not fixture.is_file():
        return None
    record = infer.read_json(fixture)
    width, height = record["resolution"]
    if (item["frames"], item["native_resolution"], item["crop"]) != (
        record["frames"], (width, height), (0, 0, width, height)
    ):
        return None
    digest = hashlib.sha256(item["prompt"].encode("utf-8")).hexdigest()
    return "t2v" if digest == record["prompt_sha256"] else None
