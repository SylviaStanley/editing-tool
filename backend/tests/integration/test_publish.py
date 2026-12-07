"""Publishing with mocked HTTP only. No real accounts or network are ever used."""
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse  # noqa: F401

import httpx
import pytest

from clipship.publish import meta as meta_api
from tests.conftest import needs_ffmpeg
from tests.fakes import FakePlatforms

pytestmark = needs_ffmpeg


@pytest.fixture()
def settings(settings):
    settings.publishing = True  # publishing is off by default; these tests switch it on
    return settings


@pytest.fixture()
def fake(client):
    f = FakePlatforms()
    t = httpx.MockTransport(f)
    client.ctx.oauth.transport = t
    client.ctx.publish.transport = t
    meta_api.POLL_SECONDS = 0.01
    return f


def _connect(client, provider, code="good-code"):
    client.put(f"/api/publish/providers/{provider}", json={"clientId": f"{provider}-client-id-1234567890", "clientSecret": "s3cret"})
    auth = client.post(f"/api/oauth/{provider}/start").json()["authUrl"]
    state = parse_qs(urlparse(auth).query)["state"][0]
    # The provider redirects the browser here; no session token is involved.
    r = client.get(f"/api/oauth/{provider}/callback", params={"code": code, "state": state}, headers={"x-clipship-token": ""})
    return auth, r


def _exported(client, clips, vertical=False):
    pid = client.post("/api/projects", json={"name": "Pub"}).json()["id"]
    r = client.post(f"/api/projects/{pid}/media/import", json={"paths": [str(clips["mp4"]), str(clips["mov"]), str(clips["mkv"])]}).json()
    client.ctx.jobs.wait_idle(60)
    client.post(f"/api/projects/{pid}/ops", json={"op": "add_clips", "args": {"mediaIds": [m["id"] for m in r["imported"]]}})
    if vertical:
        client.post(f"/api/projects/{pid}/ops", json={"op": "set_settings", "args": {"settings": {"aspect": "9:16", "aspectMethod": "fit_blur"}}})
    e = client.post(f"/api/projects/{pid}/export", json={"quality": "low"}).json()
    assert client.ctx.jobs.wait_idle(120)
    return pid, e["exportId"]


def test_oauth_connect_stores_tokens_only_in_keychain(client, fake, memory_keyring):
    auth, r = _connect(client, "google")
    q = parse_qs(urlparse(auth).query)
    assert q["redirect_uri"] == ["http://127.0.0.1:8765/api/oauth/google/callback"] and q["code_challenge_method"] == ["S256"]
    assert q["access_type"] == ["offline"] and "youtube.upload" in q["scope"][0]
    assert r.status_code == 200 and "Adora Creates" in r.text and "secret" not in r.text
    accounts = client.get("/api/accounts").json()
    assert accounts == [{"platform": "youtube", "id": "UC123", "name": "Adora Creates", "status": "connected",
                         "extra": {"handle": "@adora"}, "connectedAt": accounts[0]["connectedAt"]}]
    # Tokens are in the keychain, never in SQLite or API responses.
    assert "1//refresh-secret" in memory_keyring[("Clip&Ship", "token:youtube:UC123")]
    db_dump = "\n".join(client.ctx.db._connect().iterdump())
    assert "refresh-secret" not in db_dump and "ya29" not in db_dump and "s3cret" not in db_dump
    prov = client.get("/api/publish/providers").json()
    assert prov["google"]["configured"] and "s3cret" not in json.dumps(prov)

    # State is single use
    again = client.get("/api/oauth/google/callback", params={"code": "good-code", "state": parse_qs(urlparse(auth).query)["state"][0]})
    assert again.status_code == 400

    assert client.delete("/api/accounts/youtube/UC123").status_code == 204
    assert client.get("/api/accounts").json() == []
    assert ("Clip&Ship", "token:youtube:UC123") not in memory_keyring
    assert ("POST", "https://oauth2.googleapis.com/revoke") in fake.calls


def test_callback_rejects_forged_state(client, fake):
    r = client.get("/api/oauth/google/callback", params={"code": "x", "state": "forged"})
    assert r.status_code == 400 and "expired" in r.text


def test_publish_requires_approval_and_ai_answer(client, clips, fake):
    _connect(client, "google")
    pid, eid = _exported(client, clips)
    target = {"platform": "youtube", "accountId": "UC123", "metadata": {"title": "My video", "privacy": "private"}}
    r = client.post(f"/api/projects/{pid}/publish", json={"exportId": eid, "targets": [target], "aiGenerated": True})
    assert r.status_code == 422 and "approval" in r.json()["detail"]
    r = client.post(f"/api/projects/{pid}/publish", json={"exportId": eid, "targets": [target], "approved": True})
    assert r.status_code == 422 and "AI" in r.json()["detail"]
    assert not any("upload" in u for _, u in fake.calls)  # nothing was uploaded


