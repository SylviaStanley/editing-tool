"""Timeline operations. Every edit in the app is one of these.

`apply_operation(timeline, media, op, args)` is pure: it returns a new normalised timeline
and a human-readable label for the undo history. A future AI assistant would propose the
same operations through the same API.
"""
from __future__ import annotations

import copy
from typing import Any, Callable

from clipship.core.timeline import (
    DEFAULT_TRANSITION_DURATION, MIN_CLIP, TimelineError, clip_duration, default_text_style,
    new_card, new_clip, new_freeze, new_id, normalise,
)

Media = dict[str, dict]
OpFn = Callable[[dict, Media, dict], str]
_OPS: dict[str, OpFn] = {}


def op(name: str):
    def deco(fn: OpFn) -> OpFn:
        _OPS[name] = fn
        return fn
    return deco


def available_ops() -> list[str]:
    return sorted(_OPS)


def apply_operation(timeline: dict, media: Media, name: str, args: dict | None) -> tuple[dict, str]:
    fn = _OPS.get(name)
    if fn is None:
        raise TimelineError(f"Unknown operation: {name}")
    t = copy.deepcopy(timeline)
    t.pop("_total", None)
    label = fn(t, media, args or {})
    return normalise(t, media), label


# ---- helpers -----------------------------------------------------------------
def _clips(t: dict) -> list[dict]:
    return t["tracks"]["video"]


def _find(t: dict, clip_id: Any) -> tuple[int, dict]:
    for i, c in enumerate(_clips(t)):
        if c["id"] == clip_id:
            return i, c
    raise TimelineError("That clip is no longer on the timeline.")


def _find_item(items: list[dict], item_id: Any, what: str) -> tuple[int, dict]:
    for i, x in enumerate(items):
        if x["id"] == item_id:
            return i, x
    raise TimelineError(f"That {what} no longer exists.")


def _media(media: Media, mid: Any, kind: str = "video") -> dict:
    m = media.get(mid)
    if m is None:
        raise TimelineError("That file is not in this project.")
    if kind == "audio" and m.get("kind", "video") == "video" and m.get("has_audio"):
        pass  # a video's own soundtrack can be used as an audio item
    elif m.get("kind", "video") != kind:
        raise TimelineError(f"That file is not a {kind} file.")
    if m.get("status") in ("error", "missing"):
        raise TimelineError("That file can't be used: it is missing or damaged.")
    return m


# ---- arrange -------------------------------------------------------------------
@op("add_clips")
def _add_clips(t, media, a):
    ids = a.get("mediaIds") or []
    if not ids:
        raise TimelineError("Choose at least one video to add.")
    index = a.get("index")
    clips = _clips(t)
    new = [new_clip(mid, 0.0, float(_media(media, mid)["duration"])) for mid in ids]
    pos = len(clips) if index is None else max(0, min(int(index), len(clips)))
    clips[pos:pos] = new
    return f"Add {len(new)} clip{'s' if len(new) != 1 else ''}"


@op("move_clip")
def _move(t, media, a):
    i, c = _find(t, a.get("clipId"))
    clips = _clips(t)
    clips.pop(i)
    to = max(0, min(int(a.get("toIndex", 0)), len(clips)))
    clips.insert(to, c)
    return "Move clip"


@op("reorder")
def _reorder(t, media, a):
    order = a.get("clipIds") or []
    clips = _clips(t)
    if sorted(order) != sorted(c["id"] for c in clips):
        raise TimelineError("The new order must contain every clip exactly once.")
    by_id = {c["id"]: c for c in clips}
    t["tracks"]["video"] = [by_id[i] for i in order]
    return "Reorder clips"


@op("remove_clip")
def _remove(t, media, a):
    i, _ = _find(t, a.get("clipId"))
    _clips(t).pop(i)
    return "Remove clip"


@op("duplicate_clip")
def _duplicate(t, media, a):
    i, c = _find(t, a.get("clipId"))
    d = copy.deepcopy(c)
    d["id"] = new_id("c")
    _clips(t).insert(i + 1, d)
    return "Duplicate clip"


