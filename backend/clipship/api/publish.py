from __future__ import annotations

import html
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from clipship.api.deps import AppContext, ctx
from clipship.publish.http import PublishError
from clipship.publish.secrets import SecretStoreError

router = APIRouter(tags=["publish"])
Provider = Literal["google", "meta"]
Platform = Literal["youtube", "instagram", "facebook"]


class ClientIn(BaseModel):
    clientId: str = Field(min_length=1, max_length=300)
    clientSecret: str = Field(min_length=1, max_length=300)
    configId: str | None = Field(default=None, max_length=100)


class TargetIn(BaseModel):
    platform: Platform
    accountId: str = Field(min_length=1, max_length=100)
    metadata: dict[str, Any] = Field(default_factory=dict)


class CheckIn(BaseModel):
    exportId: str
    targets: list[TargetIn]


class PublishIn(CheckIn):
    approved: bool = False
    aiGenerated: bool | None = None  # must be answered: no default


def _guard(fn):
    try:
        return fn()
    except PublishError as e:
        raise HTTPException(422, str(e))
    except SecretStoreError as e:
        raise HTTPException(503, str(e))


@router.get("/api/publish/providers")
def providers(c: AppContext = Depends(ctx)) -> dict:
    return _guard(c.oauth.providers)


@router.put("/api/publish/providers/{provider}")
def set_provider(provider: Provider, body: ClientIn, c: AppContext = Depends(ctx)) -> dict:
    _guard(lambda: c.oauth.set_client(provider, body.clientId, body.clientSecret, body.configId))
    return _guard(c.oauth.providers)


@router.delete("/api/publish/providers/{provider}")
def remove_provider(provider: Provider, c: AppContext = Depends(ctx)) -> dict:
    c.oauth.remove_client(provider)
    return _guard(c.oauth.providers)


@router.post("/api/oauth/{provider}/start")
def oauth_start(provider: Provider, c: AppContext = Depends(ctx)) -> dict:
    return {"authUrl": _guard(lambda: c.oauth.begin(provider))}


def _page(title: str, body: str, ok: bool) -> HTMLResponse:
    color = "#22d3ee" if ok else "#fca5a5"
    return HTMLResponse(
        "<!doctype html><meta charset=utf-8><title>Clip &amp; Ship</title>"
        "<body style='background:#070b14;color:#e2e8f0;font-family:system-ui;display:flex;align-items:center;"
        "justify-content:center;height:100vh;margin:0'><div style='max-width:420px;text-align:center'>"
        f"<h2 style='color:{color}'>{html.escape(title)}</h2><p>{body}</p>"
        "<p style='color:#94a3b8;font-size:14px'>You can close this tab and go back to Clip &amp; Ship.</p></div>"
        + ("<script>setTimeout(()=>window.close(),1500)</script>" if ok else "") + "</body>",
        status_code=200 if ok else 400, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


@router.get("/api/oauth/{provider}/callback", include_in_schema=False)
def oauth_callback(provider: Provider, code: str | None = None, state: str | None = None, error: str | None = None,
                   c: AppContext = Depends(ctx)) -> HTMLResponse:
    """Public route (the provider redirects here); protected by the single-use state value."""
    try:
        accounts = c.oauth.complete(provider, code, state, error)
    except (PublishError, SecretStoreError) as e:
        return _page("Couldn't connect", html.escape(str(e)), False)
    names = ", ".join(html.escape(a["name"]) for a in accounts)
    return _page("Connected", f"Connected: {names}", True)


@router.get("/api/accounts")
def accounts(c: AppContext = Depends(ctx)) -> list[dict]:
    return c.oauth.accounts()


@router.delete("/api/accounts/{platform}/{external_id}", status_code=204)
def disconnect(platform: Platform, external_id: str, c: AppContext = Depends(ctx)) -> None:
    _guard(lambda: c.oauth.disconnect(platform, external_id))


@router.post("/api/projects/{project_id}/publish/check")
def check(project_id: str, body: CheckIn, c: AppContext = Depends(ctx)) -> dict:
    return _guard(lambda: c.publish.check(project_id, body.exportId, [t.model_dump() for t in body.targets]))


@router.post("/api/projects/{project_id}/publish")
def publish(project_id: str, body: PublishIn, c: AppContext = Depends(ctx)) -> dict:
    results = _guard(lambda: c.publish.publish(project_id, body.exportId, [t.model_dump() for t in body.targets],
                                               body.aiGenerated, body.approved))
    return {"results": results, "publications": c.publish.list(project_id)}


@router.get("/api/projects/{project_id}/publications")
def publications(project_id: str, c: AppContext = Depends(ctx)) -> list[dict]:
    return c.publish.list(project_id)


@router.post("/api/publications/{publication_id}/retry")
def retry(publication_id: str, c: AppContext = Depends(ctx)) -> dict:
    return _guard(lambda: c.publish.retry(publication_id))


@router.post("/api/publications/{publication_id}/cancel")
def cancel(publication_id: str, c: AppContext = Depends(ctx)) -> dict:
    c.publish.cancel(publication_id)
    return {"ok": True}
