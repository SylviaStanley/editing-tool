"""Auto Edit: arrange Scene-numbered clips into an editable timeline. Never exports or publishes."""
from __future__ import annotations

from typing import Any

from clipship.core.editor import EditorService
from clipship.core.projects import ProjectService
from clipship.core.scenes import SceneItem, parse_scene, validate
from clipship.core.timeline import TimelineError, new_clip


class AutoEditService:
    def __init__(self, projects: ProjectService, editor: EditorService):
        self.projects = projects
        self.editor = editor

    def scan(self, project_id: str) -> dict[str, Any]:
        proj = self.projects.get(project_id)
        overrides = proj["timeline"].get("sceneOverrides", {})
        rows = self.editor.db.query(
            "SELECT id, name, status, duration FROM media WHERE project_id=? AND kind='video' ORDER BY name", (project_id,))
        items = []
        for r in rows:
            p = parse_scene(r["name"])
            items.append(SceneItem(r["id"], r["name"], p.number, overrides.get(r["id"]), p.problem))
        v = validate(items)
        unusable = [r["name"] for r in rows if r["status"] in ("error", "missing")]
        errors = v.errors + [f"{n} is missing or damaged. Remove it or reconnect the file." for n in unusable]
        by_scene = sorted(items, key=lambda i: (i.scene is None, i.scene or 0, i.name))
        return {
            "ok": v.ok and not unusable,
            "errors": errors,
            "order": v.order,
            "items": [{"mediaId": i.media_id, "name": i.name, "detected": i.detected, "override": i.override,
                       "scene": i.scene, "problem": i.problem} for i in by_scene],
        }

    def build(self, project_id: str, transition: dict | None, enhancements: dict[str, Any]) -> dict:
        scan = self.scan(project_id)
        if not scan["ok"]:
            raise TimelineError("Fix the scene numbering first: " + " ".join(scan["errors"][:3]))
        media = self.editor.media_map(project_id)
        clips = [new_clip(mid, 0.0, float(media[mid]["duration"])) for mid in scan["order"]]
        self.editor.apply(project_id, "replace_video_track", {"clips": clips, "label": "Auto Edit: arrange scenes"})
        if transition and transition.get("type") not in (None, "none"):
            self.editor.apply(project_id, "set_all_transitions", {"transition": transition})
        if enhancements.get("denoise"):
            self.editor.apply(project_id, "set_all_clip_audio", {"props": {"denoise": enhancements["denoise"]}})
        settings = {}
        if enhancements.get("normalizeLoudness"):
            settings["normalizeLoudness"] = True
        if enhancements.get("aspect"):
            settings["aspect"] = enhancements["aspect"]
            settings["aspectMethod"] = enhancements.get("aspectMethod", "fit_blur")
        if settings:
            self.editor.apply(project_id, "set_settings", {"settings": settings})
        if enhancements.get("colorMatch"):
            self.editor.color_match(project_id)
        if enhancements.get("volumeMatch"):
            self.editor.volume_match(project_id)
        return self.editor.decorate(self.projects.get(project_id))
