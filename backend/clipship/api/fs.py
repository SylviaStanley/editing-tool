"""Built-in file browser. The backend can see real paths, unlike the browser,
so files picked here are referenced in place instead of being copied."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from clipship.api.deps import AppContext, ctx
from clipship.config import SUPPORTED_AUDIO_EXT, SUPPORTED_VIDEO_EXT
from clipship.core.safepath import UnsafePathError, ensure_within, resolve

router = APIRouter(prefix="/api/fs", tags=["files"])


@router.get("/roots")
def roots(c: AppContext = Depends(ctx)) -> dict:
    """Shortcuts shown in the picker; only locations inside the allowed browse roots."""
    home = Path.home()
    candidates = [("Home", home)] + [(sub, home / sub) for sub in ("Desktop", "Downloads", "Movies", "Videos", "Documents")]
    candidates += [(str(r), r) for r in c.settings.browse_roots]
    out, seen = [], set()
    for name, p in candidates:
        rp = resolve(p)
        if rp in seen or not rp.is_dir():
            continue
        try:
            ensure_within(rp, c.settings.browse_roots)
        except UnsafePathError:
            continue
        seen.add(rp)
        out.append({"name": name if name in ("Home", "Desktop", "Downloads", "Movies", "Videos", "Documents") else rp.name or str(rp),
                    "path": str(rp)})
    return {"roots": out, "extensions": sorted(SUPPORTED_VIDEO_EXT)}


@router.get("/list")
def list_dir(path: str, kind: str = "video", c: AppContext = Depends(ctx)) -> dict:
    exts = SUPPORTED_AUDIO_EXT if kind == "audio" else SUPPORTED_VIDEO_EXT
    try:
        d = ensure_within(path, c.settings.browse_roots)
    except UnsafePathError as e:
        raise HTTPException(403, str(e))
    if not d.is_dir():
        raise HTTPException(404, "That folder could not be found.")
    dirs, files = [], []
    try:
        entries = list(d.iterdir())
    except PermissionError:
        raise HTTPException(403, "Clip & Ship doesn't have permission to open this folder. "
                                 "On macOS, check System Settings > Privacy & Security > Files and Folders.")
    for e in entries:
        if e.name.startswith("."):
            continue
        try:
            if e.is_dir():
                dirs.append({"name": e.name, "path": str(e)})
            elif e.is_file() and e.suffix.lower() in exts:
                files.append({"name": e.name, "path": str(e), "size": e.stat().st_size})
        except OSError:
            continue
    dirs.sort(key=lambda x: x["name"].lower())
    files.sort(key=lambda x: x["name"].lower())
    parent = None
    if d.parent != d:
        try:
            parent = str(ensure_within(d.parent, c.settings.browse_roots))
        except UnsafePathError:
            parent = None
    return {"path": str(d), "parent": parent, "dirs": dirs, "files": files}
