from __future__ import annotations

import io
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipship.main import create_app
from tests.conftest import TOKEN, needs_ffmpeg


def _new_project(client, name="Test"):
    r = client.post("/api/projects", json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()


# ---- security -------------------------------------------------------------
def test_token_required(settings):
    with TestClient(create_app(settings)) as c:
        assert c.get("/api/health").status_code == 200
        assert c.get("/api/projects").status_code == 401
        assert c.get("/api/projects", headers={"x-clipship-token": "wrong"}).status_code == 401
        assert c.get("/api/projects", headers={"x-clipship-token": TOKEN}).status_code == 200


def test_foreign_host_rejected(client):
    assert client.get("/api/projects", headers={"host": "evil.example.com"}).status_code == 403


def test_cors_foreign_origin_not_allowed(client):
    r = client.options("/api/projects", headers={
        "origin": "https://evil.example.com", "access-control-request-method": "POST"})
    assert r.headers.get("access-control-allow-origin") != "https://evil.example.com"


def test_fs_list_outside_roots_forbidden(client, tmp_path):
    assert client.get("/api/fs/list", params={"path": "/etc"}).status_code == 403
    assert client.get("/api/fs/list", params={"path": str(tmp_path / ".." / "..")}).status_code == 403


# ---- projects -------------------------------------------------------------
def test_project_lifecycle(client):
    p = _new_project(client, "Dino")
    pid = p["id"]
    assert client.patch(f"/api/projects/{pid}", json={"name": "Dino 2"}).json()["name"] == "Dino 2"
    assert client.post(f"/api/projects/{pid}/save").json()["dirty"] is False
    dup = client.post(f"/api/projects/{pid}/duplicate").json()
    assert dup["name"] == "Dino 2 (copy)" and dup["id"] != pid
    assert client.delete(f"/api/projects/{pid}").status_code == 204
    assert client.get(f"/api/projects/{pid}").status_code == 404
    assert [x["id"] for x in client.get("/api/projects").json()] == [dup["id"]]


def test_rename_validation(client):
    pid = _new_project(client)["id"]
    assert client.patch(f"/api/projects/{pid}", json={"name": "   "}).status_code == 422


# ---- media ----------------------------------------------------------------
@needs_ffmpeg
def test_fs_list_shows_only_videos(client, clips):
    folder = clips["mp4"].parent
    data = client.get("/api/fs/list", params={"path": str(folder)}).json()
    names = {f["name"] for f in data["files"]}
    assert "Scene_1.mp4" in names and "notes.txt" not in names


@needs_ffmpeg
def test_import_in_place_inspects_and_derives(client, clips):
    pid = _new_project(client)["id"]
    before = {p: p.stat().st_mtime for p in clips.values()}
    r = client.post(f"/api/projects/{pid}/media/import",
                    json={"paths": [str(clips[k]) for k in ("mp4", "mov", "mkv", "webm", "silent")]}).json()
    assert r["errors"] == []
    by_name = {m["name"]: m for m in r["imported"]}
    m = by_name["Scene_1.mp4"]
    assert (m["width"], m["height"], m["has_audio"], m["imported_copy"]) == (320, 240, True, False)
    assert m["fps"] == pytest.approx(24)
    assert m["duration"] == pytest.approx(1.0, abs=0.1)
    assert by_name["silent.mp4"]["has_audio"] is False
    assert by_name["Laboratory_Scene_3.mkv"]["needs_proxy"] is True
    assert by_name["Scene4.webm"]["needs_proxy"] is False

    assert client.ctx.jobs.wait_idle(60)
    media = {x["name"]: x for x in client.get(f"/api/projects/{pid}/media").json()}
    assert all(x["status"] == "ready" and x["has_thumb"] and x["preview_ready"] for x in media.values()), media
    # Originals untouched (non-destructive).
    assert {p: p.stat().st_mtime for p in clips.values()} == before

    mid = media["Scene_1.mp4"]["id"]
    t = client.get(f"/api/media/{mid}/thumb")
    assert t.status_code == 200 and t.content[:2] == b"\xff\xd8"
    # Range request for seeking.
    rng = client.get(f"/api/media/{mid}/play", headers={"range": "bytes=0-99"})
    assert rng.status_code == 206 and len(rng.content) == 100
    # MKV plays through its preview copy.
    mkv = client.get(f"/api/media/{media['Laboratory_Scene_3.mkv']['id']}/play")
    assert mkv.status_code == 200 and mkv.headers["content-type"] == "video/mp4"


@needs_ffmpeg
def test_import_errors_are_meaningful(client, clips):
    pid = _new_project(client)["id"]
    r = client.post(f"/api/projects/{pid}/media/import", json={"paths": [
        str(clips["corrupt"]), str(clips["mp4"].parent / "notes.txt"), str(clips["mp4"].parent / "nope.mp4")]}).json()
    msgs = " | ".join(e["error"] for e in r["errors"])
    assert r["imported"] == [] and len(r["errors"]) == 3
    assert "corrupt.mp4 could not be read" in msgs
    assert "notes.txt is not a supported video" in msgs
    assert "nope.mp4 could not be found" in msgs


@needs_ffmpeg
def test_duplicate_import_rejected(client, clips):
    pid = _new_project(client)["id"]
    client.post(f"/api/projects/{pid}/media/import", json={"paths": [str(clips["mp4"])]})
    r = client.post(f"/api/projects/{pid}/media/import", json={"paths": [str(clips["mp4"])]}).json()
    assert "already in this project" in r["errors"][0]["error"]


@needs_ffmpeg
def test_import_folder(client, clips):
    pid = _new_project(client)["id"]
    r = client.post(f"/api/projects/{pid}/media/import-folder", json={"folder": str(clips["mp4"].parent)}).json()
    assert len(r["imported"]) == 5
    assert "notes.txt" in r["skipped"]
    assert any("corrupt.mp4" in e["file"] for e in r["errors"])


def test_import_outside_roots_rejected(client):
    pid = _new_project(client)["id"]
    r = client.post(f"/api/projects/{pid}/media/import", json={"paths": ["/etc/hosts"]}).json()
    assert r["imported"] == [] and "outside the folders" in r["errors"][0]["error"]


@needs_ffmpeg
def test_upload_copies_into_project_and_delete_cleans_up(client, clips, settings):
    pid = _new_project(client)["id"]
    data = clips["mp4"].read_bytes()
    r = client.post(f"/api/projects/{pid}/media/upload",
                    files={"file": ("../../evil/Scene_9.mp4", io.BytesIO(data), "video/mp4")})
    assert r.status_code == 200, r.text
    m = r.json()
    stored = Path(m["path"])
    assert m["imported_copy"] is True and stored.name == "Scene_9.mp4"
    assert stored.parent == (settings.projects_dir / pid / "imported").resolve()
    client.ctx.jobs.wait_idle(60)
    assert client.delete(f"/api/media/{m['id']}").status_code == 204
    assert not stored.exists()
    assert clips["mp4"].exists()


def test_upload_rejects_unsupported(client):
    pid = _new_project(client)["id"]
    r = client.post(f"/api/projects/{pid}/media/upload", files={"file": ("x.txt", io.BytesIO(b"hi"), "text/plain")})
    assert r.status_code == 422 and "not a supported file" in r.json()["detail"]


@needs_ffmpeg
def test_delete_project_never_touches_sources(client, clips):
    pid = _new_project(client)["id"]
    client.post(f"/api/projects/{pid}/media/import", json={"paths": [str(clips["mp4"])]})
    client.ctx.jobs.wait_idle(60)
    assert client.delete(f"/api/projects/{pid}").status_code == 204
    assert clips["mp4"].exists()


@needs_ffmpeg
def test_missing_source_flagged(client, clips, tmp_path):
    src = tmp_path / "Scene_7.mp4"
    shutil.copy(clips["mp4"], src)
    pid = _new_project(client)["id"]
    client.post(f"/api/projects/{pid}/media/import", json={"paths": [str(src)]})
    client.ctx.jobs.wait_idle(60)
    src.unlink()
    client.get(f"/api/projects/{pid}")
    m = client.get(f"/api/projects/{pid}/media").json()[0]
    assert m["status"] == "missing"


@needs_ffmpeg
def test_cancel_job(client, clips, tmp_path):
    from tests.conftest import make_clip
    big = make_clip(tmp_path / "long.mkv", seconds=30, size="1280x720")
    pid = _new_project(client)["id"]
    m = client.post(f"/api/projects/{pid}/media/import", json={"paths": [str(big)]}).json()["imported"][0]
    import time
    job = None
    for _ in range(100):
        jobs = client.get("/api/jobs", params={"project_id": pid, "active": True}).json()
        if jobs:
            job = jobs[0]
            break
        time.sleep(0.05)
    assert job is not None
    client.post(f"/api/jobs/{job['id']}/cancel")
    assert client.ctx.jobs.wait_idle(30)
    final = client.get("/api/jobs", params={"project_id": pid}).json()[0]
    assert final["status"] in ("cancelled", "done")


def test_fs_roots_only_lists_allowed_locations(client, settings):
    roots = client.get("/api/fs/roots").json()["roots"]
    for r in roots:
        assert client.get("/api/fs/list", params={"path": r["path"]}).status_code == 200
