from pathlib import Path

import pytest

from clipship.media.probe import MediaError, interpret


def _data(codec="h264", w=1920, h=1080, rate="24000/1001", dur="8.0", audio=True, pix="yuv420p", rotate=None):
    v = {"codec_type": "video", "codec_name": codec, "width": w, "height": h,
         "avg_frame_rate": rate, "pix_fmt": pix}
    if rotate is not None:
        v["side_data_list"] = [{"rotation": rotate}]
    streams = [v] + ([{"codec_type": "audio", "codec_name": "aac"}] if audio else [])
    return {"streams": streams, "format": {"duration": dur}}


def test_basic_fields():
    info = interpret(Path("Scene_1.mp4"), _data())
    assert (info.width, info.height, info.duration, info.has_audio) == (1920, 1080, 8.0, True)
    assert info.fps == pytest.approx(23.976, abs=0.001)
    assert info.needs_proxy is False


def test_no_audio_detected():
    assert interpret(Path("a.mp4"), _data(audio=False)).has_audio is False


def test_rotation_swaps_dimensions():
    info = interpret(Path("a.mov"), _data(w=1920, h=1080, rotate=-90))
    assert (info.width, info.height, info.rotation) == (1080, 1920, 270)


@pytest.mark.parametrize("name,codec,w,proxy", [
    ("a.mkv", "h264", 1280, True),     # MKV doesn't play in Safari
    ("a.mp4", "hevc", 1280, True),     # HEVC isn't universal
    ("a.mp4", "h264", 3840, True),     # 4K is too heavy for smooth preview
    ("a.webm", "vp9", 1280, False),
    ("a.mov", "prores", 1920, True),
])
def test_proxy_decision(name, codec, w, proxy):
    assert interpret(Path(name), _data(codec=codec, w=w, h=w * 9 // 16)).needs_proxy is proxy


def test_no_video_stream_error():
    with pytest.raises(MediaError, match="no video stream"):
        interpret(Path("song.mp4"), {"streams": [{"codec_type": "audio"}], "format": {"duration": "3"}})


def test_unknown_duration_error():
    with pytest.raises(MediaError, match="duration"):
        interpret(Path("x.mp4"), _data(dur="0"))
