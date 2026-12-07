from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from clipship.api.deps import AppContext, ctx
from clipship.core.projects import NotFound
from clipship.core.timeline import TimelineError

router = APIRouter(tags=["auto edit & analysis"])


class SceneIn(BaseModel):
    mediaId: str
    scene: int | None = Field(default=None, ge=1, le=100000)


class BuildIn(BaseModel):
    transition: dict[str, Any] | None = None
    enhancements: dict[str, Any] = Field(default_factory=dict)


class ColorMatchIn(BaseModel):
    referenceClip: str | None = None


def _guard(fn):
    try:
        return fn()
    except NotFound as e:
        raise HTTPException(404, str(e))
    except (TimelineError, ValueError) as e:
        raise HTTPException(422, str(e))


@router.get("/api/projects/{project_id}/autoedit/scan")
def scan(project_id: str, c: AppContext = Depends(ctx)) -> dict:
    return _guard(lambda: c.autoedit.scan(project_id))


@router.post("/api/projects/{project_id}/autoedit/scene")
def set_scene(project_id: str, body: SceneIn, c: AppContext = Depends(ctx)) -> dict:
    def go():
        c.editor.apply(project_id, "set_scene", {"mediaId": body.mediaId, "scene": body.scene})
        return c.autoedit.scan(project_id)
    return _guard(go)


@router.post("/api/projects/{project_id}/autoedit/build")
def build(project_id: str, body: BuildIn, c: AppContext = Depends(ctx)) -> dict:
    return _guard(lambda: c.autoedit.build(project_id, body.transition, body.enhancements))


@router.post("/api/projects/{project_id}/analysis/volume-match")
def volume_match(project_id: str, c: AppContext = Depends(ctx)) -> dict:
    return _guard(lambda: c.editor.volume_match(project_id))


@router.post("/api/projects/{project_id}/analysis/color-match")
def color_match(project_id: str, body: ColorMatchIn, c: AppContext = Depends(ctx)) -> dict:
    return _guard(lambda: c.editor.color_match(project_id, body.referenceClip))


@router.get("/api/projects/{project_id}/analysis/silence")
def silence(project_id: str, c: AppContext = Depends(ctx)) -> list[dict]:
    return _guard(lambda: c.editor.silence_report(project_id))


class SrtIn(BaseModel):
    content: str = Field(max_length=2_000_000)


@router.post("/api/projects/{project_id}/subtitles/srt")
def import_srt(project_id: str, body: SrtIn, c: AppContext = Depends(ctx)) -> dict:
    from clipship.core.srt import parse_srt
    return _guard(lambda: c.editor.apply(project_id, "set_subtitles", {"items": parse_srt(body.content)}))


@router.get("/api/projects/{project_id}/subtitles/srt")
def export_srt(project_id: str, c: AppContext = Depends(ctx)):
    from fastapi.responses import PlainTextResponse
    from clipship.core.srt import write_srt
    p = _guard(lambda: c.projects.get(project_id))
    subs = [x for x in p["timeline"]["tracks"]["text"] if x["kind"] == "subtitle"]
    return PlainTextResponse(write_srt(subs), headers={"Content-Disposition": 'attachment; filename="subtitles.srt"'})


class AudioCompareIn(BaseModel):
    clipId: str
    denoise: Literal["light", "medium", "strong"] | None = None


@router.post("/api/projects/{project_id}/audio-compare")
def audio_compare(project_id: str, body: AudioCompareIn, c: AppContext = Depends(ctx)) -> dict:
    """Short before/after audio snippets for noise reduction comparison."""
    return _guard(lambda: c.editor.audio_compare(project_id, body.clipId, body.denoise))
