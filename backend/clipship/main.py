"""Clip & Ship backend entry point.

Security defaults:
* Binds to 127.0.0.1 only (see `run()`).
* Rejects requests whose Host header isn't localhost (blocks DNS-rebinding attacks).
* Every /api call must carry the per-launch token. Pages served by this backend get the
  token injected; other websites can't read it because CORS is limited to our own origin.
"""
from __future__ import annotations

import hmac
import logging
import os
import time
import webbrowser
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from clipship import __version__
from clipship.api import autoedit, editor, exports, fs, jobs, media, projects, publish, system
from clipship.api.deps import AppContext
from clipship.config import Settings
from clipship.core.autoedit import AutoEditService
from clipship.core.editor import EditorService
from clipship.core.media_service import MediaService
from clipship.core.exporter import ExportService
from clipship.core.projects import ProjectService
from clipship.publish.oauth import OAuthManager
from clipship.publish.service import PublishService
from clipship.jobs.queue import JobQueue
from clipship.media.capabilities import list_encoders, system_report, xfade_supports
from clipship.store.db import Database

log = logging.getLogger("clipship")

FRONTEND_DIST = Path(os.environ.get("CLIPSHIP_FRONTEND_DIST", Path(__file__).resolve().parents[2] / "frontend" / "dist"))
_ALLOWED_HOSTS = {"127.0.0.1", "localhost", "[::1]", "testserver"}
_PUBLIC_API = {"/api/health", "/api/oauth/google/callback", "/api/oauth/meta/callback"}


class _ScrubFilter(logging.Filter):
    """Never let anything that looks like a token reach the logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        from clipship.publish.http import scrub
        record.msg = scrub(record.getMessage())
        record.args = ()
        return True


def _clean_tmp(tmp_dir: Path, max_age_s: float = 24 * 3600) -> None:
    now = time.time()
    for f in tmp_dir.glob("*"):
        try:
            if f.is_file() and now - f.stat().st_mtime > max_age_s:
                f.unlink()
        except OSError:
            pass


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings.ensure_dirs()
        _clean_tmp(settings.tmp_dir)
        db = Database(settings.db_path)
        db.migrate()
        queue = JobQueue(db, settings.max_workers)
        queue.start()
        report = system_report(settings.ffmpeg, settings.ffprobe)
        encoders = list_encoders(settings.ffmpeg)
        zoom = xfade_supports(settings.ffmpeg, "zoomin")
        report["zoom_supported"] = zoom
        projects_svc = ProjectService(db, settings.projects_dir)
        editor_svc = EditorService(settings, db, projects_svc, queue, encoders, zoom)
        oauth = OAuthManager(settings, db)
        app.state.ctx = AppContext(
            settings=settings, db=db, jobs=queue,
            projects=projects_svc,
            media=MediaService(settings, db, queue, encoders),
            editor=editor_svc,
            autoedit=AutoEditService(projects_svc, editor_svc),
            exports=ExportService(settings, db, queue, projects_svc, editor_svc),
            oauth=oauth,
            publish=PublishService(db, queue, oauth),
            system=report,
        )
        test_transport = os.environ.get("CLIPSHIP_TEST_TRANSPORT")  # browser tests only: fake platforms
        if test_transport:
            import importlib
            mod, fn = test_transport.split(":")
            t = getattr(importlib.import_module(mod), fn)()
            app.state.ctx.oauth.transport = t
            app.state.ctx.publish.transport = t
            log.warning("Using fake publishing endpoints (%s). Nothing is really uploaded.", test_transport)
        if not report["ok"]:
            log.warning("System check found problems: %s",
                        [c["name"] for c in report["checks"] if c["required"] and not c["ok"]])
        yield
        queue.stop()

    app = FastAPI(title="Clip & Ship", version=__version__, lifespan=lifespan,
                  docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.state.settings = settings

    @app.middleware("http")
    async def guard(request: Request, call_next):
        host = (request.headers.get("host") or "").rsplit(":", 1)[0]
        if host not in _ALLOWED_HOSTS:
            return JSONResponse({"detail": "Forbidden host"}, status_code=403)
        path = request.url.path
        if path.startswith("/api/") and path not in _PUBLIC_API and not path.startswith(("/api/docs", "/api/openapi")):
            supplied = request.headers.get("x-clipship-token") or request.query_params.get("token") or ""
            if not hmac.compare_digest(supplied, settings.token):
                return JSONResponse({"detail": "Missing or invalid session token. Reload the page."}, status_code=401)
        return await call_next(request)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[f"http://127.0.0.1:{settings.port}", f"http://localhost:{settings.port}", *settings.dev_origins],
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["content-type", "x-clipship-token"],
    )

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True, "version": __version__, "publishing": settings.publishing}

    for r in (system.router, fs.router, projects.router, media.router, jobs.router, editor.router, autoedit.router, exports.router):
        app.include_router(r)
    if settings.publishing:  # off by default; the code stays so it can be switched back on
        app.include_router(publish.router)

    # ---- serve the built frontend ------------------------------------------
    def _index() -> HTMLResponse:
        index = FRONTEND_DIST / "index.html"
        if not index.exists():
            return HTMLResponse(
                "<h1>Clip &amp; Ship</h1><p>The interface hasn't been built yet. "
                "Run the install script (scripts/install.sh) and start again.</p>", status_code=503)
        html = index.read_text(encoding="utf-8").replace("__CLIPSHIP_TOKEN__", settings.token).replace(
            "__CLIPSHIP_FEATURES__", "publishing" if settings.publishing else "")
        return HTMLResponse(html, headers={"Cache-Control": "no-store"})

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        candidate = (FRONTEND_DIST / full_path).resolve()
        if full_path and candidate.is_file() and FRONTEND_DIST.resolve() in candidate.parents:
            return FileResponse(candidate, headers={"Cache-Control": "no-cache"})
        return _index()

    return app


def run() -> None:
    import argparse

    import uvicorn

    parser = argparse.ArgumentParser(description="Start Clip & Ship")
    parser.add_argument("--no-browser", action="store_true", help="Don't open the browser automatically")
    parser.add_argument("--dev", action="store_true", help="Development mode: print the token for the Vite dev server")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    for h in logging.getLogger().handlers:
        h.addFilter(_ScrubFilter())
    logging.getLogger("httpx").setLevel(logging.WARNING)  # request URLs can carry tokens
    settings = Settings()
    if settings.host not in ("127.0.0.1", "localhost", "::1"):
        log.warning("Binding to %s exposes Clip & Ship to your network. Localhost is recommended.", settings.host)
    url = f"http://127.0.0.1:{settings.port}"
    if args.dev:
        print(f"\n  Dev token: {settings.token}\n  (Vite reads it from CLIPSHIP_TOKEN)\n")
    print(f"\n  Clip & Ship is running at {url}\n  Press Ctrl+C to stop.\n")
    if not args.no_browser and not args.dev:
        import threading
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_level="warning")


if __name__ == "__main__":
    run()
