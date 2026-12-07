"""Project management: create, rename, open, save checkpoints, duplicate, delete.

Every change to a project's timeline is stored as a new revision (autosave). "Save"
marks the current revision as the checkpoint that "Restore last saved" returns to.
"""
from __future__ import annotations

import json
import os
import shutil
import uuid
from pathlib import Path
from typing import Any

from clipship.core.safepath import ensure_writable, is_within, resolve
from clipship.core.timeline import empty_timeline, validate_timeline
from clipship.store.db import Database, now_iso

MAX_NAME = 120
HISTORY_LIMIT = 200


class NotFound(LookupError):
    pass


def _clean_name(name: str) -> str:
    name = " ".join((name or "").split())
    if not name:
        raise ValueError("Project name can't be empty.")
    if len(name) > MAX_NAME:
        raise ValueError(f"Project name must be {MAX_NAME} characters or fewer.")
    return name


class ProjectService:
    def __init__(self, db: Database, projects_dir: Path):
        self.db = db
        self.projects_dir = projects_dir

    def project_dir(self, project_id: str) -> Path:
        return self.projects_dir / project_id

    # ---- queries -------------------------------------------------------
    def list(self) -> list[dict[str, Any]]:
        return self.db.query(
            "SELECT p.*, (SELECT COUNT(*) FROM media m WHERE m.project_id=p.id) AS media_count, "
            "(SELECT thumb_path IS NOT NULL FROM media m WHERE m.project_id=p.id AND m.thumb_path IS NOT NULL "
            " ORDER BY created_at LIMIT 1) AS has_thumb, "
            "(SELECT id FROM media m WHERE m.project_id=p.id AND m.thumb_path IS NOT NULL "
            " ORDER BY created_at LIMIT 1) AS cover_media_id "
            "FROM projects p ORDER BY p.updated_at DESC"
        )

    def get(self, project_id: str) -> dict[str, Any]:
        row = self.db.one("SELECT * FROM projects WHERE id=?", (project_id,))
        if not row:
            raise NotFound("Project not found.")
        rev = self.db.one(
            "SELECT timeline_json FROM revisions WHERE project_id=? AND rev=?", (project_id, row["current_rev"])
        )
        row["timeline"] = json.loads(rev["timeline_json"]) if rev else empty_timeline()
        row["dirty"] = row["current_rev"] != row["saved_rev"]
        row["can_undo"] = bool(self.db.one(
            "SELECT 1 FROM revisions WHERE project_id=? AND rev<?", (project_id, row["current_rev"])))
        row["can_redo"] = bool(self.db.one(
            "SELECT 1 FROM revisions WHERE project_id=? AND rev>?", (project_id, row["current_rev"])))
        return row

    # ---- commands ------------------------------------------------------
    def create(self, name: str) -> dict[str, Any]:
        name = _clean_name(name)
        pid = uuid.uuid4().hex[:12]
        ts = now_iso()
        with self.db.tx() as c:
            c.execute(
                "INSERT INTO projects (id, name, created_at, updated_at, current_rev, saved_rev) VALUES (?,?,?,?,0,0)",
                (pid, name, ts, ts),
            )
            c.execute(
                "INSERT INTO revisions VALUES (?,?,?,?,?)",
                (pid, 0, json.dumps(empty_timeline()), "Create project", ts),
            )
        (self.project_dir(pid) / "imported").mkdir(parents=True, exist_ok=True)
        return self.get(pid)

    def rename(self, project_id: str, name: str) -> dict[str, Any]:
        name = _clean_name(name)
        self.get(project_id)
        self.db.execute("UPDATE projects SET name=?, updated_at=? WHERE id=?", (name, now_iso(), project_id))
        return self.get(project_id)

    def commit_timeline(self, project_id: str, timeline: dict, label: str) -> dict[str, Any]:
        """Autosave: store a new revision and drop any redo branch."""
        validate_timeline(timeline)
        proj = self.get(project_id)
        new_rev = proj["current_rev"] + 1
        with self.db.tx() as c:
            c.execute("DELETE FROM revisions WHERE project_id=? AND rev>=?", (project_id, new_rev))
            c.execute(
                "INSERT INTO revisions VALUES (?,?,?,?,?)",
                (project_id, new_rev, json.dumps(timeline), label[:80], now_iso()),
            )
            # Keep the history bounded, but never delete the saved checkpoint.
            c.execute(
                "DELETE FROM revisions WHERE project_id=? AND rev<=? AND rev<>?",
                (project_id, new_rev - HISTORY_LIMIT, proj["saved_rev"]),
            )
            c.execute(
                "UPDATE projects SET current_rev=?, updated_at=? WHERE id=?", (new_rev, now_iso(), project_id)
            )
        return self.get(project_id)

    def save(self, project_id: str) -> dict[str, Any]:
        proj = self.get(project_id)
        self.db.execute(
            "UPDATE projects SET saved_rev=?, updated_at=? WHERE id=?", (proj["current_rev"], now_iso(), project_id)
        )
        return self.get(project_id)

    def restore_saved(self, project_id: str) -> dict[str, Any]:
        """Jump back to the last saved checkpoint as a new (undoable) revision."""
        proj = self.get(project_id)
        rev = self.db.one(
            "SELECT timeline_json FROM revisions WHERE project_id=? AND rev=?", (project_id, proj["saved_rev"])
        )
        if not rev:
            raise NotFound("No saved state found.")
        self.commit_timeline(project_id, json.loads(rev["timeline_json"]), "Restore last saved")
        return self.save(project_id)

    def duplicate(self, project_id: str, writable_roots: list[Path]) -> dict[str, Any]:
        src = self.get(project_id)
        new = self.create(f"{src['name']} (copy)"[:MAX_NAME])
        new_dir = self.project_dir(new["id"]) / "imported"
        id_map: dict[str, str] = {}
        media = self.db.query("SELECT * FROM media WHERE project_id=?", (project_id,))
        with self.db.tx() as c:
            for m in media:
                mid = uuid.uuid4().hex[:12]
                id_map[m["id"]] = mid
                path = m["path"]
                if m["imported_copy"]:
                    # Hard-link drag-dropped copies so the duplicate doesn't use extra disk space.
                    srcp = Path(path)
                    dst = ensure_writable(new_dir / srcp.name, writable_roots)
                    try:
                        os.link(srcp, dst)
                    except OSError:
                        shutil.copy2(srcp, dst)
                    path = str(dst)
                row = dict(m, id=mid, project_id=new["id"], path=path, created_at=now_iso())
                cols = ",".join(row.keys())
                c.execute(f"INSERT INTO media ({cols}) VALUES ({','.join('?' * len(row))})", tuple(row.values()))
        # Re-point timeline media references to the duplicated media ids.
        tl_text = json.dumps(src["timeline"])
        for old, new_id in id_map.items():
            tl_text = tl_text.replace(f'"{old}"', f'"{new_id}"')
        self.commit_timeline(new["id"], json.loads(tl_text), "Duplicate project")
        return self.save(new["id"])

    def delete(self, project_id: str, writable_roots: list[Path]) -> None:
        self.get(project_id)
        with self.db.tx() as c:
            c.execute("DELETE FROM projects WHERE id=?", (project_id,))
        # Only the project's own folder inside the library is removed. Source media is never touched.
        pdir = resolve(self.project_dir(project_id))
        if pdir.exists() and is_within(pdir, resolve(self.projects_dir)):
            ensure_writable(pdir, writable_roots)
            shutil.rmtree(pdir, ignore_errors=True)

    def undo(self, project_id: str) -> dict[str, Any]:
        return self._step(project_id, -1)

    def redo(self, project_id: str) -> dict[str, Any]:
        return self._step(project_id, +1)

    def _step(self, project_id: str, direction: int) -> dict[str, Any]:
        proj = self.get(project_id)
        cmp, order = ("<", "DESC") if direction < 0 else (">", "ASC")
        row = self.db.one(
            f"SELECT rev FROM revisions WHERE project_id=? AND rev{cmp}? ORDER BY rev {order} LIMIT 1",
            (project_id, proj["current_rev"]),
        )
        if not row:
            return proj
        self.db.execute(
            "UPDATE projects SET current_rev=?, updated_at=? WHERE id=?", (row["rev"], now_iso(), project_id)
        )
        return self.get(project_id)
