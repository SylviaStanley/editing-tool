"""Editing service: applies timeline operations and renders previews."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

from clipship.config import Settings
from clipship.core.ops import apply_operation
from clipship.core.projects import ProjectService
from clipship.core.timeline import TimelineError, clip_starts, normalise
from clipship.media import analysis
from clipship.jobs.queue import JobContext, JobQueue
from clipship.media.ffmpeg import run_ffmpeg
from clipship.media.render_plan import DENOISE, OutputSpec, plan_render, transition_preview_timeline
from clipship.store.db import Database

PREVIEW_RES = "540p"


def preview_video_args(encoders: set[str]) -> list[str]:
    if sys.platform == "darwin" and "h264_videotoolbox" in encoders:
        return ["-c:v", "h264_videotoolbox", "-b:v", "2500k"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "27"]


class EditorService:
    def __init__(self, settings: Settings, db: Database, projects: ProjectService, jobs: JobQueue,
                 encoders: set[str], zoom_supported: bool):
        self.s = settings
        self.db = db
        self.projects = projects
        self.jobs = jobs
        self.encoders = encoders
        self.zoom_supported = zoom_supported

    def media_map(self, project_id: str) -> dict[str, dict]:
        rows = self.db.query(
            "SELECT id, path, kind, duration, width, height, fps, has_audio, status, mtime, size "
            "FROM media WHERE project_id=?", (project_id,))
        return {r["id"]: {**r, "has_audio": bool(r["has_audio"])} for r in rows}

    def apply(self, project_id: str, op: str, args: dict[str, Any]) -> dict:
        proj = self.projects.get(project_id)
        new, label = apply_operation(proj["timeline"], self.media_map(project_id), op, args)
        new.pop("_total", None)
        return self.decorate(self.projects.commit_timeline(project_id, new, label))

    def decorate(self, proj: dict) -> dict:
        """Attach derived values (total duration, clip starts) for the UI."""
        try:
            t = normalise(proj["timeline"], self.media_map(proj["id"]))
            proj["timeline"] = t
            proj["duration"] = t.pop("_total")
        except TimelineError:
            proj["duration"] = 0
        proj["zoom_supported"] = self.zoom_supported
        return proj

    # ---- rendered previews --------------------------------------------------------
    def _key(self, timeline: dict, media: dict, extra: str) -> str:
        used = {c["mediaId"] for c in timeline["tracks"]["video"] if c.get("mediaId")} | {a["mediaId"] for a in timeline["tracks"]["audio"]}
        stamp = {mid: (media[mid]["path"], media[mid]["size"], media[mid]["mtime"]) for mid in sorted(used)}
        blob = json.dumps({"t": timeline, "m": stamp, "x": extra}, sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()[:32]

    def preview_path(self, key: str) -> Path:
        if not key.isalnum():
            raise ValueError("Bad preview id")
        return self.s.cache_dir / "previews" / f"{key}.mp4"

    def render_preview(self, project_id: str, kind: str = "project", clip_id: str | None = None) -> dict:
        proj = self.projects.get(project_id)
        media = self.media_map(project_id)
        t = normalise(proj["timeline"], media)
        t.pop("_total", None)
        if kind == "transition":
            idx = next((i for i, c in enumerate(t["tracks"]["video"]) if c["id"] == clip_id), -1)
            t = transition_preview_timeline(t, idx)
        missing = [m for m in media.values() if m["status"] == "missing"
                   and any(c["mediaId"] == m["id"] for c in t["tracks"]["video"])]
        if missing:
            raise TimelineError("Some clips are missing their original file. Reconnect or remove them first.")
        key = self._key(t, media, f"{kind}|{PREVIEW_RES}|v2")
        out = self.preview_path(key)
        if out.exists():
            return {"previewId": key, "jobId": None, "ready": True}
        out.parent.mkdir(parents=True, exist_ok=True)
        spec = OutputSpec(resolution=PREVIEW_RES, video_args=preview_video_args(self.encoders),
                          audio_args=["-c:a", "aac", "-b:a", "128k"], preview=True)

        def job(ctx: JobContext) -> str:
            tmp = self.s.tmp_dir / f"{key}.{os.getpid()}.part.mp4"
            plan = plan_render(t, media, tmp, spec, self.s.tmp_dir, zoom_supported=self.zoom_supported)
            for f, content in plan.text_files.items():
                Path(f).write_text(content, encoding="utf-8")
            try:
                run_ffmpeg(self.s.ffmpeg, plan.args, duration=plan.duration,
                           on_progress=lambda f: ctx.progress(f, "Rendering preview"), cancel=ctx.cancel)
                os.replace(tmp, out)
            finally:
                tmp.unlink(missing_ok=True)
                for f in plan.text_files:
                    Path(f).unlink(missing_ok=True)
            return key

        job_id = self.jobs.submit("preview", job, project_id=project_id,
                                  message="Rendering transition preview" if kind == "transition" else "Rendering preview")
        return {"previewId": key, "jobId": job_id, "ready": False}

    # ---- deterministic analysis (no AI) ----------------------------------------------
    def _clips_with_media(self, project_id: str):
        proj = self.projects.get(project_id)
        media = self.media_map(project_id)
        t = normalise(proj["timeline"], media)
        return t, media

    def volume_match(self, project_id: str) -> dict:
        """Even out loudness between clips by setting each clip's volume (undoable)."""
        t, media = self._clips_with_media(project_id)
        clips = [c for c in t["tracks"]["video"] if c["kind"] == "video" and media[c["mediaId"]]["has_audio"]]
        if not clips:
            raise TimelineError("None of the clips have sound to match.")
        levels = analysis.parallel(lambda c: analysis.loudness(self.s.ffmpeg, media[c["mediaId"]]["path"],
                                                               c["in"], c["out"] - c["in"]), clips)
        measured = [lv for lv in levels if lv is not None]
        if not measured:
            raise TimelineError("The clips are silent, so there's nothing to match.")
        target = sorted(measured)[len(measured) // 2]  # median clip loudness
        changes = {}
        for c, lv in zip(clips, levels):
            if lv is None:
                continue
            gain = 10 ** ((target - lv) / 20)
            changes[c["id"]] = {"audio": {"volume": round(max(0.25, min(4.0, gain)), 3)}}
        return self.apply(project_id, "set_clip_props_many", {"changes": changes, "label": "Match volume across clips"})

    def color_match(self, project_id: str, reference_clip: str | None = None) -> dict:
        """Match brightness/contrast/saturation/warmth of every clip to a reference clip."""
        t, media = self._clips_with_media(project_id)
        clips = [c for c in t["tracks"]["video"] if c["kind"] == "video"]
        if len(clips) < 2:
            raise TimelineError("Colour matching needs at least two clips.")
        ref = next((c for c in clips if c["id"] == reference_clip), clips[0])
        stats = analysis.parallel(lambda c: analysis.color_stats(self.s.ffmpeg, media[c["mediaId"]]["path"],
                                                                 c["in"], c["out"] - c["in"]), clips)
        ref_stats = stats[clips.index(ref)]
        if ref_stats is None:
            raise TimelineError("Couldn't read colours from the reference clip.")
        changes = {}
        for c, st in zip(clips, stats):
            if c["id"] == ref["id"] or st is None:
                continue
            changes[c["id"]] = {"color": analysis.match_color(ref_stats, st)}
        return self.apply(project_id, "set_clip_props_many", {"changes": changes, "label": "Match colours to first clip"})

    def silence_report(self, project_id: str) -> list[dict]:
        """Silent stretches, in timeline seconds. Only shown to the user; never removed automatically."""
        t, media = self._clips_with_media(project_id)
        starts = clip_starts(t)
        todo = [(i, c) for i, c in enumerate(t["tracks"]["video"])
                if c["kind"] == "video" and media[c["mediaId"]]["has_audio"] and not c["audio"]["muted"]]
        res = analysis.parallel(lambda ic: analysis.silences(self.s.ffmpeg, media[ic[1]["mediaId"]]["path"],
                                                             ic[1]["in"], ic[1]["out"] - ic[1]["in"]), todo)
        out = []
        for (i, c), ranges in zip(todo, res):
            for a, b in ranges:
                out.append({"clipId": c["id"], "clipIndex": i, "start": round(starts[i] + a / c["speed"], 2),
                            "end": round(starts[i] + b / c["speed"], 2)})
        return out

    def audio_compare(self, project_id: str, clip_id: str, level: str | None, seconds: float = 12.0) -> dict:
        """Render a short audio snippet of a clip with the given noise reduction (None = original)."""
        t, media = self._clips_with_media(project_id)
        c = next((x for x in t["tracks"]["video"] if x["id"] == clip_id), None)
        if c is None or c["kind"] != "video" or not media[c["mediaId"]]["has_audio"]:
            raise TimelineError("Pick a clip that has sound.")
        m = media[c["mediaId"]]
        dur = min(seconds, c["out"] - c["in"])
        key = hashlib.sha256(f"{m['path']}|{m['mtime']}|{c['in']}|{dur}|{level}".encode()).hexdigest()[:32]
        out = self.preview_path(key).with_suffix(".m4a")
        if not out.exists():
            out.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.s.tmp_dir / f"{key}.part.m4a"
            af = DENOISE[level] if level else "anull"
            run_ffmpeg(self.s.ffmpeg, ["-ss", f"{c['in']:.3f}", "-t", f"{dur:.3f}", "-i", m["path"], "-vn",
                                       "-af", af, "-c:a", "aac", "-b:a", "160k", str(tmp)], timeout=120)
            os.replace(tmp, out)
        return {"audioId": key, "level": level, "seconds": dur}

    def audio_path(self, key: str) -> Path:
        return self.preview_path(key).with_suffix(".m4a")
