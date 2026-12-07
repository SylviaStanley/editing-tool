"""Derived-file cache (thumbnails, preview copies).

Keys come from (path, size, mtime) so a cached file is reused across projects and
automatically ignored when the source changes. The cache folder is always safe to delete.
"""
from __future__ import annotations

import hashlib
from pathlib import Path


def cache_key(path: Path, size: int, mtime: float, kind: str) -> str:
    h = hashlib.sha256(f"{kind}|{path}|{size}|{mtime:.3f}".encode("utf-8")).hexdigest()
    return h[:32]


def cache_file(cache_dir: Path, path: Path, size: int, mtime: float, kind: str, ext: str) -> Path:
    key = cache_key(path, size, mtime, kind)
    sub = cache_dir / kind / key[:2]
    sub.mkdir(parents=True, exist_ok=True)
    return sub / f"{key}{ext}"
