"""Thin, safe wrappers around FFmpeg/FFprobe.

* Always an argument list, never `shell=True`.
* Inputs are passed after `-i` as separate arguments, so filenames can't inject options.
* Long runs report progress through `-progress pipe:1` and can be cancelled.
"""
from __future__ import annotations

import json
import os
import subprocess
import threading
from pathlib import Path
from typing import Callable

ProgressFn = Callable[[float], None]


class FFmpegError(RuntimeError):
    pass


class Cancelled(RuntimeError):
    pass


def _no_window_kwargs() -> dict:
    # Hide console windows on Windows.
    if os.name == "nt":
        return {"creationflags": 0x08000000}  # CREATE_NO_WINDOW
    return {}


def run_probe(ffprobe: str, path: Path, timeout: float = 60) -> dict:
    args = [ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", "--", str(path)]
    try:
        proc = subprocess.run(args, capture_output=True, timeout=timeout, **_no_window_kwargs())
    except FileNotFoundError as e:
        raise FFmpegError("FFprobe was not found. Install FFmpeg and try again.") from e
    except subprocess.TimeoutExpired as e:
        raise FFmpegError("Reading the file took too long.") from e
    if proc.returncode != 0:
        msg = proc.stderr.decode("utf-8", "replace").strip().splitlines()
        raise FFmpegError(msg[-1] if msg else "The file could not be read.")
    try:
        return json.loads(proc.stdout.decode("utf-8", "replace") or "{}")
    except json.JSONDecodeError as e:
        raise FFmpegError("FFprobe returned unreadable output.") from e


def run_ffmpeg(
    ffmpeg: str,
    args: list[str],
    *,
    duration: float | None = None,
    on_progress: ProgressFn | None = None,
    cancel: threading.Event | None = None,
    timeout: float | None = None,
) -> None:
    """Run ffmpeg with `args` (everything after the binary). Raises on failure/cancel."""
    full = [ffmpeg, "-hide_banner", "-nostdin", "-y", "-progress", "pipe:1", "-nostats", *args]
    try:
        proc = subprocess.Popen(
            full, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **_no_window_kwargs()
        )
    except FileNotFoundError as e:
        raise FFmpegError("FFmpeg was not found. Install FFmpeg and try again.") from e

    stderr_tail: list[str] = []

    def _drain_stderr() -> None:
        assert proc.stderr is not None
        for raw in proc.stderr:
            stderr_tail.append(raw.decode("utf-8", "replace").rstrip())
            del stderr_tail[:-20]

    t = threading.Thread(target=_drain_stderr, daemon=True)
    t.start()

    def _watch_cancel() -> None:
        if cancel is None:
            return
        while proc.poll() is None:
            if cancel.wait(0.2):
                proc.terminate()
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                return

    w = threading.Thread(target=_watch_cancel, daemon=True)
    w.start()

    assert proc.stdout is not None
    for raw in proc.stdout:
        line = raw.decode("utf-8", "replace").strip()
        if on_progress and duration and line.startswith("out_time_us="):
            try:
                us = int(line.split("=", 1)[1])
                on_progress(max(0.0, min(1.0, us / 1_000_000 / duration)))
            except ValueError:
                pass
    try:
        proc.wait(timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        raise FFmpegError("Processing timed out.")
    t.join(2)
    if cancel is not None and cancel.is_set():
        raise Cancelled("Cancelled")
    if proc.returncode != 0:
        tail = [l for l in stderr_tail if l.strip()]
        raise FFmpegError(tail[-1] if tail else f"FFmpeg failed (code {proc.returncode}).")
    if on_progress:
        on_progress(1.0)
