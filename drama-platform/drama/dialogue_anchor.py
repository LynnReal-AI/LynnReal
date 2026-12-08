"""Keep a verified exchange on the target audio clock during joint denoising."""

from pathlib import Path
from types import SimpleNamespace
import wave

from .set_anchor import shot_file


def request_window(folder, spec, frames, mode, references):
    if not isinstance(spec, dict) or spec.keys() != {"start_frame", "frames"}:
        raise ValueError("A dialogue window needs its start frame and duration")
    start, length = spec["start_frame"], spec["frames"]
    if type(start) is not int or type(length) is not int or start < 0 or length <= 0 or start + length > frames:
        raise ValueError("The dialogue window must fit the video timeline")
    audio = [ref["name"] for ref in references if ref["kind"] == "audio"]
    if (mode != "ref2v" or len(audio) != 1 or len(references) < 2
            or any(ref["kind"] not in {"image", "audio"} for ref in references)):
        raise ValueError("Timed dialogue uses one WAV alongside image references")
    source = shot_file(folder, audio[0])
    if Path(source).suffix.lower() != ".wav":
        raise ValueError("Timed dialogue requires a PCM WAV")
    with wave.open(source, "rb") as clip:
        if abs(clip.getnframes() - round(length * clip.getframerate() / 24)) > 1:
            raise ValueError("The recorded dialogue needs the same duration as its window")
    return start, length


def prepare_projection(audio, condition, start, length, torch):
    """Map each recorded channel to the matching generated audio rows."""
    if (condition is None or condition.ndim != 2 or audio.ndim != 2
            or condition.shape[1] != audio.shape[1] or condition.shape[0] % 2 or audio.shape[0] % 2):
        raise ValueError("Timed dialogue does not match the stereo latent layout")
    target, recorded = audio.shape[0] // 2, condition.shape[0] // 2
    if recorded <= 0 or abs(recorded - length) > 1 or start + length > target:
        raise ValueError("Timed dialogue latents do not match the recorded window")
    usable = min(length, recorded)
    rows = torch.arange(start, start + usable, device=audio.device)
    rows = torch.cat((rows, rows + target))
    clean = condition.reshape(2, recorded, -1)[:, :usable].reshape(-1, audio.shape[1]).to(audio)
    return SimpleNamespace(rows=rows, clean=clean, noise=audio.index_select(0, rows), alpha=1.)
