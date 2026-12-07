"""Deterministic media analysis with FFmpeg (no AI): loudness, colour statistics, silence."""
from __future__ import annotations

import json
import math
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from clipship.media.ffmpeg import _no_window_kwargs


def _ffmpeg_stderr(ffmpeg: str, args: list[str], timeout: float = 300) -> str:
    p = subprocess.run([ffmpeg, "-hide_banner", "-nostdin", *args], capture_output=True, timeout=timeout,
                       **_no_window_kwargs())
    return p.stderr.decode("utf-8", "replace")


def loudness(ffmpeg: str, path: str, start: float, dur: float) -> float | None:
    """Integrated loudness (LUFS) of a section, or None if silent/unmeasurable."""
    err = _ffmpeg_stderr(ffmpeg, ["-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", path, "-vn",
                                  "-af", "loudnorm=print_format=json", "-f", "null", "-"])
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", err, re.S)
    if not m:
        return None
    try:
        val = float(json.loads(m.group(0))["input_i"])
    except (ValueError, KeyError):
        return None
    return None if not math.isfinite(val) or val < -60 else val


@dataclass
class ColorStats:
    y: float      # average luma 0-255
    low: float    # 10th percentile luma
    high: float   # 90th percentile luma
    sat: float    # average saturation
    warmth: float # V - U (red-ish minus blue-ish)


def color_stats(ffmpeg: str, path: str, start: float, dur: float) -> ColorStats | None:
    vals: list[dict[str, float]] = []
    for frac in (0.2, 0.5, 0.8):
        t = start + dur * frac
        err = _ffmpeg_stderr(ffmpeg, ["-ss", f"{t:.3f}", "-i", path, "-frames:v", "1", "-an",
                                      "-vf", "scale=160:-2,signalstats,metadata=print", "-f", "null", "-"], timeout=60)
        d = {}
        for key in ("YAVG", "YLOW", "YHIGH", "SATAVG", "UAVG", "VAVG"):
            m = re.search(rf"lavfi\.signalstats\.{key}=([\d.]+)", err)
            if m:
                d[key] = float(m.group(1))
        if len(d) == 6:
            vals.append(d)
    if not vals:
        return None
    avg = {k: sum(v[k] for v in vals) / len(vals) for k in vals[0]}
    return ColorStats(avg["YAVG"], avg["YLOW"], avg["YHIGH"], avg["SATAVG"], avg["VAVG"] - avg["UAVG"])


def match_color(ref: ColorStats, cur: ColorStats) -> dict[str, float]:
    """eq/colorbalance settings that move `cur` towards `ref`. Clamped to gentle ranges."""
    def clamp(v, lo, hi):
        return max(lo, min(hi, v))
    contrast = clamp((ref.high - ref.low) / max(1.0, cur.high - cur.low), 0.75, 1.35)
    brightness = clamp((ref.y - cur.y) / 255.0, -0.25, 0.25)
    saturation = clamp(ref.sat / max(1.0, cur.sat), 0.6, 1.6)
    temperature = clamp((ref.warmth - cur.warmth) / 40.0, -0.6, 0.6)
    return {"brightness": round(brightness, 3), "contrast": round(contrast, 3),
            "saturation": round(saturation, 3), "gamma": 1.0, "temperature": round(temperature, 3)}


def silences(ffmpeg: str, path: str, start: float, dur: float, noise_db: float = -35, min_len: float = 0.6) -> list[tuple[float, float]]:
    err = _ffmpeg_stderr(ffmpeg, ["-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", path, "-vn",
                                  "-af", f"silencedetect=noise={noise_db}dB:d={min_len}", "-f", "null", "-"])
    out, cur = [], None
    for line in err.splitlines():
        m = re.search(r"silence_start: (-?[\d.]+)", line)
        if m:
            cur = max(0.0, float(m.group(1)))
        m = re.search(r"silence_end: ([\d.]+)", line)
        if m and cur is not None:
            out.append((round(cur, 2), round(float(m.group(1)), 2)))
            cur = None
    if cur is not None:
        out.append((round(cur, 2), round(dur, 2)))
    return out


def parallel(fn, items, workers: int = 4):
    with ThreadPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(fn, items))
