from clipship.media import capabilities


def test_parse_encoders_and_filters(monkeypatch):
    enc = " V....D libx264              libx264 H.264\n A....D aac                  AAC\n"
    flt = " ... xfade             VV->V      Cross fade.\n T.C drawtext          V->V       Draw text.\n"
    monkeypatch.setattr(capabilities, "_run", lambda args: enc if "-encoders" in args else flt)
    assert {"libx264", "aac"} <= capabilities.list_encoders("ffmpeg")
    assert {"xfade", "drawtext"} <= capabilities.list_filters("ffmpeg")


def test_missing_ffmpeg_reports_not_ok():
    rep = capabilities.system_report("definitely-not-ffmpeg-xyz", "definitely-not-ffprobe-xyz")
    assert rep["ok"] is False
    assert rep["checks"][0]["name"] == "FFmpeg" and rep["checks"][0]["ok"] is False