@op("trim_clip")
def _trim(t, media, a):
    _, c = _find(t, a.get("clipId"))
    if c["kind"] != "video":
        raise TimelineError("Freeze frames and title cards can't be trimmed; change their duration instead.")
    c["in"] = float(a.get("in", c["in"]))
    c["out"] = float(a.get("out", c["out"]))
    if c["out"] - c["in"] < MIN_CLIP:
        raise TimelineError(f"A clip must be at least {MIN_CLIP} seconds long.")
    return "Trim clip"


@op("split_clip")
def _split(t, media, a):
    """Split at `at` = seconds into the clip's *source* range (in <= at <= out)."""
    i, c = _find(t, a.get("clipId"))
    if c["kind"] != "video":
        raise TimelineError("Only video clips can be split.")
    at = float(a.get("at", -1))
    if not (c["in"] + MIN_CLIP <= at <= c["out"] - MIN_CLIP):
        raise TimelineError("Move the playhead inside the clip (not at its very start or end) to split.")
    second = copy.deepcopy(c)
    second["id"] = new_id("c")
    second["in"] = at
    second["audio"]["fadeIn"] = 0.0
    c["out"] = at
    c["transitionOut"] = None
    c["audio"]["fadeOut"] = 0.0
    _clips(t).insert(i + 1, second)
    return "Split clip"


@op("set_speed")
def _speed(t, media, a):
    _, c = _find(t, a.get("clipId"))
    if c["kind"] != "video":
        raise TimelineError("Speed only applies to video clips.")
    c["speed"] = float(a.get("speed", 1))
    return f"Speed {c['speed']}×"


@op("add_freeze")
def _freeze(t, media, a):
    """Insert a still frame of `at` (source seconds) lasting `duration`. Splits the clip if needed."""
    i, c = _find(t, a.get("clipId"))
    if c["kind"] != "video":
        raise TimelineError("Pick a video clip to freeze a frame from.")
    at = float(a.get("at", c["out"]))
    dur = float(a.get("duration", 2.0))
    at = min(max(at, c["in"]), c["out"])
    fr = new_freeze(c["mediaId"], min(at, c["out"] - 0.05), dur)
    fr["rotate"], fr["crop"], fr["color"] = c["rotate"], copy.deepcopy(c["crop"]), copy.deepcopy(c["color"])
    clips = _clips(t)
    if c["in"] + MIN_CLIP <= at <= c["out"] - MIN_CLIP:
        _split(t, media, {"clipId": c["id"], "at": at})
        clips.insert(i + 1, fr)
    elif at <= c["in"] + MIN_CLIP:
        clips.insert(i, fr)
    else:
        fr["transitionOut"], c["transitionOut"] = c["transitionOut"], None
        clips.insert(i + 1, fr)
    return "Add freeze frame"


@op("set_freeze_duration")
def _freeze_dur(t, media, a):
    _, c = _find(t, a.get("clipId"))
    if c["kind"] not in ("freeze", "card"):
        raise TimelineError("Only freeze frames and title cards have a hold duration.")
    c["duration"] = float(a.get("duration", 2))
    return "Change freeze duration"


# ---- transitions ---------------------------------------------------------------
def _transition_from(a: dict) -> dict | None:
    tr = a.get("transition")
    if not tr or tr.get("type") in (None, "none"):
        return None
    return {"type": tr["type"], "duration": float(tr.get("duration", DEFAULT_TRANSITION_DURATION)),
            "audioMode": tr.get("audioMode", "crossfade")}


@op("set_transition")
def _set_transition(t, media, a):
    i, c = _find(t, a.get("clipId"))
    if i == len(_clips(t)) - 1:
        raise TimelineError("The last clip has nothing after it to transition to.")
    c["transitionOut"] = _transition_from(a)
    return "Remove transition" if c["transitionOut"] is None else "Set transition"


@op("set_all_transitions")
def _set_all(t, media, a):
    tr = _transition_from(a)
    for c in _clips(t)[:-1]:
        c["transitionOut"] = copy.deepcopy(tr)
    return "Remove all transitions" if tr is None else "Apply transition to all"


# ---- clip look and sound ----------------------------------------------------------
_CLIP_PROPS = {"rotate", "crop", "color", "audio"}


