from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from clipship.api.deps import AppContext, ctx

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

_FIELDS = "id, project_id, media_id, type, status, progress, message, error, created_at, started_at, finished_at"


@router.get("")
def list_jobs(project_id: str | None = None, active: bool = False, c: AppContext = Depends(ctx)) -> list[dict]:
    sql = f"SELECT {_FIELDS} FROM jobs WHERE 1=1"
    params: list = []
    if project_id:
        sql += " AND project_id=?"
        params.append(project_id)
    if active:
        sql += " AND status IN ('queued','running')"
    return c.db.query(sql + " ORDER BY created_at DESC LIMIT 200", tuple(params))


@router.post("/{job_id}/cancel")
def cancel(job_id: str, c: AppContext = Depends(ctx)) -> dict:
    if not c.jobs.cancel(job_id):
        raise HTTPException(404, "That job is not running.")
    return {"ok": True}


@router.get("/events")
async def events(request: Request, project_id: str | None = None, c: AppContext = Depends(ctx)):
    """Server-Sent Events: pushes job changes so the UI can show live progress."""
    async def gen():
        seen: dict[str, tuple] = {}
        yield "retry: 2000\n\n"
        while not await request.is_disconnected():
            sql = f"SELECT {_FIELDS} FROM jobs WHERE (status IN ('queued','running') OR finished_at >= strftime('%Y-%m-%dT%H:%M:%S', 'now', '-30 seconds'))"
            params: tuple = ()
            if project_id:
                sql += " AND project_id=?"
                params = (project_id,)
            rows = await asyncio.to_thread(c.db.query, sql, params)
            for r in rows:
                sig = (r["status"], r["progress"], r["message"])
                if seen.get(r["id"]) != sig:
                    seen[r["id"]] = sig
                    yield f"event: job\ndata: {json.dumps(r)}\n\n"
            yield ": keepalive\n\n"
            await asyncio.sleep(0.5)
    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.get("/{job_id}")
def get_job(job_id: str, c: AppContext = Depends(ctx)) -> dict:
    row = c.db.one(f"SELECT {_FIELDS} FROM jobs WHERE id=?", (job_id,))
    if not row:
        raise HTTPException(404, "Unknown job.")
    return row
