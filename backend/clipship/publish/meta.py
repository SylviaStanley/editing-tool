"""Facebook Page Reels and Instagram Reels through the Graph API (resumable rupload)."""
from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Callable

import httpx

from clipship.publish.http import GRAPH, GRAPH_VERSION, RUPLOAD, Cancelled, PublishError, file_chunks, graph_error

POLL_SECONDS = 5.0
POLL_LIMIT = 120  # ~10 minutes


def _upload(http: httpx.Client, url: str, token: str, path: Path, offset: int,
            progress: Callable[[float], None], cancel: threading.Event | None) -> None:
    total = path.stat().st_size
    r = http.post(url, content=file_chunks(path, offset, total, lambda b: progress(0.95 * b / total), cancel),
                  headers={"Authorization": f"OAuth {token}", "offset": str(offset), "file_size": str(total),
                           "Content-Type": "application/octet-stream"})
    if r.status_code != 200 or not r.json().get("success", False):
        raise graph_error(r, "Upload failed")


def _sleep(cancel: threading.Event | None) -> None:
    if cancel is not None and cancel.wait(POLL_SECONDS):
        raise Cancelled()
    if cancel is None:
        time.sleep(POLL_SECONDS)


def facebook_reel(http: httpx.Client, token: str, page_id: str, path: Path, meta: dict, ai_generated: bool,
                  session: dict, save_session: Callable[[dict], None], progress: Callable[[float], None],
                  cancel: threading.Event | None) -> dict:
    video_id = session.get("fb_video_id")
    offset = 0
    if video_id and session.get("fb_finished"):
        return {"remote_id": video_id, "remote_url": f"https://www.facebook.com/reel/{video_id}", "notes": []}
    if video_id:
        r = http.get(f"{GRAPH}/{video_id}", params={"fields": "status", "access_token": token})
        if r.status_code == 200:
            up = r.json().get("status", {}).get("uploading_phase", {})
            offset = int(up.get("bytes_transferred") or up.get("bytes_transfered") or 0)
        else:
            video_id = None
    if not video_id:
        r = http.post(f"{GRAPH}/{page_id}/video_reels", data={"upload_phase": "start", "access_token": token})
        if r.status_code != 200:
            raise graph_error(r, "Facebook didn't start the upload")
        video_id = r.json()["video_id"]
        session["fb_video_id"] = video_id
        save_session(session)
    if offset < path.stat().st_size:
        _upload(http, f"{RUPLOAD}/video-upload/{GRAPH_VERSION}/{video_id}", token, path, offset, progress, cancel)
    data = {"upload_phase": "finish", "video_id": video_id, "video_state": "PUBLISHED", "access_token": token,
            "description": meta.get("description") or "", "is_ai_generated": "true" if ai_generated else "false"}
    if meta.get("title"):
        data["title"] = meta["title"]
    r = http.post(f"{GRAPH}/{page_id}/video_reels", data=data)
    if r.status_code != 200:
        raise graph_error(r, "Facebook didn't publish the reel")
    session["fb_finished"] = True
    save_session(session)
    notes: list[str] = []
    for _ in range(POLL_LIMIT):
        r = http.get(f"{GRAPH}/{video_id}", params={"fields": "status", "access_token": token})
        st = r.json().get("status", {}) if r.status_code == 200 else {}
        proc = st.get("processing_phase", {})
        if proc.get("status") == "error":
            raise PublishError(f"Facebook couldn't process the video: {proc.get('error', {}).get('message', 'unknown error')}", retryable=False)
        if st.get("video_status") in ("ready", "published") or st.get("publishing_phase", {}).get("status") == "complete":
            break
        progress(0.97)
        _sleep(cancel)
    else:
        notes.append("Facebook is still processing the reel. It will appear on the Page when ready.")
    return {"remote_id": video_id, "remote_url": f"https://www.facebook.com/reel/{video_id}", "notes": notes}


def instagram_reel(http: httpx.Client, token: str, ig_id: str, path: Path, meta: dict, ai_generated: bool,
                   session: dict, save_session: Callable[[dict], None], progress: Callable[[float], None],
                   cancel: threading.Event | None) -> dict:
    container = session.get("ig_container")
    if session.get("ig_media_id"):
        return {"remote_id": session["ig_media_id"], "remote_url": session.get("ig_permalink"), "notes": []}
    uploaded = bool(session.get("ig_uploaded"))
    if container:
        r = http.get(f"{GRAPH}/{container}", params={"fields": "status_code", "access_token": token})
        code = r.json().get("status_code") if r.status_code == 200 else None
        if code in ("ERROR", "EXPIRED", None):
            container, uploaded = None, False
        elif code == "PUBLISHED":
            raise PublishError("Instagram reports this video as already published. Check your profile before retrying.", retryable=False)
    if not container:
        data = {"media_type": "REELS", "upload_type": "resumable", "caption": meta.get("caption") or "",
                "share_to_feed": "true" if meta.get("shareToFeed", True) else "false",
                "is_ai_generated": "true" if ai_generated else "false", "access_token": token}
        r = http.post(f"{GRAPH}/{ig_id}/media", data=data)
        if r.status_code != 200:
            raise graph_error(r, "Instagram didn't accept the post")
        container = r.json()["id"]
        session.update(ig_container=container, ig_uploaded=False)
        save_session(session)
    if not uploaded:
        _upload(http, f"{RUPLOAD}/ig-api-upload/{GRAPH_VERSION}/{container}", token, path, 0, progress, cancel)
        session["ig_uploaded"] = True
        save_session(session)
    for _ in range(POLL_LIMIT):
        r = http.get(f"{GRAPH}/{container}", params={"fields": "status_code,status", "access_token": token})
        if r.status_code != 200:
            raise graph_error(r, "Couldn't check the Instagram upload")
        code = r.json().get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            session.pop("ig_container", None)
            save_session(session)
            raise PublishError(f"Instagram couldn't process the video: {r.json().get('status') or code}. "
                               "Reels must be 3 s to 15 min, MP4 H.264/AAC, at most 1920 px wide.", retryable=True)
        progress(0.97)
        _sleep(cancel)
    else:
        raise PublishError("Instagram is taking too long to process the video. Retry later to publish it.")
    r = http.post(f"{GRAPH}/{ig_id}/media_publish", data={"creation_id": container, "access_token": token})
    if r.status_code != 200:
        raise graph_error(r, "Instagram didn't publish the reel")
    media_id = r.json()["id"]
    session["ig_media_id"] = media_id
    save_session(session)
    link = None
    r = http.get(f"{GRAPH}/{media_id}", params={"fields": "permalink", "access_token": token})
    if r.status_code == 200:
        link = r.json().get("permalink")
    session["ig_permalink"] = link
    save_session(session)
    return {"remote_id": media_id, "remote_url": link, "notes": []}