@op("set_clip_props")
def _props(t, media, a):
    props = a.get("props") or {}
    bad = set(props) - _CLIP_PROPS
    if bad:
        raise TimelineError(f"Can't change: {', '.join(sorted(bad))}")
    ids = a.get("clipIds") or [a.get("clipId")]
    for cid in ids:
        _, c = _find(t, cid)
        for k, v in props.items():
            if k in ("color", "audio") and isinstance(v, dict):
                c[k] = {**c[k], **v}
            else:
                c[k] = v
    names = {"rotate": "Rotate", "crop": "Crop", "color": "Adjust colour", "audio": "Adjust audio"}
    return " + ".join(names[k] for k in props) or "Edit clip"


@op("rotate_clip")
def _rotate(t, media, a):
    _, c = _find(t, a.get("clipId"))
    c["rotate"] = (c["rotate"] + int(a.get("by", 90))) % 360
    return "Rotate clip"


# ---- project settings ---------------------------------------------------------------
_SETTINGS = {"aspect", "width", "height", "aspectMethod", "bgColor", "cropX", "cropY", "fps",
             "normalizeLoudness", "loudnessTarget"}


@op("set_settings")
def _settings(t, media, a):
    s = a.get("settings") or {}
    bad = set(s) - _SETTINGS
    if bad:
        raise TimelineError(f"Unknown setting: {', '.join(sorted(bad))}")
    t["settings"] = {**t["settings"], **s}
    return "Change project settings"


# ---- title cards -------------------------------------------------------------------------
@op("add_title_card")
def _add_card(t, media, a):
    pos = a.get("position", "start")
    card = new_card(str(a.get("text", "")).strip(), float(a.get("duration", 3)), a.get("bgColor", "#000000"), a.get("style"))
    clips = _clips(t)
    if pos == "end":
        clips.append(card)
    elif pos == "start":
        clips.insert(0, card)
    else:
        clips.insert(max(0, min(int(pos), len(clips))), card)
    return "Add closing title" if pos == "end" else "Add opening title" if pos == "start" else "Add title card"


@op("update_card")
def _update_card(t, media, a):
    _, c = _find(t, a.get("clipId"))
    if c["kind"] != "card":
        raise TimelineError("That clip is not a title card.")
    p = a.get("props") or {}
    for k in ("text", "duration", "bgColor"):
        if k in p:
            c[k] = p[k]
    if "style" in p:
        c["style"] = {**c["style"], **p["style"]}
    return "Edit title card"


# ---- range edits (Filmora-style "mark in / mark out") ----------------------------------
def _range_list(a: dict) -> list[dict]:
    ranges = a.get("ranges")
    if not isinstance(ranges, list) or not ranges:
        raise TimelineError("Mark a section first (press I at its start and O at its end).")
    return ranges


@op("mute_range")
def _mute_range(t, media, a):
    """Silence part of a clip's own sound. Ranges are in source seconds: [{clipId, in, out}]."""
    n = 0
    for r in _range_list(a):
        _, c = _find(t, r.get("clipId"))
        if c["kind"] != "video":
            continue
        lo, hi = max(c["in"], float(r.get("in", c["in"]))), min(c["out"], float(r.get("out", c["out"])))
        if hi - lo < 0.05:
            continue
        c["audio"]["muteRanges"] = [*c["audio"].get("muteRanges", []), [lo, hi]]
        n += 1
    if not n:
        raise TimelineError("The marked section doesn't cover any video with sound.")
    return "Mute section"


@op("unmute_range")
def _unmute_range(t, media, a):
    """Remove silence from part of a clip (or all of it when in/out are left out)."""
    for r in _range_list(a):
        _, c = _find(t, r.get("clipId"))
        lo, hi = float(r.get("in", c["in"])), float(r.get("out", c["out"]))
        kept = []
        for x, y in c["audio"].get("muteRanges", []):
            if y <= lo or x >= hi:
                kept.append([x, y])
                continue
            if x < lo:
                kept.append([x, lo])
            if y > hi:
                kept.append([hi, y])
        c["audio"]["muteRanges"] = kept
    return "Unmute section"


