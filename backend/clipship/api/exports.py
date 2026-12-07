from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from clipship.api.deps import AppContext, ctx
from clipship.core.exporter import PRESETS, ExportError
from clipship.core.projects import NotFound
from clipship.core.timeline import TimelineError
from clipship.media.render_plan import PlanError

router = APIRouter(tags=["export"])

Quality = Literal["low", "medium", "high"]
Resolution = Literal["auto", "720p", "1080p", "1440p", "2160p", "source"]


class ExportIn(BaseModel):
    quality: Quality = "high"
    resolution: Resolution = "auto"
    folder: str | None = Field(default=None, max_length=4096)
    filename: str | None = Field(default=None, max_length=255)


def _guard(fn):
    try:
        return fn()
    except NotFound as e:
        raise HTTPException(404, str(e))
    except (ExportError, TimelineError, PlanError) as e:
        raise HTTPException(422, str(e))


@router.get("/api/export/presets")
def presets() -> dict:
    return PRESETS


@router.get("/api/projects/{project_id}/export/estimate")
def estimate(project_id: str, quality: Quality = "high", resolution: Resolution = "auto", c: AppContext = Depends(ctx)) -> dict:
    return _guard(lambda: c.exports.estimate(project_id, quality, resolution))


@router.post("/api/projects/{project_id}/export")
def start(project_id: str, body: ExportIn, c: AppContext = Depends(ctx)) -> dict:
    return _guard(lambda: c.exports.start(project_id, quality=body.quality, resolution=body.resolution,
                                          folder=body.folder, filename=body.filename))


@router.get("/api/projects/{project_id}/exports")
def list_exports(project_id: str, c: AppContext = Depends(ctx)) -> list[dict]:
    return c.exports.list(project_id)


@router.post("/api/exports/{export_id}/reveal")
def reveal(export_id: str, c: AppContext = Depends(ctx)) -> dict:
    _guard(lambda: c.exports.reveal(export_id))
    return {"ok": True}


@router.get("/api/exports/{export_id}/play")
def play(export_id: str, c: AppContext = Depends(ctx)):
    p = _guard(lambda: c.exports.file_path(export_id))
    return FileResponse(p, media_type="video/mp4")
