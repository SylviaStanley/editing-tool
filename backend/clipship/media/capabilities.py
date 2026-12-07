"""System check: what the installed FFmpeg can do."""
from __future__ import annotations

import platform
import re
import subprocess
import sys

from clipship.media.ffmpeg import _no_window_kwargs

REQUIRED_ENCODERS = {"libx264": "H.264 export", "aac": "AAC audio"}
REQUIRED_FILTERS = {
    "xfade": "video transitions", "acrossfade": "audio transitions", "drawtext": "text overlays",
    "subtitles": "burned-in subtitles", "afftdn": "noise reduction", "loudnorm": "volume normalisation",
    "silencedetect": "silence detection", "eq": "brightness/contrast/saturation",
    "boxblur": "blurred background", "sidechaincompress": "music ducking",
}
OPTIONAL_ENCODERS = {"h264_videotoolbox": "fast previews on Mac"}


def _run(args: list[str]) -> str:
    try:
        p = subprocess.run(args, capture_output=True, timeout=20, **_no_window_kwargs())
        return p.stdout.decode("utf-8", "replace")
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return ""


def ffmpeg_version(ffmpeg: str) -> str | None:
    out = _run([ffmpeg, "-hide_banner", "-version"])
    m = re.search(r"ffmpeg version (\S+)", out)
    return m.group(1) if m else None


def list_encoders(ffmpeg: str) -> set[str]:
    out = _run([ffmpeg, "-hide_banner", "-encoders"])
    names = set()
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 2 and re.fullmatch(r"[VAS][F.][S.][X.][B.][D.]", parts[0]):
            names.add(parts[1])
    return names


def list_filters(ffmpeg: str) -> set[str]:
    out = _run([ffmpeg, "-hide_banner", "-filters"])
    names = set()
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 3 and re.fullmatch(r"[T.][S.][C.]?", parts[0]):
            names.add(parts[1])
    return names


def system_report(ffmpeg: str, ffprobe: str) -> dict:
    ver = ffmpeg_version(ffmpeg)
    probe_ok = bool(_run([ffprobe, "-hide_banner", "-version"]))
    encoders = list_encoders(ffmpeg) if ver else set()
    filters = list_filters(ffmpeg) if ver else set()
    checks = []
    checks.append({"name": "FFmpeg", "ok": bool(ver), "detail": ver or "Not found. Install FFmpeg.", "required": True})
    checks.append({"name": "FFprobe", "ok": probe_ok, "detail": "Found" if probe_ok else "Not found. Install FFmpeg.", "required": True})
    py_ok = sys.version_info >= (3, 10)
    checks.append({"name": "Python", "ok": py_ok, "detail": platform.python_version(), "required": True})
    for name, why in REQUIRED_ENCODERS.items():
        checks.append({"name": f"Encoder {name}", "ok": name in encoders, "detail": why, "required": True})
    for name, why in REQUIRED_FILTERS.items():
        checks.append({"name": f"Filter {name}", "ok": name in filters, "detail": why, "required": True})
    for name, why in OPTIONAL_ENCODERS.items():
        checks.append({"name": f"Encoder {name}", "ok": name in encoders, "detail": why, "required": False})
    try:
        from clipship.publish.secrets import available
        kc = available()
    except Exception:  # keyring missing or broken
        kc = False
    checks.append({"name": "System keychain", "ok": kc, "required": False,
                   "detail": "stores YouTube/Facebook/Instagram sign-ins" if kc else "not available: publishing can't save sign-ins"})
    return {
        "platform": f"{platform.system()} {platform.machine()}",
        "ok": all(c["ok"] for c in checks if c["required"]),
        "checks": checks,
        "encoders": sorted(encoders & set(REQUIRED_ENCODERS) | encoders & set(OPTIONAL_ENCODERS)),
    }


def xfade_supports(ffmpeg: str, transition: str) -> bool:
    """Some xfade transitions (e.g. zoomin) only exist in newer FFmpeg builds."""
    import subprocess as sp
    args = [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=black:s=32x32:d=0.5",
            "-f", "lavfi", "-i", "color=white:s=32x32:d=0.5", "-filter_complex",
            f"[0][1]xfade=transition={transition}:duration=0.2:offset=0.2", "-f", "null", "-"]
    try:
        return sp.run(args, capture_output=True, timeout=20, **_no_window_kwargs()).returncode == 0
    except (FileNotFoundError, sp.TimeoutExpired):
        return False
