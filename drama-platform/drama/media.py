import json
import re
import subprocess
import warnings
from pathlib import Path

from PIL import Image, ImageOps


LIGHT_CHANGE = re.compile(r"\b(?:lightning|blackout|fades? (?:to|from)|(?:lights?|lamps?) (?:flickers?|dims?)|"
                          r"exposure (?:changes|shifts)|darkens|brightens)\b|闪白|闪黑|闪电|熄灯|渐暗|渐亮", re.I)


class MediaError(ValueError):
    pass


AUDIO_FORMATS = {
    "audio/wav": "wav", "audio/x-wav": "wav", "audio/wave": "wav",
    "audio/mpeg": "mp3", "audio/mp3": "mp3", "audio/mp4": "mov", "audio/x-m4a": "mov",
    "audio/flac": "flac", "audio/x-flac": "flac", "audio/ogg": "ogg", "audio/webm": "matroska",
}
AUDIO_SUFFIXES = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4",
                  ".flac": "audio/flac", ".ogg": "audio/ogg", ".opus": "audio/ogg", ".webm": "audio/webm"}


def run(command, seconds, message="无法读取或转换这个视频。请使用 4–15 秒的 MP4。"):
    try:
        return subprocess.run(
            command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=seconds,
        ).stdout
    except (subprocess.SubprocessError, OSError) as exc:
        raise MediaError(message) from exc


def normalize(source, content_type, name, tools, *, keep_audio=True, filename=None):
    content_type = content_type.partition(";")[0].lower()
    if content_type in {"", "application/octet-stream"} and filename:
        content_type = AUDIO_SUFFIXES.get(Path(filename).suffix.lower(), content_type)
    if audio_format := AUDIO_FORMATS.get(content_type):
        result = Path(name).with_suffix(".wav")
        run([
            tools["ffmpeg"], "-v", "error", "-nostdin", "-xerror", "-threads", "2",
            "-protocol_whitelist", "file,pipe", "-f", audio_format, "-i", str(source),
            "-map", "0:a:0", "-vn", "-sn", "-dn", "-map_metadata", "-1", "-t", "15",
            "-c:a", "pcm_s16le", "-ac", "2", "-ar", "32000", str(result),
        ], 25, "无法读取参考音频。请上传 WAV、MP3、M4A、FLAC、OGG 或 WebM 音频。")
        import wave

        with wave.open(str(result), "rb") as audio:
            if audio.getnframes() < 3200:
                raise MediaError("参考音频至少需要 0.1 秒。")
        return result, "audio"
    image = content_type in {"image/jpeg", "image/png", "image/webp"}
    if image:
        result = Path(name).with_suffix(".jpg")
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(source, formats=["JPEG", "PNG", "WEBP"]) as opened:
                    if opened.width * opened.height > 16_000_000:
                        raise MediaError("参考图超过 1600 万像素。")
                    if opened.n_frames != 1:
                        raise MediaError("请上传静态参考图。")
                    pixels = ImageOps.exif_transpose(opened).convert("RGB")
                    pixels.thumbnail((1536, 1536), Image.Resampling.LANCZOS)
                    pixels.save(result, quality=95)
        except (OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
            raise MediaError("参考图无法读取。") from exc
        return result, "image"

    if content_type not in {"video/mp4", "application/octet-stream", ""}:
        raise MediaError("参考素材支持 JPEG、PNG、WebP、MP4 和常用音频格式。")
    probe = [
        tools["ffprobe"], "-v", "error", "-protocol_whitelist", "file,pipe",
        "-f", "mov", "-select_streams", "v:0",
        "-show_entries", "stream=width,height:format=duration", "-of", "json", str(source),
    ]
    info = json.loads(run(probe, 10))
    try:
        width, height = (int(info["streams"][0][k]) for k in ("width", "height"))
        duration = float(info["format"]["duration"])
    except (ValueError, KeyError, IndexError) as exc:
        raise MediaError("MP4 缺少有效的视频轨。") from exc
    if not 0.1 <= duration <= 15.5 or min(width, height) < 32 or max(width, height) > 4096:
        raise MediaError("参考视频最长 15 秒，边长须在 32 到 4096 像素之间。")
    result = Path(name).with_suffix(".mp4")
    audio = ["-map", "0:a:0?", "-c:a", "aac", "-ac", "2", "-ar", "32000"] if keep_audio else ["-an"]
    run([
        tools["ffmpeg"], "-v", "error", "-nostdin", "-xerror", "-threads", "2",
        "-protocol_whitelist", "file,pipe", "-f", "mov", "-i", str(source),
        "-map", "0:v:0", "-t", "15", *audio, "-sn", "-dn", "-map_metadata", "-1",
        "-vf", "scale='min(1280,iw)':'min(1280,ih)':force_original_aspect_ratio=decrease:"
               "force_divisible_by=2,fps=24",
        "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-threads", "2",
        "-movflags", "+faststart", str(result),
    ], 45)
    return result, "video"


def dimensions(path, kind, tools):
    if kind == "image":
        with Image.open(path) as picture:
            return picture.size
    output = run([tools["ffprobe"], "-v", "error", "-select_streams", "v:0",
                  "-show_entries", "stream=width,height", "-of", "json", str(path)], 10)
    stream = json.loads(output)["streams"][0]
    return int(stream["width"]), int(stream["height"])
