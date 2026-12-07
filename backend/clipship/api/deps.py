"""Shared app state, attached to `app.state.ctx` at startup."""
from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request

from clipship.config import Settings
from clipship.core.autoedit import AutoEditService
from clipship.core.editor import EditorService
from clipship.core.exporter import ExportService
from clipship.core.media_service import MediaService
from clipship.core.projects import ProjectService
from clipship.jobs.queue import JobQueue
from clipship.publish.oauth import OAuthManager
from clipship.publish.service import PublishService
from clipship.store.db import Database


@dataclass
class AppContext:
    settings: Settings
    db: Database
    jobs: JobQueue
    projects: ProjectService
    media: MediaService
    editor: EditorService
    autoedit: AutoEditService
    exports: ExportService
    oauth: OAuthManager
    publish: PublishService
    system: dict


def ctx(request: Request) -> AppContext:
    return request.app.state.ctx
