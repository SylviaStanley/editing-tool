from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from clipship.api.deps import AppContext, ctx
from clipship.core.projects import NotFound

router = APIRouter(prefix="/api/projects", tags=["projects"])


class NameIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class TimelineIn(BaseModel):
    timeline: dict[str, Any]
    label: str = "Edit"


def _wrap(fn):
    try:
        return fn()
    except NotFound as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.get("")
def list_projects(c: AppContext = Depends(ctx)) -> list[dict]:
    return c.projects.list()


@router.post("", status_code=201)
def create_project(body: NameIn, c: AppContext = Depends(ctx)) -> dict:
    return _wrap(lambda: c.editor.decorate(c.projects.create(body.name)))


@router.get("/{project_id}")
def get_project(project_id: str, c: AppContext = Depends(ctx)) -> dict:
    def go():
        c.media.check_missing(project_id)
        return c.editor.decorate(c.projects.get(project_id))
    return _wrap(go)


@router.patch("/{project_id}")
def rename_project(project_id: str, body: NameIn, c: AppContext = Depends(ctx)) -> dict:
    return _wrap(lambda: c.editor.decorate(c.projects.rename(project_id, body.name)))


@router.put("/{project_id}/timeline")
def put_timeline(project_id: str, body: TimelineIn, c: AppContext = Depends(ctx)) -> dict:
    return _wrap(lambda: c.editor.decorate(c.projects.commit_timeline(project_id, body.timeline, body.label)))


@router.post("/{project_id}/save")
def save_project(project_id: str, c: AppContext = Depends(ctx)) -> dict:
    return _wrap(lambda: c.editor.decorate(c.projects.save(project_id)))


@router.post("/{project_id}/restore")
def restore_project(project_id: str, c: AppContext = Depends(ctx)) -> dict:
    return _wrap(lambda: c.editor.decorate(c.projects.restore_saved(project_id)))


@router.post("/{project_id}/undo")
def undo(project_id: str, c: AppContext = Depends(ctx)) -> dict:
    return _wrap(lambda: c.editor.decorate(c.projects.undo(project_id)))


@router.post("/{project_id}/redo")
def redo(project_id: str, c: AppContext = Depends(ctx)) -> dict:
    return _wrap(lambda: c.editor.decorate(c.projects.redo(project_id)))


@router.post("/{project_id}/duplicate", status_code=201)
def duplicate(project_id: str, c: AppContext = Depends(ctx)) -> dict:
    return _wrap(lambda: c.editor.decorate(c.projects.duplicate(project_id, c.media.writable_roots)))


@router.delete("/{project_id}", status_code=204)
def delete(project_id: str, c: AppContext = Depends(ctx)) -> None:
    def go():
        c.jobs.cancel_for_project(project_id)
        c.projects.delete(project_id, c.media.writable_roots)
    _wrap(go)
