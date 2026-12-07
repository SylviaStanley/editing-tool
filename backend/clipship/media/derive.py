"""Thumbnail and preview-copy (proxy) generation."""
from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

from clipship.media.ffmpeg import ProgressFn, run_ffmpeg


def make_thumbnail(ffmpeg: str, src: Path, out: Path, duration: float, tmp_dir: Path) -> Path:
    at = min(1.0, duration / 3) if duration > 0 else 0
    tmp = tmp_dir / f"{out.stem}.{os.getpid()}.{threading.get_ident()}.tmp.jpg"
    try:
        run_ffmpeg(ffmpeg, [
            "-ss", f"{at:.3f}", "-i", str(src),
            "-frames:v", "1", "-vf", "scale=480:-2", "-q:v", "4", "-update", "1",
            str(tmp),
        ], timeout=120)
        os.replace(tmp, out)
    finally:
        tmp.unlink(missing_ok=True)
    return out


def proxy_encoder_args(encoders: set[str]) -> list[str]:
    """VideoToolbox on Apple Silicon for speed; libx264 everywhere else."""
    if sys.platform == "darwin" and "h264_videotoolbox" in encoders:
        return ["-c:v", "h264_videotoolbox", "-b:v", "2500k"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "28"]


def make_proxy(
    ffmpeg: str, src: Path, out: Path, duration: float, tmp_dir: Path, encoders: set[str],
    has_audio: bool, on_progress: ProgressFn | None = None, cancel: threading.Event | None = None,
) -> Path:
    tmp = tmp_dir / f"{out.stem}.{os.getpid()}.{threading.get_ident()}.tmp.mp4"
    args = [
        "-i", str(src),
        "-map", "0:v:0", *(["-map", "0:a:0"] if has_audio else []),
        "-vf", "scale=-2:'min(540,ih)'", "-pix_fmt", "yuv420p",
        *proxy_encoder_args(encoders),
        *(["-c:a", "aac", "-b:a", "128k", "-ac", "2"] if has_audio else ["-an"]),
        "-movflags", "+faststart",
        str(tmp),
    ]
    try:
        run_ffmpeg(ffmpeg, args, duration=duration, on_progress=on_progress, cancel=cancel)
        os.replace(tmp, out)
    finally:
        tmp.unlink(missing_ok=True)
    return out
