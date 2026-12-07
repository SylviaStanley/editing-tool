"""Publishing orchestration: checks, one job per platform, status tracking, retry without duplicates.

Nothing is uploaded unless the request carries `approved=True` (the Approve & Publish button)
and an explicit Yes/No answer to the AI-content question.
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import httpx

from clipship.jobs.queue import JobContext
from clipship.publish import meta as meta_api
from clipship.publish import youtube
from clipship.publish.http import Cancelled, PublishError, client, scrub
from clipship.publish.oauth import OAuthManager
from clipship.store.db import Database, now_iso

PLATFORMS = ("youtube", "instagram", "facebook")
ACTIVE = ("queued", "uploading", "processing")
LABEL = {"youtube": "YouTube", "instagram": "Instagram", "facebook": "Facebook"}


class PublishService:
    def __init__(self, db: Database, jobs, oauth: OAuthManager, transport: httpx.BaseTransport | None = None):
        self.db, self.jobs, self.oauth, self.transport = db, jobs, oauth, transport

    # ---- checks ---------------------------------------------------------------------------
    def _export(self, project_id: str, export_id: str) -> dict:
        r = self.db.one("SELECT * FROM exports WHERE id=? AND project_id=?", (export_id, project_id))
        if not r:
            raise PublishError("Choose an exported video to publish.", retryable=False)
        if not Path(r["path"]).is_file():
            raise PublishError("The exported file was moved or deleted. Export again.", retryable=False)
        return r

    def check(self, project_id: str, export_id: str, targets: list[dict]) -> dict:
        exp = self._export(project_id, export_id)
        w, h, dur = exp["width"] or 0, exp["height"] or 0, exp["duration"] or 0
        size = Path(exp["path"]).stat().st_size
        vertical = h > 0 and abs(w / h - 9 / 16) < 0.02
        out: dict[str, list[dict]] = {}
        for t in targets:
            p = t.get("platform")
            if p not in PLATFORMS:
                continue
            items: list[dict] = []
            err = lambda m: items.append({"level": "error", "message": m})  # noqa: E731
            warn = lambda m: items.append({"level": "warning", "message": m})  # noqa: E731
            acc = None
            try:
                acc = self.oauth.account(p, t.get("accountId") or "")
            except PublishError:
                err(f"Connect a {LABEL[p]} account first.")
            if acc and acc["status"] != "connected":
                err(f"The {LABEL[p]} connection expired. Reconnect it in Accounts.")
            md = t.get("metadata") or {}
            if p == "youtube":
                try:
                    youtube.build_body(md, False)
                except PublishError as e:
                    err(str(e))
                if md.get("ageRestricted"):
                    warn("Age restriction can't be set through the API. After upload, Clip & Ship links you to YouTube Studio to turn it on.")
                if vertical and dur <= 180:
                    items.append({"level": "info", "message": "Vertical and under 3 minutes, so YouTube will show it as a Short."})
            if p == "facebook":
                if dur < 3 or dur > 90:
                    err(f"Facebook Reels must be 3 to 90 seconds long. This video is {dur:.1f} seconds. Trim it, or skip Facebook.")
                if not vertical:
                    warn(f"Facebook Reels should be 9:16 (vertical). This video is {w}×{h}. Change the aspect ratio in Enhance → Aspect and export again for best results.")
                if acc and not acc["extra"].get("canPost", True):
                    err("Your role on this Page can't create posts.")
                if len(md.get("description") or "") > 2200:
                    warn("Long descriptions may be shortened by Facebook.")
            if p == "instagram":
                if dur < 3 or dur > 900:
                    err(f"Instagram Reels must be 3 seconds to 15 minutes. This video is {dur:.1f} seconds.")
                if size > 300 * 1024 * 1024:
                    err("Instagram Reels must be 300 MB or smaller. Export at Medium or Low quality.")
                if w > 1920:
                    err("Instagram Reels can be at most 1920 pixels wide. Export at 1080p.")
                if not vertical:
                    warn(f"Instagram Reels look best in 9:16 (vertical). This video is {w}×{h}, so it will be shown with bars or cropped.")
                if len(md.get("caption") or "") > 2200:
                    err("Instagram captions can be at most 2,200 characters.")
                if (md.get("caption") or "").count("#") > 30:
                    err("Instagram allows at most 30 hashtags.")
            already = self._published(project_id, export_id, p, t.get("accountId"))
            if already:
                items.append({"level": "info", "message": f"Already published to this {LABEL[p]} account. It won't be uploaded again."})
            out[p] = items
        return {"checks": out, "video": {"width": w, "height": h, "duration": dur, "bytes": size, "vertical": vertical}}

    def _published(self, project_id: str, export_id: str, platform: str, account_id: str | None) -> dict | None:
        return self.db.one("SELECT * FROM publications WHERE project_id=? AND export_id=? AND platform=? AND account_id=? "
                           "AND status='published'", (project_id, export_id, platform, account_id))

    # ---- publish ----------------------------------------------------------------------------
    def publish(self, project_id: str, export_id: str, targets: list[dict], ai_generated: Any, approved: Any) -> list[dict]:
        if approved is not True:
            raise PublishError("Publishing needs your explicit approval.", retryable=False)
        if not isinstance(ai_generated, bool):
            raise PublishError("Answer the question about AI-generated or AI-altered content first.", retryable=False)
        if not targets:
            raise PublishError("Choose at least one platform.", retryable=False)
        if len({t.get("platform") for t in targets}) != len(targets):
            raise PublishError("Each platform can be chosen once per publish.", retryable=False)
        report = self.check(project_id, export_id, targets)
        errors = [f"{LABEL[p]}: {i['message']}" for p, items in report["checks"].items() for i in items if i["level"] == "error"]
        if errors:
            raise PublishError(" ".join(errors), retryable=False)
        results = []
        for t in targets:
            p, acc = t["platform"], t["accountId"]
            if self._published(project_id, export_id, p, acc):
                results.append({"platform": p, "skipped": "already_published"})
                continue
            busy = self.db.one("SELECT id FROM publications WHERE project_id=? AND export_id=? AND platform=? AND account_id=? "
                               f"AND status IN ({','.join('?' * len(ACTIVE))})", (project_id, export_id, p, acc, *ACTIVE))
            if busy:
                results.append({"platform": p, "skipped": "in_progress", "id": busy["id"]})
                continue
            md = {**(t.get("metadata") or {}), "aiGenerated": ai_generated}
            prev = self.db.one("SELECT id FROM publications WHERE project_id=? AND export_id=? AND platform=? AND account_id=? "
                               "AND status IN ('failed','cancelled') ORDER BY updated_at DESC", (project_id, export_id, p, acc))
            if prev:  # reuse the row so an interrupted upload resumes instead of duplicating
                pid = prev["id"]
                self.db.execute("UPDATE publications SET status='queued', error=NULL, metadata_json=?, updated_at=? WHERE id=?",
                                (json.dumps(md), now_iso(), pid))
            else:
                pid = uuid.uuid4().hex[:12]
                self.db.execute(
                    "INSERT INTO publications (id, project_id, export_id, platform, account_id, status, metadata_json, attempts, "
                    "created_at, updated_at) VALUES (?,?,?,?,?, 'queued', ?, 0, ?, ?)",
                    (pid, project_id, export_id, p, acc, json.dumps(md), now_iso(), now_iso()))
            self._submit(pid, project_id, p)
            results.append({"platform": p, "id": pid})
        return results

    def retry(self, publication_id: str) -> dict:
        r = self.db.one("SELECT * FROM publications WHERE id=?", (publication_id,))
        if not r:
            raise PublishError("Unknown publication.", retryable=False)
        if r["status"] == "published":
            raise PublishError("This video is already published there. It won't be uploaded twice.", retryable=False)
        if r["status"] in ACTIVE:
            raise PublishError("This upload is still running.", retryable=False)
        self._export(r["project_id"], r["export_id"])
        self.db.execute("UPDATE publications SET status='queued', error=NULL, updated_at=? WHERE id=?", (now_iso(), publication_id))
        self._submit(publication_id, r["project_id"], r["platform"])
        return self.get(publication_id)

    def cancel(self, publication_id: str) -> None:
        r = self.db.one("SELECT job_id FROM publications WHERE id=?", (publication_id,))
        if r and r["job_id"]:
            self.jobs.cancel(r["job_id"])

    def _submit(self, pid: str, project_id: str, platform: str) -> None:
        job_id = self.jobs.submit("publish", lambda ctx, p=pid: self._run(ctx, p), project_id=project_id,
                                  message=f"Publishing to {LABEL[platform]}")
        self.db.execute("UPDATE publications SET job_id=? WHERE id=?", (job_id, pid))

    def _set(self, pid: str, **fields: Any) -> None:
        cols = ", ".join(f"{k}=?" for k in fields)
        self.db.execute(f"UPDATE publications SET {cols}, updated_at=? WHERE id=?", (*fields.values(), now_iso(), pid))

    def _run(self, ctx: JobContext, pid: str) -> str:
        row = self.db.one("SELECT * FROM publications WHERE id=?", (pid,))
        exp = self.db.one("SELECT path FROM exports WHERE id=?", (row["export_id"],))
        md = json.loads(row["metadata_json"] or "{}")
        session = json.loads(row["upload_session"] or "{}")
        platform, account = row["platform"], row["account_id"]
        self._set(pid, status="uploading", attempts=row["attempts"] + 1)
        save = lambda s: self._set(pid, upload_session=json.dumps(s))  # noqa: E731

        def progress(f: float) -> None:
            ctx.progress(min(f, 0.99), f"Uploading to {LABEL[platform]}")
            if f >= 0.95:
                self.db.execute("UPDATE publications SET status='processing' WHERE id=? AND status='uploading'", (pid,))

        try:
            if not exp or not Path(exp["path"]).is_file():
                raise PublishError("The exported file was moved or deleted. Export again.", retryable=False)
            path = Path(exp["path"])
            with client(self.transport) as http:
                if platform == "youtube":
                    res = youtube.upload(http, lambda: self.oauth.access_token("youtube", account, http), path, md,
                                         md["aiGenerated"], session, save, progress, ctx.cancel)
                elif platform == "facebook":
                    token = self.oauth.access_token("facebook", account, http)
                    res = meta_api.facebook_reel(http, token, account, path, md, md["aiGenerated"], session, save, progress, ctx.cancel)
                else:
                    token = self.oauth.access_token("instagram", account, http)
                    res = meta_api.instagram_reel(http, token, account, path, md, md["aiGenerated"], session, save, progress, ctx.cancel)
            self._set(pid, status="published", remote_id=res["remote_id"], remote_url=res.get("remote_url"),
                      error=None, notes=json.dumps(res.get("notes") or []))
            return pid
        except Cancelled:
            self._set(pid, status="cancelled", error="Cancelled. Retry to continue.")
            raise
        except PublishError as e:
            if e.reconnect:
                self.oauth.mark_expired(platform, account)
            self._set(pid, status="failed", error=str(e))
            raise
        except httpx.HTTPError as e:
            self._set(pid, status="failed", error=f"Network problem talking to {LABEL[platform]}. Check your connection and retry.")
            raise PublishError(f"Network problem: {type(e).__name__}") from e
        except Exception as e:  # never leave a row stuck in 'uploading'
            self._set(pid, status="failed", error=scrub(f"Unexpected problem: {e}")[:300])
            raise

    # ---- read ---------------------------------------------------------------------------
    def _public(self, r: dict) -> dict:
        md = json.loads(r["metadata_json"] or "{}")
        exp = self.db.one("SELECT path FROM exports WHERE id=?", (r["export_id"],))
        names = {(a["platform"], a["id"]): a["name"] for a in self.oauth.accounts()}
        return {"id": r["id"], "platform": r["platform"], "accountId": r["account_id"],
                "accountName": names.get((r["platform"], r["account_id"])), "exportId": r["export_id"],
                "fileName": Path(exp["path"]).name if exp else None, "status": r["status"], "remoteId": r["remote_id"],
                "remoteUrl": r["remote_url"], "error": r["error"], "attempts": r["attempts"],
                "notes": json.loads(r["notes"] or "[]"), "title": md.get("title") or md.get("caption") or md.get("description"),
                "jobId": r["job_id"], "createdAt": r["created_at"], "updatedAt": r["updated_at"]}

    def get(self, pid: str) -> dict:
        r = self.db.one("SELECT * FROM publications WHERE id=?", (pid,))
        if not r:
            raise PublishError("Unknown publication.", retryable=False)
        return self._public(r)

    def list(self, project_id: str) -> list[dict]:
        return [self._public(r) for r in self.db.query(
            "SELECT * FROM publications WHERE project_id=? ORDER BY created_at DESC", (project_id,))]
