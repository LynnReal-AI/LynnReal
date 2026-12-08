"""Measure cast voice continuity from the actual rendered shot audio."""
import argparse
from pathlib import Path
import subprocess

from .creation import media_hash
from .dialogue import normalize_lines
from .state import read, write


def audio_samples(ffmpeg, media, *, start=0, end=None):
    import numpy as np

    command = [ffmpeg, "-nostdin", "-v", "error", "-ss", str(start), "-i", str(media), "-map", "0:a:0"]
    if end is not None:
        command.extend(("-t", str(end - start)))
    data = subprocess.check_output([*command, "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", "-f", "s16le", "-"],
                                   timeout=30)
    return np.frombuffer(data, dtype="<i2").astype(np.float32)


def speaker_encoder(model):
    import kaldi_native_fbank as kaldi
    import numpy as np
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(str(model), options, providers=["CPUExecutionProvider"])
    fbank = kaldi.FbankOptions()
    fbank.frame_opts.dither = 0
    fbank.frame_opts.window_type = "hamming"
    fbank.mel_opts.num_bins = 80

    def embed(wave):
        if len(wave) < 12800 or np.sqrt(np.mean(wave ** 2)) < 32:
            return None
        feature = kaldi.OnlineFbank(fbank)
        feature.accept_waveform(16000, wave.tolist())
        feature.input_finished()
        frames = np.stack([feature.get_frame(i) for i in range(feature.num_frames_ready)]).astype(np.float32)
        frames -= frames.mean(axis=0, keepdims=True)
        vector, = session.run(["embs"], {"feats": frames[None]})
        vector = vector[0]
        length = np.linalg.norm(vector)
        if length <= 0 or not np.isfinite(length):
            return None
        return vector / length

    return embed


def measure(root, model, ffmpeg):
    from itertools import combinations

    plan = read(root / "SHOT_PLAN.json")
    cast = plan["story"]["cast"]
    embed = speaker_encoder(model)
    receipt = root / "production.json"
    canonical = read(receipt).get("voices", {}) if receipt.is_file() else {}
    references, controls, voices, lines = {}, {}, {}, []
    for key in plan["stage3d"].get("voices", {}):
        path = root / "asset-refs" / f"character-{key}" / "voice.wav"
        if not path.is_file():
            continue
        identity = media_hash(path)
        if canonical and canonical.get(key) != identity:
            raise ValueError(f"Voice reference {key} differs from its production receipt")
        wave = audio_samples(ffmpeg, path)
        midpoint = len(wave) // 2
        left, right = embed(wave[:midpoint]), embed(wave[midpoint:])
        reference = embed(wave)
        if reference is None:
            continue
        references[key] = reference
        same = round(float(left @ right), 4) if left is not None and right is not None else None
        voices[key] = {"sha256": identity, "duration_seconds": len(wave) / 16000, "split_half_cosine": same}
    for first, second in combinations(references, 2):
        controls[f"{first}/{second}"] = round(float(references[first] @ references[second]), 4)
    for shot in plan["shots"]:
        number = shot["number"]
        clip = root / f"shot{number:02d}" / "video.mp4"
        for line in normalize_lines(shot.get("dialogue"), shot["seconds"], cast):
            speaker = line["speaker"]
            start, end = line["start"], line["end"]
            row = {"shot": number, "speaker": speaker, "start": start, "end": end}
            if speaker not in references or not clip.is_file():
                lines.append({**row, "status": "awaiting_media"})
                continue
            take = audio_samples(ffmpeg, clip, start=start, end=end)
            identity = embed(take)
            if identity is None:
                lines.append({**row, "status": "insufficient_audio"})
                continue
            scores = {key: round(float(identity @ reference), 4) for key, reference in references.items()}
            lines.append({**row, "status": "scored", "cosine_to_references": scores,
                          "closest_reference": max(scores, key=scores.get)})
    return {"model_sha256": media_hash(model), "reference_controls": voices,
            "different_speaker_cosine": controls, "planned_line_windows": lines}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("production", type=Path)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    write(args.output, measure(args.production, args.model, args.ffmpeg))


if __name__ == "__main__":
    main()
