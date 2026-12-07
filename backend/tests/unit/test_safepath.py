from pathlib import Path

import pytest

from clipship.core.safepath import UnsafePathError, ensure_within, ensure_writable, safe_filename


def test_inside_root_allowed(tmp_path):
    (tmp_path / "a").mkdir()
    assert ensure_within(tmp_path / "a" / "x.mp4", [tmp_path]) == (tmp_path / "a" / "x.mp4").resolve()


def test_traversal_blocked(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    with pytest.raises(UnsafePathError):
        ensure_within(str(root / ".." / "secret.mp4"), [root])


def test_symlink_escape_blocked(tmp_path):
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    (root / "link").symlink_to(outside, target_is_directory=True)
    with pytest.raises(UnsafePathError):
        ensure_writable(root / "link" / "file.mp4", [root])


def test_null_byte_and_empty_rejected(tmp_path):
    with pytest.raises(UnsafePathError):
        ensure_within("a\x00b", [tmp_path])
    with pytest.raises(UnsafePathError):
        ensure_within("", [tmp_path])


@pytest.mark.parametrize("raw,expected", [
    ("../../etc/passwd", "passwd"),
    ("C:\\Users\\x\\clip.mp4", "clip.mp4"),
    ('bad<>:"|?*name.mp4', "badname.mp4"),
    ("...", "file"),
])
def test_safe_filename(raw, expected):
    assert safe_filename(raw) == expected
