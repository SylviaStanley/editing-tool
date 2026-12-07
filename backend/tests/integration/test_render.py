"""Real FFmpeg renders: the output length must match the timeline exactly."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from clipship.core.ops import apply_operation
from clipship.core.timeline import empty_timeline
from clipship.media.capabilities import xfade_supports
from clipship.media.render_plan import OutputSpec, plan_render
from tests.conftest import make_clip, needs_ffmpeg

pytestmark = needs_ffmpeg
FAST = OutputSpec(resolution="360p", video_args=["-c:v", "libx264", "-preset", "ultrafast", "-crf", "35"],
                  audio_args=["-c:a", "aac", "-b:a", "96k"])


@pytest.fixture(scope="module")
def media(tmp_path_factory):
    d = tmp_path_factory.mktemp("render")
    m = {}
    for i, size in enumerate(["640x360", "640x360", "360x640"]):
        p = make_clip(d / f"c{i}.mp4", seconds=2.0, size=size, audio=i != 2)
        w, h = (int(x) for x in size.split("x"))
        m[f"m{i}"] = {"path": str(p), "duration": 2.0, "has_audio": i != 2, "width": w, "height": h, "fps": 24, "kind": "video"}
    song = d / "song.m4a"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=500:duration=8", "-c:a", "aac", str(song)], check=True)
    m["song"] = {"path": str(song), "duration": 8.0, "has_audio": True, "kind": "audio"}
    return m


def _render(t, media, tmp_path) -> tuple[float, float, int, int]:
    out = tmp_path / "out.mp4"
    plan = plan_render(t, media, out, FAST, tmp_path, zoom_supported=xfade_supports("ffmpeg", "zoomin"))
    for f, c in plan.text_files.items():
        Path(f).write_text(c)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", *plan.args], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    probe = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_entries",
                            "stream=codec_type,nb_read_frames,width,height:format=duration", "-of", "json", str(out)],
                           capture_output=True, text=True, check=True).stdout
    import json
    data = json.loads(probe)
    v = next(s for s in data["streams"] if s["codec_type"] == "video")
    fps = plan.fps
    return float(data["format"]["duration"]), int(v["nb_read_frames"]) / fps, v["width"], v["height"]


def _base(media, ids=("m0", "m1", "m2")):
    t, _ = apply_operation(empty_timeline(), media, "add_clips", {"mediaIds": list(ids)})
    return t


@pytest.mark.parametrize("mode", ["crossfade", "preserve", "cut"])
@pytest.mark.parametrize("kind", ["crossfade", "fade_black", "slide_left", "wipe", "dissolve"])
def test_transition_lengths(media, tmp_path, kind, mode):
    t = _base(media)
    t, _ = apply_operation(t, media, "set_all_transitions", {"transition": {"type": kind, "duration": 0.6, "audioMode": mode}})
    dur, vdur, w, h = _render(t, media, tmp_path)
    assert dur == pytest.approx(t["_total"], abs=0.08)
    assert vdur == pytest.approx(t["_total"], abs=0.1)


def test_everything_together(media, tmp_path):
    t = _base(media)
    ids = [c["id"] for c in t["tracks"]["video"]]
    for op, args in [
        ("set_speed", {"clipId": ids[0], "speed": 1.5}),
        ("add_freeze", {"clipId": ids[1], "at": 1.0, "duration": 0.7}),
        ("set_clip_props", {"clipId": ids[2], "props": {"rotate": 90, "crop": {"x": 0.1, "y": 0.1, "w": 0.7, "h": 0.7},
                                                      "color": {"brightness": 0.05, "temperature": -0.3}}}),
        ("set_all_clip_audio", {"props": {"denoise": "strong"}}),
        ("add_audio", {"mediaId": "song", "role": "music"}),
        ("add_text", {"kind": "title", "text": "It's 100% \"real\": a test, ok?", "start": 0, "duration": 1.5}),
        ("set_settings", {"settings": {"aspect": "1:1", "aspectMethod": "fit_blur", "normalizeLoudness": True}}),
        ("set_all_transitions", {"transition": {"type": "crossfade", "duration": 0.4}}),
    ]:
        t, _ = apply_operation(t, media, op, args)
    dur, vdur, w, h = _render(t, media, tmp_path)
    assert (w, h) == (360, 360)
    assert dur == pytest.approx(t["_total"], abs=0.08)
    assert vdur == pytest.approx(t["_total"], abs=0.1)


@pytest.mark.parametrize("method", ["crop", "fit_blur", "fit_color", "resize"])
def test_aspect_methods(media, tmp_path, method):
    t = _base(media, ("m0", "m2"))
    t, _ = apply_operation(t, media, "set_settings", {"settings": {"aspect": "9:16", "aspectMethod": method, "bgColor": "#112233"}})
    _, _, w, h = _render(t, media, tmp_path)
    assert (w, h) == (360, 640)


def test_zoom_when_supported(media, tmp_path):
    if not xfade_supports("ffmpeg", "zoomin"):
        pytest.skip("FFmpeg too old for zoomin")
    t = _base(media)
    t, _ = apply_operation(t, media, "set_all_transitions", {"transition": {"type": "zoom", "duration": 0.5}})
    dur, _, _, _ = _render(t, media, tmp_path)
    assert dur == pytest.approx(t["_total"], abs=0.08)


def test_muted_section_is_silent(media, tmp_path):
    t = _base(media, ids=("m0",))
    cid = t["tracks"]["video"][0]["id"]
    t, _ = apply_operation(t, media, "mute_range", {"ranges": [{"clipId": cid, "in": 0.5, "out": 1.5}]})
    out = tmp_path / "out.mp4"
    plan = plan_render(t, media, out, FAST, tmp_path, zoom_supported=False)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", *plan.args], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]

    def level(start: float) -> float:
        p = subprocess.run(["ffmpeg", "-hide_banner", "-ss", str(start), "-t", "0.3", "-i", str(out), "-af", "volumedetect",
                            "-f", "null", "-"], capture_output=True, text=True).stderr
        line = next(x for x in p.splitlines() if "max_volume" in x)
        return float(line.split("max_volume:")[1].split("dB")[0])

    assert level(0.9) < -60   # inside the muted section
    assert level(1.7) > -40   # sound is back afterwards