@op("delete_range")
def _delete_range(t, media, a):
    """Cut a section out of the video and close the gap (ripple delete).

    Ranges: [{clipId, in, out}] in source seconds, or {clipId, whole: true} to drop a clip.
    """
    clips = _clips(t)
    for r in _range_list(a):
        i, c = _find(t, r.get("clipId"))
        if r.get("whole") or c["kind"] != "video":
            if r.get("whole"):
                clips.pop(i)
            continue
        lo, hi = max(c["in"], float(r.get("in", c["in"]))), min(c["out"], float(r.get("out", c["out"])))
        if hi - lo < 0.02:
            continue
        keep_start, keep_end = lo - c["in"] >= MIN_CLIP, c["out"] - hi >= MIN_CLIP
        if not keep_start and not keep_end:
            clips.pop(i)
        elif not keep_start:
            c["in"] = hi
            c["audio"]["fadeIn"] = 0.0
        elif not keep_end:
            c["out"] = lo
            c["transitionOut"] = None
            c["audio"]["fadeOut"] = 0.0
        else:
            second = copy.deepcopy(c)
            second["id"] = new_id("c")
            second["in"] = hi
            second["audio"]["fadeIn"] = 0.0
            c["out"] = lo
            c["transitionOut"] = None
            c["audio"]["fadeOut"] = 0.0
            clips.insert(i + 1, second)
    return "Delete section"


# ---- audio track ----------------------------------------------------------------------
@op("detach_audio")
def _detach(t, media, a):
    """Move a clip's own sound onto the audio track so it can be moved/trimmed separately."""
    from clipship.core.timeline import clip_starts
    i, c = _find(t, a.get("clipId"))
    if c["kind"] != "video" or not media.get(c["mediaId"], {}).get("has_audio"):
        raise TimelineError("This clip has no sound to detach.")
    if c["audio"]["muted"]:
        raise TimelineError("This clip's sound is muted. Unmute it first.")
    start = clip_starts(normalise(t, media))[i]
    t["tracks"]["audio"].append({
        "id": new_id("a"), "mediaId": c["mediaId"], "role": "narration", "start": start,
        "in": c["in"], "out": c["out"], "volume": c["audio"]["volume"], "fadeIn": 0.0, "fadeOut": 0.0, "duck": False,
        "muteRanges": copy.deepcopy(c["audio"].get("muteRanges", [])), "detachedFrom": c["id"],
    })
    c["audio"]["muted"] = True
    return "Detach audio"


@op("add_audio")
def _add_audio(t, media, a):
    m = _media(media, a.get("mediaId"), kind="audio")
    role = a.get("role", "music")
    item = {"id": new_id("a"), "mediaId": a["mediaId"], "role": role, "start": float(a.get("start", 0)),
            "in": 0.0, "out": float(m["duration"]), "volume": 0.3 if role == "music" else 1.0,
            "fadeIn": 1.0 if role == "music" else 0.0, "fadeOut": 1.5 if role == "music" else 0.0,
            "duck": role == "music"}
    if role == "replace":
        # Replacing original audio: mute every clip's own sound (undoable).
        for c in _clips(t):
            c["audio"]["muted"] = True
        t["tracks"]["audio"] = [x for x in t["tracks"]["audio"] if x["role"] != "replace"]
    t["tracks"]["audio"].append(item)
    return {"music": "Add background music", "narration": "Add narration", "replace": "Replace audio"}[role]


@op("update_audio")
def _update_audio(t, media, a):
    _, item = _find_item(t["tracks"]["audio"], a.get("audioId"), "audio item")
    allowed = {"start", "in", "out", "volume", "fadeIn", "fadeOut", "duck", "muteRanges"}
    changes = a.get("props") or {}
    bad = set(changes) - allowed
    if bad:
        raise TimelineError(f"Can't change: {', '.join(sorted(bad))}")
    item.update(changes)
    return "Adjust audio track"


@op("remove_audio")
def _remove_audio(t, media, a):
    i, item = _find_item(t["tracks"]["audio"], a.get("audioId"), "audio item")
    t["tracks"]["audio"].pop(i)
    if item["role"] == "replace" and a.get("restoreOriginal", True):
        for c in _clips(t):
            c["audio"]["muted"] = False
    return "Remove audio track"


