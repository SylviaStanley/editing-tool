"""Final MP4 export (H.264 + AAC, no watermark).

* Quality presets are fixed x264 settings; resolution never upscales past the sources.
* When the timeline is one untouched H.264/AAC clip, the file is stream-copied (seconds, no quality loss).
* Output is written to a hidden ".part" file in the chosen folder, checked with ffprobe,
  then renamed. Existing files and source videos are never overwritten.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any

from clipship.config import Settings
from clipship.core.safepath import UnsafePathError, ensure_within, is_within, resolve, safe_filename
from clipship.core.timeline import TimelineError, normalise
from clipship.jobs.queue import JobContext
from clipship.media.ffmpeg import FFmpegError, run_ffmpeg, run_probe
from clipship.media.render_plan import RES_SHORT_SIDE, OutputSpec, estimate_size_bytes, output_size, plan_render
from clipship.store.db import now_iso

PRESETS: dict[str, dict[str, Any]] = {
    "low": {"label": "Low", "resolution": "720p", "crf": 26, "preset": "veryfast"},
    "medium": {"label": "Medium", "resolution": "1080p", "crf": 22, "preset": "medium"},
    "high": {"label": "High", "resolution": "1080p", "crf": 18, "preset": "slow"},
}
RESOLUTIONS = ("auto", "720p", "1080p", "1440p", "2160p", "source")


class ExportError(ValueError):
    pass


def video_args(quality: str) -> list[str]:
    p = PRESETS[quality]
    return ["-c:v", "libx264", "-preset", p["preset"], "-crf", str(p["crf"]), "-profile:v", "high"]


def default_name(project_name: str) -> str:
    """A file name from the project name: troublesome characters become spaces."""
    cleaned = "".join(" " if c in '<>:"/\\|?*' or ord(c) < 32 else c for c in project_name)
    return safe_filename(" ".join(cleaned.split()), "Clip & Ship export")


AUDIO_ARGS = ["-c:a", "aac", "-b:a", "192k"]


class ExportService:
    def __init__(self, settings: Settings, db, jobs, projects, editor):
        self.s, self.db, self.jobs, self.projects, self.editor = settings, db, jobs, projects, editor

    # ---- helpers -----------------------------------------------------------------------
    def _prepared(self, project_id: str) -> tuple[dict, dict, dict]:
        proj = self.projects.get(project_id)
        media = self.editor.media_map(project_id)
        t = normalise(proj["timeline"], media)
        t.pop("_total", None)
        if not t["tracks"]["video"]:
            raise ExportError("Add at least one clip to the timeline before exporting.")
        used = {c["mediaId"] for c in t["tracks"]["video"] if c["kind"] != "card"} | {a["mediaId"] for a in t["tracks"]["audio"]}
        missing = [media[m]["name"] if "name" in media[m] else Path(media[m]["path"]).name
                   for m in used if media.get(m, {}).get("status") in ("missing", "error")]
        if missing:
            raise ExportError(f"Some files are missing or unreadable: {', '.join(sorted(missing))}. Reconnect or remove them first.")
        return proj, t, media

    @staticmethod
    def _resolution(quality: str, resolution: str) -> str:
        if quality not in PRESETS:
            raise ExportError("Choose Low, Medium or High quality.")
        if resolution not in RESOLUTIONS:
            raise ExportError("Unsupported resolution.")
        return PRESETS[quality]["resolution"] if resolution == "auto" else resolution

    def _fast_path_source(self, t: dict, media: dict, width: int, height: int) -> str | None:
        """Path of the single source file when the export can be a straight stream copy."""
        clips = t["tracks"]["video"]
        if len(clips) != 1 or t["tracks"]["audio"] or t["tracks"]["text"]:
            return None
        c = clips[0]
        m = media.get(c["mediaId"])
        s = t["settings"]
        if c["kind"] != "video" or not m or s["aspect"] != "source" or s["normalizeLoudness"]:
            return None
        if c["in"] > 0.01 or abs(c["out"] - float(m["duration"] or 0)) > 0.05 or c["speed"] != 1 or c["rotate"] or c.get("crop"):
            return None
        col = c["color"]
        if any(abs(col.get(k, d) - d) > 1e-6 for k, d in (("brightness", 0), ("contrast", 1), ("saturation", 1), ("gamma", 1), ("temperature", 0))):
            return None
        a = c["audio"]
        if a.get("muted") or a.get("denoise") or a.get("fadeIn") or a.get("fadeOut") or abs(a.get("volume", 1) - 1) > 1e-6:
            return None
        if (m["width"], m["height"]) != (width, height):
            return None
        row = self.db.one("SELECT probe_json FROM media WHERE id=?", (m["id"],))
        info = json.loads(row["probe_json"]) if row and row["probe_json"] else {}
        if info.get("video_codec") != "h264" or info.get("pix_fmt") not in ("yuv420p", "yuvj420p") or info.get("rotation"):
            return None
        if info.get("has_audio") and info.get("audio_codec") != "aac":
            return None
        if Path(m["path"]).suffix.lower() not in (".mp4", ".mov", ".m4v"):
            return None
        return m["path"]

    def _writable_roots(self) -> list[Path]:
        return [self.s.library, *self.s.browse_roots]

    def _target(self, folder: str | None, filename: str, media: dict) -> Path:
        out_dir = resolve(folder) if folder else self.s.exports_dir
        try:
            out_dir = ensure_within(out_dir, self._writable_roots())
        except UnsafePathError as e:
            raise ExportError(str(e))
        if not out_dir.is_dir():
            raise ExportError("That folder doesn't exist.")
        if not os.access(out_dir, os.W_OK):
            raise ExportError("Clip & Ship can't write to that folder. Choose another one.")
        name = safe_filename(filename, "Clip & Ship export")
        if name.lower().endswith(".mp4"):
            name = name[:-4]
        name = name.strip() or "Clip & Ship export"
        sources = {resolve(m["path"]) for m in media.values()}
        candidate = out_dir / f"{name}.mp4"
        n = 2
        while candidate.exists() or candidate in sources:
            candidate = out_dir / f"{name} ({n}).mp4"
            n += 1
        return candidate

    # ---- public ------------------------------------------------------------------------
    def estimate(self, project_id: str, quality: str = "high", resolution: str = "auto") -> dict:
        proj, t, media = self._prepared(project_id)
        res = self._resolution(quality, resolution)
        w, h = output_size(t, media, res)
        duration = proj.get("duration") or self.editor.decorate(proj)["duration"]
        fast = self._fast_path_source(t, media, w, h)
        size = Path(fast).stat().st_size if fast else estimate_size_bytes(duration, w, h, quality)
        requested = RES_SHORT_SIDE.get(res)
        capped = bool(requested and min(w, h) < requested)
        options = {}
        for q in PRESETS:
            qw, qh = output_size(t, media, self._resolution(q, resolution))
            options[q] = {"width": qw, "height": qh, "bytes": estimate_size_bytes(duration, qw, qh, q)}
        return {"width": w, "height": h, "duration": duration, "bytes": size, "fastPath": bool(fast),
                "capped": capped, "requested": res, "options": options,
                "defaultName": default_name(proj["name"]),
                "defaultFolder": str(self.s.exports_dir)}

    def start(self, project_id: str, *, quality: str = "high", resolution: str = "auto",
              folder: str | None = None, filename: str | None = None) -> dict:
        proj, t, media = self._prepared(project_id)
        res = self._resolution(quality, resolution)
        w, h = output_size(t, media, res)
        target = self._target(folder, filename or default_name(proj["name"]), media)
        fast = self._fast_path_source(t, media, w, h)
        export_id = uuid.uuid4().hex[:12]
        part = target.with_name(f".{target.stem}.{export_id}.part.mp4")

        def job(ctx: JobContext) -> str:
            text_files: list[str] = []
            try:
                if fast:
                    expected = float(media[t["tracks"]["video"][0]["mediaId"]]["duration"])
                    args = ["-i", fast, "-map", "0:v:0", "-map", "0:a:0?", "-c", "copy",
                            "-map_metadata", "-1", "-movflags", "+faststart", str(part)]
                    run_ffmpeg(self.s.ffmpeg, args, duration=expected,
                               on_progress=lambda f: ctx.progress(f, "Exporting (fast copy)"), cancel=ctx.cancel)
                else:
                    spec = OutputSpec(resolution=res, video_args=video_args(quality), audio_args=AUDIO_ARGS)
                    plan = plan_render(t, media, part, spec, self.s.tmp_dir, zoom_supported=self.editor.zoom_supported)
                    expected = plan.duration
                    for f, content in plan.text_files.items():
                        Path(f).write_text(content, encoding="utf-8")
                        text_files.append(f)
                    run_ffmpeg(self.s.ffmpeg, [*plan.args[:-1], "-map_metadata", "-1", plan.args[-1]], duration=plan.duration,
                               on_progress=lambda f: ctx.progress(min(f, 0.99), "Exporting"), cancel=ctx.cancel)
                ctx.progress(0.995, "Checking the exported file")
                info = self._validate(part, expected)
                if target.exists():  # someone created it meanwhile: never overwrite
                    raise ExportError(f"{target.name} appeared while exporting. Export again to pick a new name.")
                os.replace(part, target)
                self.db.execute(
                    "INSERT INTO exports (id, project_id, path, preset, quality, width, height, duration, size_bytes, "
                    "fast_path, job_id, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (export_id, project_id, str(target), quality, quality, info["width"], info["height"],
                     info["duration"], target.stat().st_size, int(bool(fast)), ctx.id, now_iso()))
                return export_id
            finally:
                part.unlink(missing_ok=True)
                for f in text_files:
                    Path(f).unlink(missing_ok=True)

        job_id = self.jobs.submit("export", job, project_id=project_id, message="Exporting")
        return {"exportId": export_id, "jobId": job_id, "path": str(target), "fileName": target.name,
                "width": w, "height": h, "fastPath": bool(fast)}

    def _validate(self, path: Path, expected: float) -> dict:
        if not path.is_file() or path.stat().st_size == 0:
            raise ExportError("The export didn't produce a file.")
        try:
            data = run_probe(self.s.ffprobe, path)
        except FFmpegError as e:
            raise ExportError("The exported file couldn't be read back.") from e
        v = [s for s in data.get("streams", []) if s.get("codec_type") == "video"]
        if not v or v[0].get("codec_name") != "h264":
            raise ExportError("The exported file has no H.264 video stream.")
        dur = float(data.get("format", {}).get("duration") or 0)
        if abs(dur - expected) > max(0.5, expected * 0.02):
            raise ExportError(f"The exported video is {dur:.1f}s long but should be {expected:.1f}s.")
        return {"width": int(v[0]["width"]), "height": int(v[0]["height"]), "duration": round(dur, 3)}

    def list(self, project_id: str) -> list[dict]:
        rows = self.db.query("SELECT id, project_id, path, quality, width, height, duration, size_bytes, fast_path, created_at "
                             "FROM exports WHERE project_id=? ORDER BY created_at DESC", (project_id,))
        return [{**r, "fileName": Path(r["path"]).name, "folder": str(Path(r["path"]).parent),
                 "exists": Path(r["path"]).is_file(), "fast_path": bool(r["fast_path"])} for r in rows]

    def get(self, export_id: str) -> dict:
        r = self.db.one("SELECT id, project_id, path FROM exports WHERE id=?", (export_id,))
        if not r:
            raise ExportError("That export no longer exists.")
        return r

    def file_path(self, export_id: str) -> Path:
        p = Path(self.get(export_id)["path"])
        if not p.is_file():
            raise ExportError("The exported file was moved or deleted.")
        return p

    def reveal(self, export_id: str) -> None:
        """Show the file in Finder / Explorer / the file manager (argument lists, no shell)."""
        p = self.file_path(export_id)
        if sys.platform == "darwin":
            cmd = ["open", "-R", str(p)]
        elif os.name == "nt":
            cmd = ["explorer", f"/select,{p}"]
        else:
            cmd = ["xdg-open", str(p.parent)]
        try:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            raise ExportError("Couldn't open the folder on this computer.") from e
