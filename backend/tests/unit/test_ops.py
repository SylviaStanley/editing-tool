import pytest

from clipship.core.ops import apply_operation
from clipship.core.timeline import TimelineError, clip_starts, empty_timeline, total_duration

MEDIA = {
    "a": {"duration": 5.0, "has_audio": True, "kind": "video"},
    "b": {"duration": 4.0, "has_audio": True, "kind": "video"},
    "c": {"duration": 2.0, "has_audio": False, "kind": "video"},
    "song": {"duration": 60.0, "has_audio": True, "kind": "audio"},
}


def run(t, op, **args):
    new, label = apply_operation(t, MEDIA, op, args)
    return new, label


@pytest.fixture()
def t3():
    t, _ = run(empty_timeline(), "add_clips", mediaIds=["a", "b", "c"])
    return t


def ids(t):
    return [c["id"] for c in t["tracks"]["video"]]


def test_add_and_total(t3):
    assert [c["mediaId"] for c in t3["tracks"]["video"]] == ["a", "b", "c"]
    assert t3["_total"] == 11.0
    assert t3["tracks"]["video"][2]["audio"]["muted"] is True  # clip without audio


def test_add_at_index(t3):
    t, _ = run(t3, "add_clips", mediaIds=["c"], index=0)
    assert t["tracks"]["video"][0]["mediaId"] == "c"


def test_reorder_and_move(t3):
    i = ids(t3)
    t, _ = run(t3, "reorder", clipIds=[i[2], i[0], i[1]])
    assert ids(t) == [i[2], i[0], i[1]]
    t, _ = run(t, "move_clip", clipId=i[2], toIndex=2)
    assert ids(t) == [i[0], i[1], i[2]]
    with pytest.raises(TimelineError):
        run(t3, "reorder", clipIds=i[:2])


def test_trim_limits(t3):
    i = ids(t3)
    t, _ = run(t3, "trim_clip", clipId=i[0], **{"in": 1.0, "out": 9.0})
    c = t["tracks"]["video"][0]
    assert (c["in"], c["out"]) == (1.0, 5.0)  # clamped to source length
    with pytest.raises(TimelineError):
        run(t3, "trim_clip", clipId=i[0], **{"in": 2.0, "out": 2.05})


def test_split(t3):
    i = ids(t3)
    t, _ = run(t3, "split_clip", clipId=i[0], at=2.0)
    a, b = t["tracks"]["video"][:2]
    assert (a["in"], a["out"], b["in"], b["out"]) == (0.0, 2.0, 2.0, 5.0)
    assert t["_total"] == 11.0
    with pytest.raises(TimelineError):
        run(t3, "split_clip", clipId=i[0], at=0.0)


def test_duplicate_and_remove(t3):
    i = ids(t3)
    t, _ = run(t3, "duplicate_clip", clipId=i[1])
    assert len(ids(t)) == 4 and t["tracks"]["video"][2]["mediaId"] == "b"
    t, _ = run(t, "remove_clip", clipId=i[1])
    assert len(ids(t)) == 3


def test_speed(t3):
    t, _ = run(t3, "set_speed", clipId=ids(t3)[0], speed=2)
    assert t["_total"] == 8.5
    with pytest.raises(TimelineError):
        run(t3, "set_speed", clipId=ids(t3)[0], speed=10)


def test_freeze_inside_clip_splits(t3):
    t, _ = run(t3, "add_freeze", clipId=ids(t3)[0], at=2.0, duration=1.5)
    kinds = [c["kind"] for c in t["tracks"]["video"]]
    assert kinds[:3] == ["video", "freeze", "video"]
    assert t["_total"] == 12.5


def test_transitions_clamped_and_last_cleared(t3):
    i = ids(t3)
    t, _ = run(t3, "set_all_transitions", transition={"type": "crossfade", "duration": 5})
    trs = [c["transitionOut"] for c in t["tracks"]["video"]]
    assert trs[2] is None
    assert trs[0]["duration"] == pytest.approx(0.45 * 4)   # min(5, 4)
    assert trs[1]["duration"] == pytest.approx(0.45 * 2)   # min(4, 2)
    assert t["_total"] == pytest.approx(11 - 1.8 - 0.9)
    with pytest.raises(TimelineError):
        run(t3, "set_transition", clipId=i[2], transition={"type": "crossfade"})
    with pytest.raises(TimelineError):
        run(t3, "set_transition", clipId=i[0], transition={"type": "spin"})


def test_preserve_mode_keeps_length(t3):
    t, _ = run(t3, "set_transition", clipId=ids(t3)[0], transition={"type": "wipe", "duration": 1, "audioMode": "preserve"})
    assert t["_total"] == 11.0
    assert clip_starts(t) == [0.0, 5.0, 9.0]


def test_remove_transition(t3):
    t, _ = run(t3, "set_all_transitions", transition={"type": "dissolve", "duration": 0.5})
    t, _ = run(t, "set_transition", clipId=ids(t)[0], transition=None)
    assert t["tracks"]["video"][0]["transitionOut"] is None
    t, _ = run(t, "set_all_transitions", transition={"type": "none"})
    assert all(c["transitionOut"] is None for c in t["tracks"]["video"])


def test_clip_props_validation(t3):
    i = ids(t3)
    t, _ = run(t3, "set_clip_props", clipId=i[0], props={"rotate": 90, "crop": {"x": 0.5, "y": 0, "w": 0.9, "h": 1}})
    c = t["tracks"]["video"][0]
    assert c["rotate"] == 90 and c["crop"]["w"] == 0.5  # clamped inside the frame
    with pytest.raises(TimelineError):
        run(t3, "set_clip_props", clipId=i[0], props={"rotate": 45})
    with pytest.raises(TimelineError):
        run(t3, "set_clip_props", clipId=i[0], props={"mediaId": "x"})


