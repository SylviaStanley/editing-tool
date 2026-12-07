from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from clipship.api.deps import AppContext, ctx
from clipship.core.projects import NotFound
from clipship.core.safepath import UnsafePathError
from clipship.media.probe import MediaError

router = APIRouter(tags=["media"])

_MIME = {".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm", ".mkv": "video/x-matroska",
         ".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4a": "audio/mp4", ".aac": "audio/aac"}


class PathsIn(BaseModel):
    paths: list[str] = Field(min_length=1, max_length=500)


class FolderIn(BaseModel):
    folder: str


def _project(c: AppContext, project_id: str) -> None:
    try:
        c.projects.get(project_id)
    except NotFound as e:
        raise HTTPException(404, str(e))


@router.get("/api/projects/{project_id}/media")
def list_media(project_id: str, c: AppContext = Depends(ctx)) -> list[dict]:
    _project(c, project_id)
    return c.media.list(project_id)


@router.post("/api/projects/{project_id}/media/import")
def import_paths(project_id: str, body: PathsIn, c: AppContext = Depends(ctx)) -> dict:
    _project(c, project_id)
    return c.media.import_paths(project_id, body.paths)


@router.post("/api/projects/{project_id}/media/import-folder")
def import_folder(project_id: str, body: FolderIn, c: AppContext = Depends(ctx)) -> dict:
    _project(c, project_id)
    try:
        return c.media.import_folder(project_id, body.folder)
    except UnsafePathError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.post("/api/projects/{project_id}/media/upload")
def upload(project_id: str, file: UploadFile, c: AppContext = Depends(ctx)) -> dict:
    _project(c, project_id)
    try:
        return c.media.import_upload(project_id, file.filename or "video", file.file)
    except (MediaError, ValueError) as e:
        raise HTTPException(422, str(e))


@router.delete("/api/media/{media_id}", status_code=204)
def remove(media_id: str, c: AppContext = Depends(ctx)) -> None:
    try:
        row = c.media.get_row(media_id)
        proj = c.projects.get(row["project_id"])
        t = proj["timeline"]
        if any(x.get("mediaId") == media_id for x in t["tracks"]["video"] + t["tracks"]["audio"]):
            c.editor.apply(row["project_id"], "purge_media", {"mediaId": media_id})
        c.media.remove(media_id)
    except LookupError as e:
        raise HTTPException(404, str(e))


@router.delete("/api/projects/{project_id}/media")
def remove_all(project_id: str, c: AppContext = Depends(ctx)) -> dict:
    """Remove every file from the project. Originals are never deleted (only drag-drop copies)."""
    try:
        c.projects.get(project_id)
    except Exception as e:
        raise HTTPException(404, str(e))
    c.jobs.cancel_for_project(project_id)
    rows = c.db.query("SELECT id FROM media WHERE project_id=?", (project_id,))
    c.editor.apply(project_id, "purge_all_media", {})
    for r in rows:
        c.media.remove(r["id"])
    return {"removed": len(rows)}


@router.get("/api/media/{media_id}/thumb")
def thumb(media_id: str, c: AppContext = Depends(ctx)) -> FileResponse:
    try:
        p = c.media.thumb_path(media_id)
    except LookupError as e:
        raise HTTPException(404, str(e))
    return FileResponse(p, media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})


@router.get("/api/media/{media_id}/play")
def play(media_id: str, c: AppContext = Depends(ctx)) -> FileResponse:
    """Streams the source (or its preview copy) with HTTP Range support for seeking."""
    try:
        p = c.media.playback_path(media_id)
    except LookupError as e:
        raise HTTPException(409 if "prepared" in str(e) else 404, str(e))
    if not p.exists():
        raise HTTPException(404, "The original file was moved or deleted.")
    return FileResponse(p, media_type=_MIME.get(p.suffix.lower(), "application/octet-stream"))
