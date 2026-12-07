import subprocess

import pytest

from tests.conftest import make_clip, needs_ffmpeg

pytestmark = needs_ffmpeg


@pytest.fixture()
def scene_folder(tmp_path):
    d = tmp_path / "gemini"
    d.mkdir()
    for name in ["Scene_10.mp4", "Scene_2.mp4", "Scene_1.mp4", "Scene 3.mov"] + [f"Scene_{i}_x.mp4" for i in range(4, 10)]:
        make_clip(d / name, seconds=1.0)
    return d


def _project(client):
    return client.post("/api/projects", json={"name": "Auto"}).json()["id"]


def test_autoedit_happy_path(client, scene_folder):
    pid = _project(client)
    client.post(f"/api/projects/{pid}/media/import-folder", json={"folder": str(scene_folder)})
    client.ctx.jobs.wait_idle(120)
    scan = client.get(f"/api/projects/{pid}/autoedit/scan").json()
    assert scan["ok"], scan["errors"]
    assert [i["scene"] for i in scan["items"]] == list(range(1, 11))
    media = client.get(f"/api/projects/{pid}/media").json()
    assert {m["name"]: m["scene_no"] for m in media}["Scene_10.mp4"] == 10
    p = client.post(f"/api/projects/{pid}/autoedit/build", json={
        "transition": {"type": "crossfade", "duration": 0.3, "audioMode": "crossfade"},
        "enhancements": {"normalizeLoudness": True, "denoise": "light"}}).json()
    names = {m["id"]: m["name"] for m in media}
    order = [names[c["mediaId"]] for c in p["timeline"]["tracks"]["video"]]
    assert order[0] == "Scene_1.mp4" and order[1] == "Scene_2.mp4" and order[-1] == "Scene_10.mp4"
    assert all(c["transitionOut"]["type"] == "crossfade" for c in p["timeline"]["tracks"]["video"][:-1])
    assert p["timeline"]["settings"]["normalizeLoudness"] is True
    assert p["timeline"]["tracks"]["video"][0]["audio"]["denoise"] == "light"
    # Never exports or publishes on its own
    assert client.get("/api/jobs", params={"project_id": pid, "active": True}).json() == []


def test_autoedit_validation_and_fix(client, scene_folder):
    (scene_folder / "Scene_5_x.mp4").rename(scene_folder / "Laboratory.mp4")
    make_clip(scene_folder / "Scene_2_dup.mp4", seconds=1.0)
    pid = _project(client)
    client.post(f"/api/projects/{pid}/media/import-folder", json={"folder": str(scene_folder)})
    scan = client.get(f"/api/projects/{pid}/autoedit/scan").json()
    assert not scan["ok"]
    assert "Scene 5 is missing." in scan["errors"]
    assert "Scene number is missing from Laboratory.mp4." in scan["errors"]
    assert any("Duplicate Scene 2 detected" in e for e in scan["errors"])
    r = client.post(f"/api/projects/{pid}/autoedit/build", json={})
    assert r.status_code == 422

    ids = {i["name"]: i["mediaId"] for i in scan["items"]}
    client.post(f"/api/projects/{pid}/autoedit/scene", json={"mediaId": ids["Laboratory.mp4"], "scene": 5})
    scan = client.post(f"/api/projects/{pid}/autoedit/scene", json={"mediaId": ids["Scene_2_dup.mp4"], "scene": 11}).json()
    assert scan["ok"], scan["errors"]
    assert (scene_folder / "Laboratory.mp4").exists()  # never renamed
    p = client.post(f"/api/projects/{pid}/autoedit/build", json={}).json()
    assert len(p["timeline"]["tracks"]["video"]) == 11


def test_analysis_tools(client, tmp_path):
    d = tmp_path / "an"
    d.mkdir()
    loud = make_clip(d / "loud.mp4", seconds=2)
    quiet = d / "quiet.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=24:duration=2",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-filter:a", "volume=0.1",
                    "-vf", "eq=brightness=-0.3", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                    str(quiet)], check=True)
    gap = d / "gap.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=24:duration=3",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-af", "volume=enable='between(t,1,2.2)':volume=0",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(gap)], check=True)
    pid = _project(client)
    r = client.post(f"/api/projects/{pid}/media/import", json={"paths": [str(loud), str(quiet), str(gap)]}).json()
    mids = [m["id"] for m in r["imported"]]
    client.post(f"/api/projects/{pid}/ops", json={"op": "add_clips", "args": {"mediaIds": mids}})
    p = client.post(f"/api/projects/{pid}/analysis/volume-match").json()
    vols = [c["audio"]["volume"] for c in p["timeline"]["tracks"]["video"]]
    assert vols[1] > 2 * vols[0]  # quiet clip boosted relative to loud one
    p = client.post(f"/api/projects/{pid}/analysis/color-match", json={}).json()
    assert p["timeline"]["tracks"]["video"][1]["color"]["brightness"] > 0.05  # dark clip brightened
    assert client.post(f"/api/projects/{pid}/undo").json()["timeline"]["tracks"]["video"][1]["color"]["brightness"] == 0
    sil = client.get(f"/api/projects/{pid}/analysis/silence").json()
    gaps = [s for s in sil if s["clipIndex"] == 2]
    assert len(gaps) == 1 and gaps[0]["start"] == pytest.approx(4 + 1.0, abs=0.2)
