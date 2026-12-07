"""A tiny in-process job queue.

Heavy work runs inside FFmpeg subprocesses, so a couple of Python worker threads are
enough to keep the API responsive. No Celery/Redis needed. Job state is persisted in
SQLite so the UI can show progress (via Server-Sent Events) and survive reloads.
"""
from __future__ import annotations

import logging
import queue
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

from clipship.media.ffmpeg import Cancelled
from clipship.store.db import Database, now_iso

log = logging.getLogger("clipship.jobs")


@dataclass
class JobContext:
    id: str
    db: Database
    cancel: threading.Event = field(default_factory=threading.Event)
    _last: float = 0.0

    def progress(self, value: float, message: str | None = None) -> None:
        now = time.monotonic()
        if value < 1.0 and now - self._last < 0.25:  # throttle DB writes
            return
        self._last = now
        self.db.execute(
            "UPDATE jobs SET progress=?, message=COALESCE(?, message) WHERE id=?",
            (round(value, 4), message, self.id),
        )


JobFn = Callable[[JobContext], Any]


class JobQueue:
    def __init__(self, db: Database, workers: int = 2):
        self.db = db
        self._q: queue.Queue[tuple[str, JobFn] | None] = queue.Queue()
        self._ctx: dict[str, JobContext] = {}
        self._threads: list[threading.Thread] = []
        self._workers = workers
        self._lock = threading.Lock()

    def start(self) -> None:
        # Jobs left running by a previous crash can't resume; mark them failed.
        self.db.execute(
            "UPDATE jobs SET status='failed', error='Interrupted by app restart', finished_at=? "
            "WHERE status IN ('queued','running')",
            (now_iso(),),
        )
        for i in range(self._workers):
            t = threading.Thread(target=self._loop, name=f"clipship-worker-{i}", daemon=True)
            t.start()
            self._threads.append(t)

    def stop(self) -> None:
        with self._lock:
            for ctx in self._ctx.values():
                ctx.cancel.set()
        for _ in self._threads:
            self._q.put(None)
        for t in self._threads:
            t.join(5)
        self._threads.clear()

    def submit(self, type_: str, fn: JobFn, *, project_id: str | None = None,
               media_id: str | None = None, message: str | None = None) -> str:
        job_id = uuid.uuid4().hex
        self.db.execute(
            "INSERT INTO jobs (id, project_id, media_id, type, status, progress, message, created_at) "
            "VALUES (?,?,?,?, 'queued', 0, ?, ?)",
            (job_id, project_id, media_id, type_, message, now_iso()),
        )
        with self._lock:
            self._ctx[job_id] = JobContext(job_id, self.db)
        self._q.put((job_id, fn))
        return job_id

    def cancel(self, job_id: str) -> bool:
        with self._lock:
            ctx = self._ctx.get(job_id)
        if ctx is None:
            return False
        ctx.cancel.set()
        # A queued job is cancelled immediately.
        self.db.execute(
            "UPDATE jobs SET status='cancelled', finished_at=? WHERE id=? AND status='queued'",
            (now_iso(), job_id),
        )
        return True

    def cancel_for_project(self, project_id: str) -> None:
        for row in self.db.query(
            "SELECT id FROM jobs WHERE project_id=? AND status IN ('queued','running')", (project_id,)
        ):
            self.cancel(row["id"])

    def wait_idle(self, timeout: float = 60) -> bool:
        """Testing helper: wait until no job is queued or running."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if not self.db.one("SELECT 1 FROM jobs WHERE status IN ('queued','running')"):
                return True
            time.sleep(0.05)
        return False

    def _loop(self) -> None:
        while True:
            item = self._q.get()
            if item is None:
                return
            job_id, fn = item
            with self._lock:
                ctx = self._ctx.get(job_id)
            if ctx is None or ctx.cancel.is_set():
                with self._lock:
                    self._ctx.pop(job_id, None)
                continue
            self.db.execute("UPDATE jobs SET status='running', started_at=? WHERE id=?", (now_iso(), job_id))
            try:
                result = fn(ctx)
                if ctx.cancel.is_set():
                    raise Cancelled()
                self.db.execute(
                    "UPDATE jobs SET status='done', progress=1, output=?, finished_at=? WHERE id=?",
                    (None if result is None else str(result), now_iso(), job_id),
                )
            except Cancelled:
                self.db.execute(
                    "UPDATE jobs SET status='cancelled', finished_at=? WHERE id=?", (now_iso(), job_id)
                )
            except Exception as e:  # noqa: BLE001 - report every failure to the UI
                log.exception("Job %s failed", job_id)
                self.db.execute(
                    "UPDATE jobs SET status='failed', error=?, finished_at=? WHERE id=?",
                    (str(e)[:500], now_iso(), job_id),
                )
            finally:
                with self._lock:
                    self._ctx.pop(job_id, None)
