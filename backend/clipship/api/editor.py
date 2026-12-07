from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from clipship.api.deps import AppContext, ctx
from clipship.core.ops import available_ops
from clipship.core.projects import NotFound
from clipship.core.timeline import TimelineError
from clipship.media.render_plan import PlanError

router = APIRouter(tags=["editing"])


class OpIn(BaseModel):
    op: str = Field(min_length=1, max_length=40)
    args: dict[str, Any] = Field(default_factory=dict)


class PreviewIn(BaseModel):
    kind: Literal["project", "transition"] = "project"
    clipId: str | None = None


@router.get("/api/ops")
def ops() -> list[str]:
    return available_ops()


@router.post("/api/projects/{project_id}/ops")
def apply_op(project_id: str, body: OpIn, c: AppContext = Depends(ctx)) -> dict:
    try:
        return c.editor.apply(project_id, body.op, body.args)
    except NotFound as e:
        raise HTTPException(404, str(e))
    except (TimelineError, PlanError, ValueError, TypeError, KeyError) as e:
        raise HTTPException(422, str(e) or "That edit isn't possible.")


@router.post("/api/projects/{project_id}/preview")
def render_preview(project_id: str, body: PreviewIn, c: AppContext = Depends(ctx)) -> dict:
    try:
        return c.editor.render_preview(project_id, body.kind, body.clipId)
    except NotFound as e:
        raise HTTPException(404, str(e))
    except (TimelineError, PlanError) as e:
        raise HTTPException(422, str(e))


@router.get("/api/previews/{preview_id}/play")
def play_preview(preview_id: str, c: AppContext = Depends(ctx)) -> FileResponse:
    try:
        p = c.editor.preview_path(preview_id)
    except ValueError:
        raise HTTPException(404, "Preview not found")
    if not p.exists():
        raise HTTPException(404, "Preview not ready")
    return FileResponse(p, media_type="video/mp4")


@router.get("/api/audio-previews/{audio_id}/play")
def play_audio_preview(audio_id: str, c: AppContext = Depends(ctx)) -> FileResponse:
    try:
        p = c.editor.audio_path(audio_id)
    except ValueError:
        raise HTTPException(404, "Not found")
    if not p.exists():
        raise HTTPException(404, "Not ready")
    return FileResponse(p, media_type="audio/mp4")
