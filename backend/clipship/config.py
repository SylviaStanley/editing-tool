"""Runtime configuration. Everything can be overridden with environment variables."""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

SUPPORTED_VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm"}
SUPPORTED_AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac"}  # used from Phase 4


def _default_library() -> Path:
    return Path.home() / "Clip&Ship Library"


def _default_browse_roots() -> list[Path]:
    env = os.environ.get("CLIPSHIP_BROWSE_ROOTS")
    if env:  # os.pathsep-separated list, e.g. for tests or extra drives
        return [Path(p).expanduser() for p in env.split(os.pathsep) if p]
    roots = [Path.home()]
    for extra in ("/Volumes", "/media", "/mnt"):
        p = Path(extra)
        if p.is_dir():
            roots.append(p)
    if os.name == "nt":  # Windows drive letters
        for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            p = Path(f"{letter}:\\")
            if p.exists():
                roots.append(p)
    return roots


@dataclass
class Settings:
    host: str = field(default_factory=lambda: os.environ.get("CLIPSHIP_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(os.environ.get("CLIPSHIP_PORT", "8765")))
    library: Path = field(
        default_factory=lambda: Path(os.environ["CLIPSHIP_LIBRARY"]).expanduser()
        if os.environ.get("CLIPSHIP_LIBRARY")
        else _default_library()
    )
    ffmpeg: str = field(default_factory=lambda: os.environ.get("CLIPSHIP_FFMPEG", "ffmpeg"))
    ffprobe: str = field(default_factory=lambda: os.environ.get("CLIPSHIP_FFPROBE", "ffprobe"))
    browse_roots: list[Path] = field(default_factory=_default_browse_roots)
    max_workers: int = 2
    # Publishing to YouTube/Instagram/Facebook is switched off for now. Set CLIPSHIP_PUBLISHING=1 to bring it back.
    publishing: bool = field(default_factory=lambda: os.environ.get("CLIPSHIP_PUBLISHING", "").lower() in ("1", "true", "yes", "on"))
    # Per-launch secret; the frontend must send it on every API call.
    token: str = field(default_factory=lambda: os.environ.get("CLIPSHIP_TOKEN") or secrets.token_urlsafe(24))
    dev_origins: list[str] = field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    @property
    def db_path(self) -> Path:
        return self.library / "clipship.db"

    @property
    def projects_dir(self) -> Path:
        return self.library / "projects"

    @property
    def cache_dir(self) -> Path:
        return self.library / "cache"

    @property
    def tmp_dir(self) -> Path:
        return self.library / "tmp"

    @property
    def exports_dir(self) -> Path:
        return self.library / "exports"

    def ensure_dirs(self) -> None:
        for d in (self.library, self.projects_dir, self.cache_dir, self.tmp_dir, self.exports_dir):
            d.mkdir(parents=True, exist_ok=True)