@op("set_all_clip_audio")
def _all_audio(t, media, a):
    props = a.get("props") or {}
    allowed = {"muted", "volume", "denoise", "fadeIn", "fadeOut", "muteRanges"}
    if set(props) - allowed:
        raise TimelineError("Unknown audio setting.")
    for c in _clips(t):
        if c["kind"] != "card":
            c["audio"] = {**c["audio"], **props}
    if "denoise" in props:
        return "Remove noise reduction" if props["denoise"] is None else f"Noise reduction: {props['denoise']}"
    if "muted" in props:
        return "Mute original audio" if props["muted"] else "Unmute original audio"
    return "Adjust all clip audio"


# ---- text and subtitles -----------------------------------------------------------------
@op("add_text")
def _add_text(t, media, a):
    kind = a.get("kind", "text")
    item = {"id": new_id("t"), "kind": kind, "text": str(a.get("text", "")).strip(),
            "start": float(a.get("start", 0)), "duration": float(a.get("duration", 3)),
            "style": {**default_text_style(kind), **(a.get("style") or {})}}
    t["tracks"]["text"].append(item)
    return {"title": "Add title", "subtitle": "Add subtitle"}.get(kind, "Add text")


@op("update_text")
def _update_text(t, media, a):
    _, item = _find_item(t["tracks"]["text"], a.get("textId"), "text")
    p = a.get("props") or {}
    for k in ("text", "start", "duration"):
        if k in p:
            item[k] = p[k]
    if "style" in p:
        item["style"] = {**item["style"], **p["style"]}
    return "Edit text"


@op("remove_text")
def _remove_text(t, media, a):
    i, _ = _find_item(t["tracks"]["text"], a.get("textId"), "text")
    t["tracks"]["text"].pop(i)
    return "Remove text"


@op("set_subtitles")
def _set_subs(t, media, a):
    """Replace all subtitles at once (SRT import)."""
    items = a.get("items") or []
    t["tracks"]["text"] = [x for x in t["tracks"]["text"] if x["kind"] != "subtitle"]
    style = a.get("style") or {}
    for s in items:
        t["tracks"]["text"].append({"id": new_id("t"), "kind": "subtitle", "text": s["text"],
                                    "start": float(s["start"]), "duration": float(s["duration"]),
                                    "style": {**default_text_style("subtitle"), **style}})
    return f"Import {len(items)} subtitles"


# ---- whole timeline (Auto Edit) ---------------------------------------------------------
@op("replace_video_track")
def _replace_track(t, media, a):
    clips = a.get("clips")
    if not isinstance(clips, list):
        raise TimelineError("Missing clips.")
    t["tracks"]["video"] = clips
    return a.get("label") or "Replace timeline"


@op("set_scene")
def _set_scene(t, media, a):
    mid = a.get("mediaId")
    _media(media, mid)
    n = a.get("scene")
    if n is None:
        t["sceneOverrides"].pop(mid, None)
        return "Clear scene number"
    n = int(n)
    if n < 1:
        raise TimelineError("Scene numbers start at 1.")
    t["sceneOverrides"][mid] = n
    return f"Set Scene {n}"


def clip_output_duration(c: dict) -> float:  # re-export for API users
    return clip_duration(c)


@op("purge_media")
def _purge(t, media, a):
    """Drop every clip / audio item that uses a media file (when it's removed from the project)."""
    mid = a.get("mediaId")
    t["tracks"]["video"] = [c for c in t["tracks"]["video"] if c["mediaId"] != mid]
    t["tracks"]["audio"] = [x for x in t["tracks"]["audio"] if x["mediaId"] != mid]
    t["sceneOverrides"].pop(mid, None)
    return "Remove file from timeline"


@op("clear_timeline")
def _clear(t, media, a):
    """Empty the timeline (clips, music/narration, text). Undoable; files are untouched."""
    t["tracks"]["video"] = []
    t["tracks"]["audio"] = []
    t["tracks"]["text"] = []
    return "Clear timeline"


@op("purge_all_media")
def _purge_all(t, media, a):
    t["tracks"]["video"] = [c for c in t["tracks"]["video"] if c["kind"] == "card"]
    t["tracks"]["audio"] = []
    t["sceneOverrides"] = {}
    return "Remove all files from timeline"


@op("set_clip_props_many")
def _props_many(t, media, a):
    """Several clips at once (colour/volume matching) as one undo step."""
    for cid, props in (a.get("changes") or {}).items():
        _props(t, media, {"clipId": cid, "props": props})
    return a.get("label") or "Edit clips"
