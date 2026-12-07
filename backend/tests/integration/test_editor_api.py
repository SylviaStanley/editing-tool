from tests.conftest import needs_ffmpeg

pytestmark = needs_ffmpeg


def _setup(client, clips):
    pid = client.post("/api/projects", json={"name": "Edit"}).json()["id"]
    r = client.post(f"/api/projects/{pid}/media/import", json={"paths": [str(clips["mp4"]), str(clips["mov"])]}).json()
    client.ctx.jobs.wait_idle(60)
    return pid, [m["id"] for m in r["imported"]]


def test_ops_undo_redo_and_preview(client, clips):
    pid, mids = _setup(client, clips)
    p = client.post(f"/api/projects/{pid}/ops", json={"op": "add_clips", "args": {"mediaIds": mids}}).json()
    assert len(p["timeline"]["tracks"]["video"]) == 2 and p["duration"] > 1.5
    c0 = p["timeline"]["tracks"]["video"][0]["id"]
    p = client.post(f"/api/projects/{pid}/ops", json={"op": "set_transition",
                    "args": {"clipId": c0, "transition": {"type": "crossfade", "duration": 0.3}}}).json()
    assert p["timeline"]["tracks"]["video"][0]["transitionOut"]["type"] == "crossfade"
    assert p["can_undo"] is True

    # Invalid edits give a clear 422 and change nothing.
    bad = client.post(f"/api/projects/{pid}/ops", json={"op": "set_speed", "args": {"clipId": c0, "speed": 99}})
    assert bad.status_code == 422 and "Speed" in bad.json()["detail"]

    u = client.post(f"/api/projects/{pid}/undo").json()
    assert u["timeline"]["tracks"]["video"][0]["transitionOut"] is None
    r = client.post(f"/api/projects/{pid}/redo").json()
    assert r["timeline"]["tracks"]["video"][0]["transitionOut"] is not None

    pv = client.post(f"/api/projects/{pid}/preview", json={"kind": "project"}).json()
    assert pv["jobId"] and not pv["ready"]
    assert client.ctx.jobs.wait_idle(120)
    again = client.post(f"/api/projects/{pid}/preview", json={"kind": "project"}).json()
    assert again["ready"] and again["previewId"] == pv["previewId"]  # cached
    play = client.get(f"/api/previews/{pv['previewId']}/play")
    assert play.status_code == 200 and play.headers["content-type"] == "video/mp4"

    tp = client.post(f"/api/projects/{pid}/preview", json={"kind": "transition", "clipId": c0}).json()
    assert client.ctx.jobs.wait_idle(120)
    assert client.get(f"/api/previews/{tp['previewId']}/play").status_code == 200


def test_removing_media_removes_its_clips(client, clips):
    pid, mids = _setup(client, clips)
    client.post(f"/api/projects/{pid}/ops", json={"op": "add_clips", "args": {"mediaIds": mids}})
    assert client.delete(f"/api/media/{mids[0]}").status_code == 204
    p = client.get(f"/api/projects/{pid}").json()
    assert [c["mediaId"] for c in p["timeline"]["tracks"]["video"]] == [mids[1]]


def test_preview_path_rejects_traversal(client):
    assert client.get("/api/previews/..%2F..%2Fetc/play").status_code == 404


def test_clear_timeline_and_remove_all_media_keep_originals(client, clips):
    pid, mids = _setup(client, clips)
    client.post(f"/api/projects/{pid}/ops", json={"op": "add_clips", "args": {"mediaIds": mids}})
    p = client.post(f"/api/projects/{pid}/ops", json={"op": "clear_timeline"}).json()
    assert p["timeline"]["tracks"]["video"] == []
    p = client.post(f"/api/projects/{pid}/undo").json()
    assert len(p["timeline"]["tracks"]["video"]) == 2
    r = client.delete(f"/api/projects/{pid}/media").json()
    assert r["removed"] == 2
    assert client.get(f"/api/projects/{pid}/media").json() == []
    assert client.get(f"/api/projects/{pid}").json()["timeline"]["tracks"]["video"] == []
    assert clips["mp4"].exists() and clips["mov"].exists()
