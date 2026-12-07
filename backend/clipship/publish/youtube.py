"""YouTube Data API v3 resumable upload (no Google client library needed)."""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable

import httpx

from clipship.publish.http import CHUNK, Cancelled, PublishError, file_chunks

UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
PRIVACY = ("private", "unlisted", "public")


def build_body(meta: dict, ai_generated: bool) -> dict:
    title = (meta.get("title") or "").strip()
    if not title:
        raise PublishError("YouTube needs a title.", retryable=False)
    if len(title) > 100 or "<" in title or ">" in title:
        raise PublishError("YouTube titles must be 100 characters or fewer, without < or >.", retryable=False)
    desc = meta.get("description") or ""
    if len(desc.encode("utf-8")) > 5000 or "<" in desc or ">" in desc:
        raise PublishError("YouTube descriptions must be under 5,000 bytes, without < or >.", retryable=False)
    tags = [t.strip() for t in (meta.get("tags") or []) if t.strip()]
    if sum(len(t) + (2 if " " in t else 0) + 1 for t in tags) > 500:
        raise PublishError("YouTube tags must add up to 500 characters or fewer.", retryable=False)
    privacy = meta.get("privacy", "private")
    if privacy not in PRIVACY:
        raise PublishError("Choose Private, Unlisted or Public.", retryable=False)
    return {
        "snippet": {"title": title, "description": desc, "tags": tags, "categoryId": str(meta.get("categoryId") or "22")},
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": bool(meta.get("madeForKids", False)),
                   "containsSyntheticMedia": bool(ai_generated), "embeddable": True, "license": "youtube"},
        # Since 16 Nov 2026 this no longer defaults to false, so it is always sent explicitly.
        "paidProductPlacementDetails": {"hasPaidProductPlacement": bool(meta.get("paidPromotion", False))},
    }


def _range_end(r: httpx.Response) -> int:
    rng = r.headers.get("Range")  # "bytes=0-12345"
    return int(rng.rsplit("-", 1)[1]) + 1 if rng else 0


def upload(http: httpx.Client, token: Callable[[], str], path: Path, meta: dict, ai_generated: bool,
           session: dict, save_session: Callable[[dict], None], progress: Callable[[float], None],
           cancel: threading.Event | None) -> dict:
    total = path.stat().st_size
    body = build_body(meta, ai_generated)
    auth = lambda: {"Authorization": f"Bearer {token()}"}  # noqa: E731

    def finished(r: httpx.Response) -> dict:
        vid = r.json()["id"]
        notes = []
        if meta.get("ageRestricted"):
            notes.append("Age restriction can't be set through the YouTube API. Turn it on in YouTube Studio: "
                         f"https://studio.youtube.com/video/{vid}/edit")
        return {"remote_id": vid, "remote_url": f"https://youtu.be/{vid}", "notes": notes}

    offset = 0
    url = session.get("youtube_session")
    if url:  # resume an earlier attempt: ask how much YouTube already has
        r = http.put(url, headers={**auth(), "Content-Range": f"bytes */{total}"})
        if r.status_code in (200, 201):
            return finished(r)  # it had actually completed: don't upload a duplicate
        if r.status_code == 308:
            offset = _range_end(r)
        else:
            url = None
    if not url:
        params = {"uploadType": "resumable", "part": "snippet,status,paidProductPlacementDetails",
                  "notifySubscribers": "true" if meta.get("notifySubscribers", True) else "false"}
        r = http.post(UPLOAD_URL, params=params, json=body,
                      headers={**auth(), "X-Upload-Content-Length": str(total), "X-Upload-Content-Type": "video/mp4"})
        if r.status_code == 401:
            raise PublishError("YouTube rejected the sign-in. Reconnect YouTube and retry.", reconnect=True)
        if r.status_code == 403 and "quota" in r.text.lower():
            raise PublishError("YouTube's daily upload quota for your Google project is used up. Try again tomorrow.", retryable=True)
        if r.status_code not in (200, 201) or "Location" not in r.headers:
            raise PublishError(f"YouTube didn't start the upload (HTTP {r.status_code}). {_reason(r)}", retryable=r.status_code >= 500)
        url = r.headers["Location"]
        session["youtube_session"] = url
        save_session(session)

    retries = 0
    while True:
        end = min(offset + CHUNK, total)
        try:
            r = http.put(url, content=file_chunks(path, offset, end, lambda b: progress(b / total), cancel),
                         headers={**auth(), "Content-Length": str(end - offset), "Content-Range": f"bytes {offset}-{end - 1}/{total}"})
        except Cancelled:
            raise
        except httpx.TransportError:
            retries += 1
            if retries > 5:
                raise PublishError("The connection kept dropping during the YouTube upload. Retry to continue where it stopped.")
            r = http.put(url, headers={**auth(), "Content-Range": f"bytes */{total}"})
        if r.status_code in (200, 201):
            return finished(r)
        if r.status_code == 308:
            offset = _range_end(r)
            continue
        if r.status_code >= 500:
            retries += 1
            if retries > 5:
                raise PublishError("YouTube had a server problem. Retry to continue where it stopped.")
            r = http.put(url, headers={**auth(), "Content-Range": f"bytes */{total}"})
            if r.status_code == 308:
                offset = _range_end(r)
                continue
            if r.status_code in (200, 201):
                return finished(r)
        raise PublishError(f"YouTube stopped the upload (HTTP {r.status_code}). {_reason(r)}", retryable=r.status_code >= 500)


def _reason(r: httpx.Response) -> str:
    try:
        e = r.json().get("error", {})
        return (e.get("message") or "")[:300]
    except ValueError:
        return ""