def test_audio_track_replace_mutes_and_restores(t3):
    t, _ = run(t3, "add_audio", mediaId="song", role="replace")
    assert all(c["audio"]["muted"] for c in t["tracks"]["video"])
    t, _ = run(t, "remove_audio", audioId=t["tracks"]["audio"][0]["id"])
    assert [c["audio"]["muted"] for c in t["tracks"]["video"]] == [False, False, True]
    with pytest.raises(TimelineError):
        run(t3, "add_audio", mediaId="c", role="music")  # a video without sound


def test_text_validation(t3):
    t, _ = run(t3, "add_text", kind="title", text="Hello", start=0, duration=2)
    assert t["tracks"]["text"][0]["style"]["size"] == 84
    with pytest.raises(TimelineError):
        run(t3, "add_text", kind="title", text="   ")
    with pytest.raises(TimelineError):
        run(t3, "add_text", kind="text", text="x", style={"color": "red"})


def test_unknown_op():
    with pytest.raises(TimelineError):
        apply_operation(empty_timeline(), MEDIA, "explode", {})


def test_purge_media(t3):
    t, _ = run(t3, "purge_media", mediaId="b")
    assert [c["mediaId"] for c in t["tracks"]["video"]] == ["a", "c"]


def test_total_matches_helper(t3):
    t, _ = run(t3, "set_all_transitions", transition={"type": "crossfade", "duration": 0.5, "audioMode": "cut"})
    assert total_duration(t) == t["_total"] == 10.0


def test_title_cards(t3):
    t, _ = run(t3, "add_title_card", position="start", text="The Escape", duration=2.5, bgColor="#101820")
    t, _ = run(t, "add_title_card", position="end", text="Thanks for watching", duration=2)
    kinds = [c["kind"] for c in t["tracks"]["video"]]
    assert kinds[0] == "card" and kinds[-1] == "card"
    assert t["_total"] == 15.5
    card = t["tracks"]["video"][0]
    t, _ = run(t, "update_card", clipId=card["id"], props={"text": "New", "style": {"size": 100}})
    assert t["tracks"]["video"][0]["style"]["size"] == 100
    with pytest.raises(TimelineError):
        run(t, "trim_clip", clipId=card["id"], **{"in": 0, "out": 1})
    with pytest.raises(TimelineError):
        run(t3, "add_title_card", text="  ")


def test_detach_audio(t3):
    first = ids(t3)[0]
    t, _ = run(t3, "set_transition", clipId=first, transition={"type": "crossfade", "duration": 1})
    t, _ = run(t, "detach_audio", clipId=ids(t)[1])
    item = t["tracks"]["audio"][0]
    assert item["mediaId"] == "b" and item["start"] == 4.0 and item["out"] == 4.0
    assert t["tracks"]["video"][1]["audio"]["muted"] is True
    with pytest.raises(TimelineError):
        run(t3, "detach_audio", clipId=ids(t3)[2])  # no sound


def test_mute_range_clamped_merged_and_unmuted(t3):
    a = ids(t3)[0]
    t, label = run(t3, "mute_range", ranges=[{"clipId": a, "in": 1.0, "out": 2.0}])
    assert label == "Mute section"
    t, _ = run(t, "mute_range", ranges=[{"clipId": a, "in": 1.5, "out": 9.0}])
    assert t["tracks"]["video"][0]["audio"]["muteRanges"] == [[1.0, 5.0]]
    t, _ = run(t, "unmute_range", ranges=[{"clipId": a, "in": 2.0, "out": 3.0}])
    assert t["tracks"]["video"][0]["audio"]["muteRanges"] == [[1.0, 2.0], [3.0, 5.0]]
    # Splitting keeps each half's own silent parts
    t, _ = run(t, "split_clip", clipId=a, at=2.5)
    assert t["tracks"]["video"][0]["audio"]["muteRanges"] == [[1.0, 2.0]]
    assert t["tracks"]["video"][1]["audio"]["muteRanges"] == [[3.0, 5.0]]
    t, _ = run(t, "unmute_range", ranges=[{"clipId": ids(t)[0]}])
    assert t["tracks"]["video"][0]["audio"]["muteRanges"] == []
    with pytest.raises(TimelineError):
        run(t3, "mute_range", ranges=[])


def test_delete_range_ripples(t3):
    a, b, c = ids(t3)
    total = total_duration(t3)
    # middle of a -> split, start of b -> trim, whole c -> removed
    t, label = run(t3, "delete_range", ranges=[{"clipId": a, "in": 1.0, "out": 2.0}, {"clipId": b, "in": 0, "out": 1.0},
                                               {"clipId": c, "whole": True}])
    assert label == "Delete section"
    v = t["tracks"]["video"]
    assert [(x["mediaId"], x["in"], x["out"]) for x in v] == [("a", 0, 1.0), ("a", 2.0, 5.0), ("b", 1.0, 4.0)]
    assert total_duration(t) == pytest.approx(total - 1 - 1 - 2)


def test_detach_keeps_muted_sections(t3):
    a = ids(t3)[0]
    t, _ = run(t3, "mute_range", ranges=[{"clipId": a, "in": 1.0, "out": 2.0}])
    t, _ = run(t, "detach_audio", clipId=a)
    item = t["tracks"]["audio"][0]
    assert item["muteRanges"] == [[1.0, 2.0]] and item["detachedFrom"] == a
    assert t["tracks"]["video"][0]["audio"]["muted"] is True
