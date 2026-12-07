import pytest

from clipship.core.scenes import SceneItem, parse_scene, validate


@pytest.mark.parametrize("name,expected", [
    ("Scene_1.mp4", 1), ("Scene_2.mp4", 2), ("Scene 3.mp4", 3), ("Scene4.mp4", 4),
    ("Scene_5_Dinosaur.mp4", 5), ("Laboratory_Scene_6.mp4", 6), ("Final_Escape_Scene_7.mp4", 7),
    ("SCENE_8.MOV", 8), ("scene-9.mkv", 9), ("Scene_10_1080p.mp4", 10), ("Scene_011.webm", 11),
    ("2026-12-05_Scene_12_4K.mp4", 12),
])
def test_valid_names(name, expected):
    assert parse_scene(name).number == expected


@pytest.mark.parametrize("name,problem", [
    ("Laboratory.mp4", "missing"), ("clip_1080p_2026.mp4", "missing"), ("Scenery_3.mp4", "missing"),
    ("MyScene_2.mp4", "missing"), ("Scene_0.mp4", "zero"), ("Scene_2_Scene_3.mp4", "multiple"),
    ("1.mp4", "missing"),
])
def test_invalid_names(name, problem):
    p = parse_scene(name)
    assert p.number is None and p.problem == problem


def _items(*names, overrides=None):
    overrides = overrides or {}
    out = []
    for i, n in enumerate(names):
        p = parse_scene(n)
        out.append(SceneItem(f"m{i}", n, p.number, overrides.get(n), p.problem))
    return out


def test_numeric_not_alphabetical_order():
    v = validate(_items("Scene_10.mp4", "Scene_2.mp4", "Scene_1.mp4", "Scene_3.mp4", "Scene_4.mp4", "Scene_5.mp4",
                        "Scene_6.mp4", "Scene_7.mp4", "Scene_8.mp4", "Scene_9.mp4"))
    assert v.ok
    assert v.order[:3] == ["m2", "m1", "m3"] and v.order[-1] == "m0"  # Scene 10 last


def test_spec_error_messages():
    v = validate(_items("Scene_1.mp4", "Scene_2.mp4", "Scene_4.mp4", "Scene_5.mp4", "Scene_5_alt.mp4", "Laboratory.mp4"))
    assert not v.ok and v.order == []
    assert "Scene 3 is missing." in v.errors
    assert any(e.startswith("Duplicate Scene 5 detected") for e in v.errors)
    assert "Scene number is missing from Laboratory.mp4." in v.errors


def test_must_begin_at_one():
    v = validate(_items("Scene_2.mp4", "Scene_3.mp4"))
    assert "Scene numbering must begin at 1." in v.errors
    assert "Scene 1 is missing." not in v.errors  # not reported twice


def test_override_fixes_problems_without_renaming():
    v = validate(_items("Scene_1.mp4", "Laboratory.mp4", overrides={"Laboratory.mp4": 2}))
    assert v.ok and v.order == ["m0", "m1"]


def test_empty():
    assert not validate([]).ok
