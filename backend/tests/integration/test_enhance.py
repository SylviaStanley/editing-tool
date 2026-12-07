import subprocess
from pathlib import Path

from tests.conftest import make_clip, needs_ffmpeg

pytestmark = needs_ffmpeg


def _wav(path: Path, seconds=6, freq=300):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={seconds}", str(path)], check=True)
    return path


def test_audio_import_music_card_subtitles_and_render(client, tmp_path, settings):
    d = tmp_path / "enh"
    d.mkdir()
    v1, v2 = make_clip(d / "Scene_1.mp4", seconds=2), make_clip(d / "Scene_2.mp4", seconds=2)
    song = _wav(d / "song.wav")
    narr = _wav(d / "voice.mp3", seconds=3, freq=600)
    (d / "notes.txt").write_text("x")
    pid = client.post("/api/projects", json={"name": "Enh"}).json()["id"]
    r = client.post(f"/api/projects/{pid}/media/import", json={"paths": [str(v1), str(v2), str(song), str(narr)]}).json()
    assert r["errors"] == []
    by = {m["name"]: m for m in r["imported"]}
    assert by["song.wav"]["kind"] == "audio" and by["song.wav"]["duration"] == 6.0
    assert client.get(f"/api/media/{by['song.wav']['id']}/play").status_code == 200
    listing = client.get("/api/fs/list", params={"path": str(d), "kind": "audio"}).json()
    assert {f["name"] for f in listing["files"]} == {"song.wav", "voice.mp3"}
    client.ctx.jobs.wait_idle(60)

    def op(name, **args):
        res = client.post(f"/api/projects/{pid}/ops", json={"op": name, "args": args})
        assert res.status_code == 200, res.text
        return res.json()

    p = op("add_clips", mediaIds=[by["Scene_1.mp4"]["id"], by["Scene_2.mp4"]["id"]])
    p = op("add_audio", mediaId=by["song.wav"]["id"], role="music")
    assert p["timeline"]["tracks"]["audio"][0]["duck"] is True
    p = op("add_audio", mediaId=by["voice.mp3"]["id"], role="narration")
    p = op("add_title_card", position="start", text="Opening", duration=1.5)
    p = op("add_title_card", position="end", text="The end", duration=1)
    p = op("set_settings", settings={"aspect": "9:16", "aspectMethod": "fit_color", "bgColor": "#202020"})
    srt = "1\n00:00:00,500 --> 00:00:02,000\nHello\n\n2\n00:00:02,500 --> 00:00:04,000\nWorld\n"
    p = client.post(f"/api/projects/{pid}/subtitles/srt", json={"content": srt}).json()
    assert [x["text"] for x in p["timeline"]["tracks"]["text"] if x["kind"] == "subtitle"] == ["Hello", "World"]
    assert "Hello" in client.get(f"/api/projects/{pid}/subtitles/srt").text
    assert p["duration"] == 6.5

    pv = client.post(f"/api/projects/{pid}/preview", json={"kind": "project"}).json()
    assert client.ctx.jobs.wait_idle(120)
    jobs = client.get("/api/jobs", params={"project_id": pid}).json()
    assert jobs[0]["status"] == "done", jobs[0]
    out = client.ctx.editor.preview_path(pv["previewId"])
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                               capture_output=True, text=True).stdout)
    assert abs(dur - 6.5) < 0.1


def test_noise_compare(client, tmp_path):
    v = make_clip(tmp_path / "noisy.mp4", seconds=2)
    pid = client.post("/api/projects", json={"name": "N"}).json()["id"]
    mid = client.post(f"/api/projects/{pid}/media/import", json={"paths": [str(v)]}).json()["imported"][0]["id"]
    clip = client.post(f"/api/projects/{pid}/ops", json={"op": "add_clips", "args": {"mediaIds": [mid]}}).json()["timeline"]["tracks"]["video"][0]
    a = client.post(f"/api/projects/{pid}/audio-compare", json={"clipId": clip["id"], "denoise": None}).json()
    b = client.post(f"/api/projects/{pid}/audio-compare", json={"clipId": clip["id"], "denoise": "strong"}).json()
    assert a["audioId"] != b["audioId"]
    for x in (a, b):
        r = client.get(f"/api/audio-previews/{x['audioId']}/play")
        assert r.status_code == 200 and len(r.content) > 1000
