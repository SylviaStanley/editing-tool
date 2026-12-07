import json

import pytest

from clipship.core.projects import NotFound, ProjectService, HISTORY_LIMIT
from clipship.core.timeline import empty_timeline
from clipship.store.db import Database


@pytest.fixture()
def svc(tmp_path):
    db = Database(tmp_path / "t.db")
    db.migrate()
    return ProjectService(db, tmp_path / "projects")


def _tl(n):
    t = empty_timeline()
    t["tracks"]["text"] = [{"id": f"t{n}"}]
    return t


def test_create_and_rename(svc):
    p = svc.create("  My   Dino  Short ")
    assert p["name"] == "My Dino Short"
    assert svc.rename(p["id"], "Renamed")["name"] == "Renamed"
    assert [x["id"] for x in svc.list()] == [p["id"]]


@pytest.mark.parametrize("bad", ["", "   ", "x" * 121])
def test_invalid_names(svc, bad):
    with pytest.raises(ValueError):
        svc.create(bad)


def test_autosave_undo_redo(svc):
    p = svc.create("A")
    svc.commit_timeline(p["id"], _tl(1), "one")
    svc.commit_timeline(p["id"], _tl(2), "two")
    assert svc.undo(p["id"])["timeline"]["tracks"]["text"][0]["id"] == "t1"
    r = svc.redo(p["id"])
    assert r["timeline"]["tracks"]["text"][0]["id"] == "t2" and not r["can_redo"]
    # New edit after undo drops the redo branch.
    svc.undo(p["id"])
    after = svc.commit_timeline(p["id"], _tl(3), "three")
    assert after["can_redo"] is False and after["can_undo"] is True


def test_save_and_restore(svc):
    p = svc.create("A")
    svc.commit_timeline(p["id"], _tl(1), "one")
    saved = svc.save(p["id"])
    assert saved["dirty"] is False
    svc.commit_timeline(p["id"], _tl(2), "two")
    assert svc.get(p["id"])["dirty"] is True
    restored = svc.restore_saved(p["id"])
    assert restored["timeline"]["tracks"]["text"][0]["id"] == "t1" and restored["dirty"] is False
    # Restore itself is undoable.
    assert svc.undo(p["id"])["timeline"]["tracks"]["text"][0]["id"] == "t2"


def test_history_is_bounded_but_keeps_checkpoint(svc):
    p = svc.create("A")
    svc.save(p["id"])  # checkpoint at rev 0
    for i in range(HISTORY_LIMIT + 20):
        svc.commit_timeline(p["id"], _tl(i), "e")
    revs = svc.db.query("SELECT rev FROM revisions WHERE project_id=?", (p["id"],))
    assert len(revs) <= HISTORY_LIMIT + 1
    assert any(r["rev"] == 0 for r in revs)


def test_invalid_timeline_rejected(svc):
    p = svc.create("A")
    with pytest.raises(ValueError):
        svc.commit_timeline(p["id"], {"schemaVersion": 99}, "bad")


def test_delete(svc, tmp_path):
    p = svc.create("A")
    svc.delete(p["id"], [tmp_path])
    with pytest.raises(NotFound):
        svc.get(p["id"])
    assert not (tmp_path / "projects" / p["id"]).exists()