def test_youtube_publish_fields_and_no_duplicates(client, clips, fake):
    _connect(client, "google")
    pid, eid = _exported(client, clips)
    fake.fail_youtube_chunks = 1  # a transient 503 is resumed automatically
    target = {"platform": "youtube", "accountId": "UC123",
              "metadata": {"title": "Dino day", "description": "Hello #dino", "tags": ["dino", "ai art"], "privacy": "private",
                           "madeForKids": False, "paidPromotion": False, "ageRestricted": True}}
    r = client.post(f"/api/projects/{pid}/publish", json={"exportId": eid, "targets": [target], "aiGenerated": True, "approved": True})
    assert r.status_code == 200, r.text
    assert client.ctx.jobs.wait_idle(60)
    pubs = client.get(f"/api/projects/{pid}/publications").json()
    assert pubs[0]["status"] == "published", pubs[0]["error"]
    assert pubs[0]["remoteUrl"] == "https://youtu.be/vid42" and "studio.youtube.com/video/vid42" in pubs[0]["notes"][0]
    body = fake.youtube_bodies[0]
    assert body["status"] == {"privacyStatus": "private", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True,
                              "embeddable": True, "license": "youtube"}
    assert body["paidProductPlacementDetails"] == {"hasPaidProductPlacement": False}
    assert body["snippet"]["tags"] == ["dino", "ai art"]

    # Publishing the same export again is skipped, and retry refuses
    r = client.post(f"/api/projects/{pid}/publish", json={"exportId": eid, "targets": [target], "aiGenerated": True, "approved": True}).json()
    assert r["results"] == [{"platform": "youtube", "skipped": "already_published"}]
    assert client.post(f"/api/publications/{pubs[0]['id']}/retry").status_code == 422
    assert len(fake.youtube_bodies) == 1


def test_expired_google_token_asks_to_reconnect_then_retry_resumes(client, clips, fake, memory_keyring):
    _connect(client, "google")
    pid, eid = _exported(client, clips)
    key = ("Clip&Ship", "token:youtube:UC123")
    tok = json.loads(memory_keyring[key]); tok["expires_at"] = 0; memory_keyring[key] = json.dumps(tok)
    fake.refresh_fails = True
    target = {"platform": "youtube", "accountId": "UC123", "metadata": {"title": "T", "privacy": "unlisted"}}
    client.post(f"/api/projects/{pid}/publish", json={"exportId": eid, "targets": [target], "aiGenerated": False, "approved": True})
    client.ctx.jobs.wait_idle(60)
    pub = client.get(f"/api/projects/{pid}/publications").json()[0]
    assert pub["status"] == "failed" and "Reconnect" in pub["error"]
    assert client.get("/api/accounts").json()[0]["status"] == "expired"
    fake.refresh_fails = False
    _connect(client, "google")
    assert client.post(f"/api/publications/{pub['id']}/retry").status_code == 200
    client.ctx.jobs.wait_idle(60)
    pub = client.get(f"/api/projects/{pid}/publications").json()
    assert len(pub) == 1 and pub[0]["status"] == "published" and pub[0]["attempts"] == 2
    assert fake.youtube_bodies[-1]["status"]["containsSyntheticMedia"] is False


def test_meta_connect_and_publish_reels_with_ai_flag(client, clips, fake):
    _, r = _connect(client, "meta")
    assert r.status_code == 200 and "Adora Page" in r.text and "@adora.ig" in r.text
    plats = {(a["platform"], a["id"]) for a in client.get("/api/accounts").json()}
    assert plats == {("facebook", "P1"), ("instagram", "IG1")}
    pid, eid = _exported(client, clips, vertical=True)
    targets = [{"platform": "facebook", "accountId": "P1", "metadata": {"title": "Dino", "description": "Watch #dino"}},
               {"platform": "instagram", "accountId": "IG1", "metadata": {"caption": "Dino time #dino", "shareToFeed": True}}]
    chk = client.post(f"/api/projects/{pid}/publish/check", json={"exportId": eid, "targets": targets}).json()
    assert not [i for items in chk["checks"].values() for i in items if i["level"] != "info"], chk
    r = client.post(f"/api/projects/{pid}/publish", json={"exportId": eid, "targets": targets, "aiGenerated": True, "approved": True})
    assert r.status_code == 200, r.text
    assert client.ctx.jobs.wait_idle(60)
    pubs = {p["platform"]: p for p in client.get(f"/api/projects/{pid}/publications").json()}
    assert pubs["facebook"]["status"] == "published", pubs["facebook"]["error"]
    assert pubs["instagram"]["status"] == "published", pubs["instagram"]["error"]
    assert pubs["facebook"]["remoteUrl"] == "https://www.facebook.com/reel/FV1"
    assert pubs["instagram"]["remoteUrl"] == "https://www.instagram.com/reel/abc/"
    assert fake.fb_finish["is_ai_generated"] == "true" and fake.fb_finish["video_state"] == "PUBLISHED"
    assert fake.ig_container_data["is_ai_generated"] == "true" and fake.ig_container_data["media_type"] == "REELS"
    assert fake.ig_container_data["upload_type"] == "resumable" and fake.ig_container_data["caption"] == "Dino time #dino"


def test_platform_limit_checks(client, clips, fake):
    _connect(client, "meta")
    pid, eid = _exported(client, clips)  # 16:9, 3 s
    client.ctx.db.execute("UPDATE exports SET duration=120 WHERE id=?", (eid,))
    targets = [{"platform": "facebook", "accountId": "P1", "metadata": {}},
               {"platform": "instagram", "accountId": "IG1", "metadata": {"caption": "#a " * 31}}]
    chk = client.post(f"/api/projects/{pid}/publish/check", json={"exportId": eid, "targets": targets}).json()["checks"]
    assert any("3 to 90 seconds" in i["message"] and i["level"] == "error" for i in chk["facebook"])
    assert any("9:16" in i["message"] and i["level"] == "warning" for i in chk["facebook"])
    assert any("30 hashtags" in i["message"] for i in chk["instagram"])
    r = client.post(f"/api/projects/{pid}/publish", json={"exportId": eid, "targets": targets, "aiGenerated": False, "approved": True})
    assert r.status_code == 422 and "Facebook" in r.json()["detail"]


def test_scrub_hides_tokens():
    from clipship.publish.http import scrub
    s = scrub("GET /x?access_token=EAAsecret&code=abc Authorization: Bearer ya29")
    assert "EAAsecret" not in s and "abc" not in s and "ya29" not in s
