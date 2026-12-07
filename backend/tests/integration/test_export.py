import json
import subprocess
from pathlib import Path

from tests.conftest import needs_ffmpeg

pytestmark = needs_ffmpeg


def _setup(client, clips, keys=("mp4", "mov")):
    pid = client.post("/api/projects", json={"name": "My: Video/Export"}).json()["id"]
    r = client.post(f"/api/projects/{pid}/media/import", json={"paths": [str(clips[k]) for k in keys]}).json()
    client.ctx.jobs.wait_idle(60)
    mids = [m["id"] for m in r["imported"]]
    client.post(f"/api/projects/{pid}/ops", json={"op": "add_clips", "args": {"mediaIds": mids}})
    return pid, mids


def _probe(p):
    return json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                                      "stream=codec_name,codec_type,width,height,profile:format=duration",
                                      "-of", "json", str(p)], capture_output=True, text=True, check=True).stdout)


def _job(client, job_id):
    assert client.ctx.jobs.wait_idle(180)
    return client.ctx.db.one("SELECT status, error, output FROM jobs WHERE id=?", (job_id,))


def test_full_export_writes_valid_mp4_without_overwriting(client, clips, tmp_path):
    pid, _ = _setup(client, clips)
    est = client.get(f"/api/projects/{pid}/export/estimate", params={"quality": "medium"}).json()
    assert est["fastPath"] is False and est["bytes"] > 0 and est["width"] == 320 and est["height"] == 240
    assert est["defaultName"] == "My Video Export"
    assert est["capped"] is True and est["options"]["high"]["height"] == 240  # never upscaled past 320x240 sources

    out = tmp_path / "out"
    out.mkdir()
    r = client.post(f"/api/projects/{pid}/export", json={"quality": "medium", "folder": str(out), "filename": "../evil/Final cut.mp4"}).json()
    assert r["fileName"] == "Final cut.mp4" and Path(r["path"]).parent == out
    job = _job(client, r["jobId"])
    assert job["status"] == "done", job["error"]
    data = _probe(r["path"])
    kinds = {s["codec_type"]: s for s in data["streams"]}
    assert kinds["video"]["codec_name"] == "h264" and kinds["audio"]["codec_name"] == "aac"
    assert abs(float(data["format"]["duration"]) - 2.0) < 0.2
    assert not list(out.glob(".*part*"))  # temp file cleaned up

    # Exporting again never overwrites: a numbered name is chosen
    r2 = client.post(f"/api/projects/{pid}/export", json={"quality": "low", "folder": str(out), "filename": "Final cut"}).json()
    assert r2["fileName"] == "Final cut (2).mp4"
    assert _job(client, r2["jobId"])["status"] == "done"
    lst = client.get(f"/api/projects/{pid}/exports").json()
    assert {e["fileName"] for e in lst} == {"Final cut.mp4", "Final cut (2).mp4"} and all(e["exists"] for e in lst)
    play = client.get(f"/api/exports/{lst[0]['id']}/play")
    assert play.status_code == 200 and play.headers["content-type"] == "video/mp4"


def test_untouched_single_clip_uses_stream_copy(client, clips):
    pid, _ = _setup(client, clips, keys=("mp4",))
    est = client.get(f"/api/projects/{pid}/export/estimate").json()
    assert est["fastPath"] is True
    r = client.post(f"/api/projects/{pid}/export", json={}).json()
    assert r["fastPath"] and Path(r["path"]).parent == client.ctx.settings.exports_dir
    assert _job(client, r["jobId"])["status"] == "done"
    assert abs(float(_probe(r["path"])["format"]["duration"]) - 1.0) < 0.15
    # Any edit turns the fast path off.
    clip = client.get(f"/api/projects/{pid}").json()["timeline"]["tracks"]["video"][0]
    client.post(f"/api/projects/{pid}/ops", json={"op": "rotate_clip", "args": {"clipId": clip["id"]}})
    assert client.get(f"/api/projects/{pid}/export/estimate").json()["fastPath"] is False


def test_export_rejects_bad_folders_and_empty_timeline(client, clips):
    pid = client.post("/api/projects", json={"name": "Empty"}).json()["id"]
    r = client.post(f"/api/projects/{pid}/export", json={})
    assert r.status_code == 422 and "timeline" in r.json()["detail"]
    pid, _ = _setup(client, clips, keys=("mp4",))
    r = client.post(f"/api/projects/{pid}/export", json={"folder": "/etc"})
    assert r.status_code == 422 and "outside" in r.json()["detail"]
    r = client.post(f"/api/projects/{pid}/export", json={"quality": "ultra"})
    assert r.status_code == 422


def test_export_never_overwrites_a_source_file(client, clips):
    pid, _ = _setup(client, clips, keys=("mp4",))
    src = clips["mp4"]
    before = src.stat().st_mtime
    r = client.post(f"/api/projects/{pid}/export", json={"folder": str(src.parent), "filename": src.name}).json()
    assert r["fileName"] == "Scene_1 (2).mp4"
    assert _job(client, r["jobId"])["status"] == "done"
    assert src.stat().st_mtime == before
    Path(r["path"]).unlink()
