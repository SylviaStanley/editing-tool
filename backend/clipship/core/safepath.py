"""Path safety helpers.

Rules:
* Source media is only ever *read*. Every write goes through `ensure_writable`, which
  only allows locations inside the app library (or a folder the user picked for export).
* Paths coming from the browser are resolved (symlinks and `..` collapsed) and must sit
  inside an allowed root before we touch them.
"""
from __future__ import annotations

import os
from pathlib import Path


class UnsafePathError(ValueError):
    pass


def resolve(path: str | os.PathLike) -> Path:
    if not isinstance(path, (str, os.PathLike)) or str(path).strip() == "":
        raise UnsafePathError("Empty path")
    if "\x00" in str(path):
        raise UnsafePathError("Invalid path")
    return Path(path).expanduser().resolve(strict=False)


def is_within(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def ensure_within(path: str | os.PathLike, roots: list[Path]) -> Path:
    p = resolve(path)
    for root in roots:
        if is_within(p, resolve(root)):
            return p
    raise UnsafePathError("This location is outside the folders Clip & Ship is allowed to use.")


def ensure_writable(path: str | os.PathLike, writable_roots: list[Path]) -> Path:
    """Guard for every file the app writes or deletes."""
    return ensure_within(path, writable_roots)


def safe_filename(name: str, default: str = "file") -> str:
    """Keep only the final component and strip characters that are troublesome on any OS."""
    base = Path(name.replace("\\", "/")).name
    cleaned = "".join(c for c in base if c not in '<>:"/\\|?*' and ord(c) >= 32).strip(" .")
    return cleaned[:180] or default
