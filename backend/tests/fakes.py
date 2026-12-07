"""Fake YouTube / Meta endpoints for tests. Used by pytest and (via CLIPSHIP_TEST_TRANSPORT) the
browser tests, so no real account or network is ever touched."""
import json
from urllib.parse import parse_qs

import httpx


class FakePlatforms:
    """Simulates Google OAuth + YouTube and Meta Graph + rupload."""

    def __init__(self):
        self.calls: list[tuple[str, str]] = []
        self.youtube_bodies: list[dict] = []
        self.received = 0
        self.fail_youtube_chunks = 0
        self.ig_container_data: dict = {}
        self.fb_finish: dict = {}
        self.refresh_fails = False

    def __call__(self, req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        self.calls.append((req.method, url.split("?")[0]))
        host, path = req.url.host, req.url.path
        form = parse_qs(req.content.decode()) if req.headers.get("content-type", "").startswith("application/x-www-form") else {}
        f = {k: v[0] for k, v in form.items()}
        if host == "oauth2.googleapis.com" and path == "/token":
            if f.get("grant_type") == "refresh_token":
                return httpx.Response(400, json={"error": "invalid_grant"}) if self.refresh_fails else httpx.Response(200, json={"access_token": "ya29.new", "expires_in": 3600})
            assert f["code_verifier"] and f["code"] == "good-code"
            return httpx.Response(200, json={"access_token": "ya29.secret", "refresh_token": "1//refresh-secret", "expires_in": 3600})
        if host == "oauth2.googleapis.com" and path == "/revoke":
            return httpx.Response(200)
        if host == "www.googleapis.com" and path == "/youtube/v3/channels":
            return httpx.Response(200, json={"items": [{"id": "UC123", "snippet": {"title": "Adora Creates", "customUrl": "@adora"}}]})
        if host == "www.googleapis.com" and path == "/upload/youtube/v3/videos":
            self.youtube_bodies.append(json.loads(req.content))
            return httpx.Response(200, headers={"Location": "https://www.googleapis.com/upload/session/abc"})
        if host == "www.googleapis.com" and path == "/upload/session/abc":
            total = int(req.headers["Content-Range"].split("/")[1])
            if req.headers["Content-Range"].startswith("bytes */"):
                if self.received >= total:
                    return httpx.Response(200, json={"id": "vid42"})
                return httpx.Response(308, headers={"Range": f"bytes=0-{self.received - 1}"} if self.received else {})
            if self.fail_youtube_chunks:
                self.fail_youtube_chunks -= 1
                return httpx.Response(503)
            self.received += len(req.content)
            if self.received >= total:
                return httpx.Response(201, json={"id": "vid42"})
            return httpx.Response(308, headers={"Range": f"bytes=0-{self.received - 1}"})
        if host == "graph.facebook.com":
            p = path.split("/", 2)[2] if path.count("/") >= 2 else path
            if p == "oauth/access_token":
                return httpx.Response(200, json={"access_token": "EAA-long-user"})
            if p == "me/accounts":
                return httpx.Response(200, json={"data": [{"id": "P1", "name": "Adora Page", "access_token": "EAA-page",
                                                           "tasks": ["CREATE_CONTENT"],
                                                           "instagram_business_account": {"id": "IG1", "username": "adora.ig"}}]})
            if p == "P1/video_reels":
                if f.get("upload_phase") == "start":
                    return httpx.Response(200, json={"video_id": "FV1", "upload_url": "https://rupload.facebook.com/video-upload/FV1"})
                self.fb_finish = f
                return httpx.Response(200, json={"success": True})
            if p == "FV1":
                return httpx.Response(200, json={"status": {"video_status": "ready", "processing_phase": {"status": "complete"}}})
            if p == "IG1/media":
                self.ig_container_data = f
                return httpx.Response(200, json={"id": "C1"})
            if p == "C1":
                return httpx.Response(200, json={"status_code": "FINISHED"})
            if p == "IG1/media_publish":
                return httpx.Response(200, json={"id": "M1"})
            if p == "M1":
                return httpx.Response(200, json={"permalink": "https://www.instagram.com/reel/abc/"})
        if host == "rupload.facebook.com":
            assert req.headers["Authorization"] == "OAuth EAA-page" and req.headers["offset"] == "0"
            assert int(req.headers["file_size"]) == len(req.content)
            return httpx.Response(200, json={"success": True})
        return httpx.Response(404, json={"error": {"message": f"unexpected {req.method} {url}"}})


class MemoryKeyring:
    """keyring backend for the browser tests (PYTHON_KEYRING_BACKEND=tests.fakes.MemoryKeyring)."""
    pass


def _make_memory_keyring():
    from keyring.backend import KeyringBackend
    from keyring.errors import PasswordDeleteError

    class _Mem(KeyringBackend):
        priority = 10
        store: dict = {}

        def get_password(self, service, username):
            return self.store.get((service, username))

        def set_password(self, service, username, password):
            self.store[(service, username)] = password

        def delete_password(self, service, username):
            if (service, username) not in self.store:
                raise PasswordDeleteError(username)
            del self.store[(service, username)]
    return _Mem


MemoryKeyring = _make_memory_keyring()  # noqa: F811


def transport() -> httpx.MockTransport:
    from clipship.publish import meta
    meta.POLL_SECONDS = 0.05
    return httpx.MockTransport(FakePlatforms())
