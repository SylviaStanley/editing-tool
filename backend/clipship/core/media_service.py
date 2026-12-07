"""Importing media into a project and producing thumbnails / preview copies.

Files picked with the built-in browser are referenced where they are (no copy).
Files dropped into the browser window have to be uploaded, so they are copied into the
project's `imported/` folder; the UI labels that clearly.
"""
from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Any, BinaryIO

from clipship.config import SUPPORTED_AUDIO_EXT, SUPPORTED_VIDEO_EXT, Settings
from clipship.core.scenes import parse_scene
from clipship.core.safepath import ensure_within, ensure_writable, is_within, resolve, safe_filename
from clipship.jobs.queue import JobContext, JobQueue
from clipship.media.cache import cache_file
from clipship.media.derive import make_proxy, make_thumbnail
from clipship.media.probe import MediaError, inspect, inspect_audio
from clipship.store.db import Database, now_iso

UPLOAD_CHUNK = 1024 * 1024


class MediaService:
    def __init__(self, settings: Settings, db: Database, jobs: JobQueue, encoders: set[str]):
        self.s = settings
        self.db = db
        self.jobs = jobs
        self.encoders = encoders

    @property
    def writable_roots(self) -> list[Path]:
        return [self.s.library]

    # ---- queries -------------------------------------------------------
    def list(self, project_id: str) -> list[dict[str, Any]]:
        rows = self.db.query("SELECT * FROM media WHERE project_id=? ORDER BY created_at, name", (project_id,))
        return [self._public(r) for r in rows]

    def get_row(self, media_id: str) -> dict[str, Any]:
        row = self.db.one("SELECT * FROM media WHERE id=?", (media_id,))
        if not row:
            raise LookupError("Media not found.")
        return row

    def _public(self, r: dict) -> dict:
        out = {k: r[k] for k in (
            "id", "project_id", "name", "path", "imported_copy", "size", "status", "error", "duration",
            "width", "height", "fps", "video_codec", "needs_proxy", "scene_no", "created_at", "kind")}
        out["has_audio"] = bool(r["has_audio"])
        out["imported_copy"] = bool(r["imported_copy"])
        out["needs_proxy"] = bool(r["needs_proxy"])
        out["has_thumb"] = bool(r["thumb_path"] and Path(r["thumb_path"]).exists())
        out["preview_ready"] = (not r["needs_proxy"]) or bool(r["proxy_path"] and Path(r["proxy_path"]).exists())
        out["kind"] = r.get("kind") or "video"
        probe = json.loads(r["probe_json"]) if r["probe_json"] else {}
        out["audio_streams"] = probe.get("audio_streams", 0)
        out["audio_codec"] = probe.get("audio_codec")
        out["rotation"] = probe.get("rotation", 0)
        return out

    # ---- import --------------------------------------------------------
    def import_paths(self, project_id: str, paths: list[str]) -> dict[str, Any]:
        """Reference files in place. Returns imported items and per-file errors."""
        imported, errors = [], []
        existing = {r["path"] for r in self.db.query("SELECT path FROM media WHERE project_id=?", (project_id,))}
        for raw in paths:
            name = Path(str(raw)).name or str(raw)
            try:
                p = ensure_within(raw, self.s.browse_roots + [self.s.library])
                if str(p) in existing:
                    errors.append({"file": name, "error": f"{name} is already in this project."})
                    continue
                imported.append(self._add(project_id, p, imported_copy=False))
                existing.add(str(p))
            except (MediaError, ValueError) as e:
                errors.append({"file": name, "error": str(e)})
        return {"imported": imported, "errors": errors}

    def import_folder(self, project_id: str, folder: str) -> dict[str, Any]:
        d = ensure_within(folder, self.s.browse_roots + [self.s.library])
        if not d.is_dir():
            raise ValueError("That folder could not be found.")
        files = sorted(
            str(f) for f in d.iterdir()
            if f.is_file() and not f.name.startswith(".") and f.suffix.lower() in SUPPORTED_VIDEO_EXT
        )
        skipped = sorted(
            f.name for f in d.iterdir()
            if f.is_file() and not f.name.startswith(".") and f.suffix.lower() not in SUPPORTED_VIDEO_EXT
        )
        if not files:
            raise ValueError("No supported videos (MP4, MOV, MKV, WebM) were found in that folder.")
        result = self.import_paths(project_id, files)
        result["skipped"] = skipped
        return result

    def import_upload(self, project_id: str, filename: str, stream: BinaryIO) -> dict[str, Any]:
        """Drag-and-drop: the browser sends bytes, so we must store a copy."""
        name = safe_filename(filename, "video")
        if Path(name).suffix.lower() not in SUPPORTED_VIDEO_EXT | SUPPORTED_AUDIO_EXT:
            raise MediaError(f"{name} is not a supported file. Videos: MP4, MOV, MKV, WebM. Audio: MP3, WAV, M4A, AAC.")
        dest_dir = self.s.projects_dir / project_id / "imported"
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / name
        stem, ext, n = dest.stem, dest.suffix, 1
        while dest.exists():
            n += 1
            dest = dest_dir / f"{stem} ({n}){ext}"
        dest = ensure_writable(dest, self.writable_roots)
        tmp = dest.with_name(dest.name + ".part")
        try:
            with open(tmp, "wb") as fh:
                while chunk := stream.read(UPLOAD_CHUNK):
                    fh.write(chunk)
            os.replace(tmp, dest)
        finally:
            tmp.unlink(missing_ok=True)
        try:
            return self._add(project_id, dest, imported_copy=True)
        except Exception:
            dest.unlink(missing_ok=True)
            raise

    def _add(self, project_id: str, path: Path, imported_copy: bool) -> dict[str, Any]:
        if path.suffix.lower() in SUPPORTED_AUDIO_EXT:
            return self._add_audio(project_id, path, imported_copy)
        info, _raw = inspect(self.s.ffprobe, path)
        st = path.stat()
        mid = uuid.uuid4().hex[:12]
        self.db.execute(
            "INSERT INTO media (id, project_id, path, name, imported_copy, size, mtime, status, probe_json, duration, "
            "width, height, fps, has_audio, video_codec, needs_proxy, scene_no, created_at) "
            "VALUES (?,?,?,?,?,?,?,'processing',?,?,?,?,?,?,?,?,?,?)",
            (mid, project_id, str(path), path.name, int(imported_copy), st.st_size, st.st_mtime,
             json.dumps(info.to_dict()), info.duration, info.width, info.height, info.fps,
             int(info.has_audio), info.video_codec, int(info.needs_proxy), parse_scene(path.name).number, now_iso()),
        )
        self.jobs.submit("derive", lambda ctx, m=mid: self._derive(ctx, m), project_id=project_id,
                         media_id=mid, message=f"Preparing {path.name}")
        self.db.execute("UPDATE projects SET updated_at=? WHERE id=?", (now_iso(), project_id))
        return self._public(self.get_row(mid))

    def _add_audio(self, project_id: str, path: Path, imported_copy: bool) -> dict[str, Any]:
        info, _raw = inspect_audio(self.s.ffprobe, path)
        st = path.stat()
        mid = uuid.uuid4().hex[:12]
        self.db.execute(
            "INSERT INTO media (id, project_id, path, name, imported_copy, size, mtime, status, probe_json, duration, "
            "width, height, fps, has_audio, video_codec, needs_proxy, kind, created_at) "
            "VALUES (?,?,?,?,?,?,?,'ready',?,?,0,0,NULL,1,'',0,'audio',?)",
            (mid, project_id, str(path), path.name, int(imported_copy), st.st_size, st.st_mtime,
             json.dumps(info.to_dict()), info.duration, now_iso()),
        )
        self.db.execute("UPDATE projects SET updated_at=? WHERE id=?", (now_iso(), project_id))
        return self._public(self.get_row(mid))

    def _derive(self, ctx: JobContext, media_id: str) -> None:
        row = self.db.one("SELECT * FROM media WHERE id=?", (media_id,))
        if not row:
            return
        src = Path(row["path"])
        try:
            thumb = cache_file(self.s.cache_dir, src, row["size"], row["mtime"], "thumbs", ".jpg")
            if not thumb.exists():
                make_thumbnail(self.s.ffmpeg, src, thumb, row["duration"] or 0, self.s.tmp_dir)
            self.db.execute("UPDATE media SET thumb_path=? WHERE id=?", (str(thumb), media_id))
            ctx.progress(0.1, f"Thumbnail ready for {row['name']}")
            if row["needs_proxy"]:
                proxy = cache_file(self.s.cache_dir, src, row["size"], row["mtime"], "proxies", ".mp4")
                if not proxy.exists():
                    make_proxy(
                        self.s.ffmpeg, src, proxy, row["duration"] or 0, self.s.tmp_dir, self.encoders,
                        bool(row["has_audio"]),
                        on_progress=lambda f: ctx.progress(0.1 + 0.9 * f, f"Making preview copy of {row['name']}"),
                        cancel=ctx.cancel,
                    )
                self.db.execute("UPDATE media SET proxy_path=? WHERE id=?", (str(proxy), media_id))
            self.db.execute("UPDATE media SET status='ready', error=NULL WHERE id=?", (media_id,))
        except Exception as e:
            self.db.execute("UPDATE media SET status='error', error=? WHERE id=?",
                            (f"Preview could not be prepared: {e}", media_id))
            raise

    # ---- removal -------------------------------------------------------
    def remove(self, media_id: str) -> None:
        row = self.get_row(media_id)
        self.db.execute("DELETE FROM media WHERE id=?", (media_id,))
        if row["imported_copy"]:
            p = resolve(row["path"])
            if is_within(p, resolve(self.s.projects_dir / row["project_id"] / "imported")):
                ensure_writable(p, self.writable_roots).unlink(missing_ok=True)
        # Cached thumbnails/proxies stay: they're keyed by file and may be reused.

    def playback_path(self, media_id: str) -> Path:
        row = self.get_row(media_id)
        if row.get("kind") == "audio":
            return Path(row["path"])
        if row["needs_proxy"]:
            if row["proxy_path"] and Path(row["proxy_path"]).exists():
                return Path(row["proxy_path"])
            raise LookupError("The preview copy is still being prepared.")
        return Path(row["path"])

    def thumb_path(self, media_id: str) -> Path:
        row = self.get_row(media_id)
        if row["thumb_path"] and Path(row["thumb_path"]).exists():
            return Path(row["thumb_path"])
        raise LookupError("Thumbnail not ready yet.")

    def check_missing(self, project_id: str) -> None:
        """Flag media whose source file was moved or deleted outside the app."""
        for r in self.db.query("SELECT id, path, status FROM media WHERE project_id=?", (project_id,)):
            exists = Path(r["path"]).exists()
            if not exists and r["status"] != "missing":
                self.db.execute("UPDATE media SET status='missing', error=? WHERE id=?",
                                ("The original file was moved or deleted.", r["id"]))
            elif exists and r["status"] == "missing":
                self.db.execute("UPDATE media SET status='ready', error=NULL WHERE id=?", (r["id"],))
