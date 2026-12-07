"""Media inspection: turn raw ffprobe JSON into the fields the UI needs."""
from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path

from clipship.config import SUPPORTED_AUDIO_EXT, SUPPORTED_VIDEO_EXT
from clipship.media.ffmpeg import FFmpegError, run_probe

# Codecs/containers an HTML5 <video> element plays reliably in Chrome, Edge and Safari.
_BROWSER_OK = {
    (".mp4", "h264"), (".mov", "h264"), (".mp4", "av1"),
    (".webm", "vp8"), (".webm", "vp9"), (".webm", "av1"),
}


class MediaError(ValueError):
    pass


@dataclass
class MediaInfo:
    duration: float
    width: int
    height: int
    fps: float | None
    has_audio: bool
    audio_streams: int
    video_codec: str
    audio_codec: str | None
    rotation: int
    pix_fmt: str | None
    needs_proxy: bool

    def to_dict(self) -> dict:
        return asdict(self)


def _parse_rate(rate: str | None) -> float | None:
    if not rate or rate in ("0/0", "0"):
        return None
    try:
        if "/" in rate:
            n, d = rate.split("/", 1)
            return round(float(n) / float(d), 3) if float(d) else None
        return round(float(rate), 3)
    except ValueError:
        return None


def _rotation(stream: dict) -> int:
    rot = stream.get("tags", {}).get("rotate")
    for sd in stream.get("side_data_list", []) or []:
        if "rotation" in sd:
            rot = sd["rotation"]
    try:
        return int(float(rot)) % 360 if rot is not None else 0
    except (TypeError, ValueError):
        return 0


def interpret(path: Path, data: dict) -> MediaInfo:
    streams = data.get("streams") or []
    video = next(
        (s for s in streams if s.get("codec_type") == "video"
         and not (s.get("disposition") or {}).get("attached_pic")),
        None,
    )
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    if video is None:
        raise MediaError(f"{path.name} could not be imported: no video stream found.")

    duration = None
    for candidate in (data.get("format", {}).get("duration"), video.get("duration")):
        try:
            if candidate is not None and float(candidate) > 0:
                duration = float(candidate)
                break
        except ValueError:
            continue
    if not duration:
        raise MediaError(f"{path.name} could not be imported: the duration is unknown (file may be damaged).")

    width, height = int(video.get("width") or 0), int(video.get("height") or 0)
    if width <= 0 or height <= 0:
        raise MediaError(f"{path.name} could not be imported: the video size is unknown.")

    rotation = _rotation(video)
    if rotation in (90, 270):
        width, height = height, width

    fps = _parse_rate(video.get("avg_frame_rate")) or _parse_rate(video.get("r_frame_rate"))
    codec = (video.get("codec_name") or "unknown").lower()
    pix_fmt = video.get("pix_fmt")
    ext = path.suffix.lower()
    needs_proxy = (
        (ext, codec) not in _BROWSER_OK
        or max(width, height) > 1920
        or (codec == "h264" and pix_fmt not in (None, "yuv420p", "yuvj420p"))
    )
    return MediaInfo(
        duration=round(duration, 3),
        width=width,
        height=height,
        fps=fps,
        has_audio=bool(audio),
        audio_streams=len(audio),
        video_codec=codec,
        audio_codec=(audio[0].get("codec_name") if audio else None),
        rotation=rotation,
        pix_fmt=pix_fmt,
        needs_proxy=needs_proxy,
    )


def inspect(ffprobe: str, path: Path) -> tuple[MediaInfo, dict]:
    if path.suffix.lower() not in SUPPORTED_VIDEO_EXT:
        raise MediaError(
            f"{path.name} is not a supported video. Supported formats: MP4, MOV, MKV, WebM."
        )
    if not path.is_file():
        raise MediaError(f"{path.name} could not be found.")
    if path.stat().st_size == 0:
        raise MediaError(f"{path.name} is empty (0 bytes).")
    try:
        data = run_probe(ffprobe, path)
    except FFmpegError as e:
        detail = str(e).replace(str(path), path.name).replace(f"{path.name}: ", "")
        raise MediaError(f"{path.name} could not be read. It may be damaged or not a real video. ({detail})") from e
    return interpret(path, data), data


def inspect_audio(ffprobe: str, path: Path) -> tuple[MediaInfo, dict]:
    """Music / narration files: MP3, WAV, M4A, AAC."""
    if path.suffix.lower() not in SUPPORTED_AUDIO_EXT:
        raise MediaError(f"{path.name} is not a supported audio file. Supported formats: MP3, WAV, M4A, AAC.")
    if not path.is_file():
        raise MediaError(f"{path.name} could not be found.")
    if path.stat().st_size == 0:
        raise MediaError(f"{path.name} is empty (0 bytes).")
    try:
        data = run_probe(ffprobe, path)
    except FFmpegError as e:
        detail = str(e).replace(str(path), path.name).replace(f"{path.name}: ", "")
        raise MediaError(f"{path.name} could not be read. It may be damaged. ({detail})") from e
    audio = [s for s in data.get("streams") or [] if s.get("codec_type") == "audio"]
    if not audio:
        raise MediaError(f"{path.name} has no audio in it.")
    dur = None
    for cand in (data.get("format", {}).get("duration"), audio[0].get("duration")):
        try:
            if cand is not None and float(cand) > 0:
                dur = float(cand)
                break
        except ValueError:
            continue
    if not dur:
        raise MediaError(f"{path.name}: the length is unknown (file may be damaged).")
    info = MediaInfo(duration=round(dur, 3), width=0, height=0, fps=None, has_audio=True, audio_streams=len(audio),
                     video_codec="", audio_codec=audio[0].get("codec_name"), rotation=0, pix_fmt=None, needs_proxy=False)
    return info, data
