from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipship.config import Settings
from clipship.main import create_app

HAS_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None
needs_ffmpeg = pytest.mark.skipif(not HAS_FFMPEG, reason="FFmpeg not installed")
TOKEN = "test-token"


def make_clip(path: Path, seconds: float = 1.0, size: str = "320x240", vcodec: str = "libx264",
              audio: bool = True, extra: list[str] | None = None) -> Path:
    args = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"testsrc2=size={size}:rate=24:duration={seconds}"]
    if audio:
        args += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}"]
    args += ["-c:v", vcodec, "-pix_fmt", "yuv420p"]
    if audio:
        args += ["-c:a", "libopus" if path.suffix == ".webm" else "aac", "-shortest"]
    args += (extra or []) + [str(path)]
    subprocess.run(args, check=True)
    return path


@pytest.fixture(scope="session")
def clips(tmp_path_factory) -> dict[str, Path]:
    if not HAS_FFMPEG:
        return {}
    d = tmp_path_factory.mktemp("clips")
    out = {
        "mp4": make_clip(d / "Scene_1.mp4"),
        "mov": make_clip(d / "Scene 2.mov"),
        "mkv": make_clip(d / "Laboratory_Scene_3.mkv"),
        "webm": make_clip(d / "Scene4.webm", vcodec="libvpx-vp9"),
        "silent": make_clip(d / "silent.mp4", audio=False),
    }
    bad = d / "corrupt.mp4"
    bad.write_bytes(b"this is not a video" * 100)
    out["corrupt"] = bad
    (d / "notes.txt").write_text("hello")
    return out


@pytest.fixture()
def settings(tmp_path, clips) -> Settings:
    s = Settings()
    s.library = tmp_path / "library"
    s.token = TOKEN
    roots = [tmp_path]
    if clips:
        roots.append(next(iter(clips.values())).parent)
    s.browse_roots = roots
    return s


@pytest.fixture()
def client(settings):
    app = create_app(settings)
    with TestClient(app, headers={"x-clipship-token": TOKEN}) as c:
        c.ctx = app.state.ctx  # type: ignore[attr-defined]
        yield c


@pytest.fixture(autouse=True)
def memory_keyring():
    import keyring
    from keyring.backend import KeyringBackend

    store: dict = {}

    class Mem(KeyringBackend):
        priority = 10

        def get_password(self, service, username):
            return store.get((service, username))

        def set_password(self, service, username, password):
            store[(service, username)] = password

        def delete_password(self, service, username):
            from keyring.errors import PasswordDeleteError
            if (service, username) not in store:
                raise PasswordDeleteError(username)
            del store[(service, username)]

    previous = keyring.get_keyring()
    keyring.set_keyring(Mem())
    yield store
    keyring.set_keyring(previous)
