"""The project's edit decision list (EDL).

A timeline is a plain JSON document. Source files are referenced by media id and never
modified. Every change goes through `clipship.core.ops.apply_operation`, which returns a
new, normalised timeline that is then saved as a revision (undo/redo).

Schema (version 1):

settings: aspect ("source" | "16:9" | "9:16" | "1:1" | "custom"), width/height (custom),
          aspectMethod ("crop" | "fit_blur" | "fit_color" | "resize"), bgColor, cropX/cropY (0-1),
          fps (None = from first clip), normalizeLoudness, loudnessTarget
tracks.video[]: clip = {
    id, kind ("video" | "freeze" | "card"), mediaId (None for "card"),
    card only: text, bgColor, style (title card shown on a solid background)
    in, out            (source seconds; for "freeze": in = frame time, out = in)
    duration           (freeze only: seconds to hold)
    speed (0.25-4), rotate (0/90/180/270), crop {x,y,w,h} (0-1) | None,
    color {brightness, contrast, saturation, gamma, temperature} ,
    audio {muted, volume, fadeIn, fadeOut, denoise (None|light|medium|strong), muteRanges [[in, out] source s]},
    transitionOut {type, duration, audioMode} | None
}
tracks.audio[]: {id, mediaId, role ("music"|"narration"|"replace"), start, in, out, volume, fadeIn, fadeOut, duck, muteRanges}
tracks.text[]:  {id, kind ("text"|"title"|"subtitle"), text, start, duration, style{...}}
sceneOverrides: {mediaId: sceneNumber}
"""
from __future__ import annotations

import copy
import math
import uuid
from typing import Any

SCHEMA_VERSION = 1

TRANSITIONS = {
    # app name   -> FFmpeg xfade transition
    "none": None,
    "crossfade": "fade",
    "fade_black": "fadeblack",
    "fade_white": "fadewhite",
    "slide_left": "slideleft",
    "slide_right": "slideright",
    "wipe": "wipeleft",
    "dissolve": "dissolve",
    "zoom": "zoomin",
}
AUDIO_MODES = ("crossfade", "preserve", "cut")
ASPECTS = ("source", "16:9", "9:16", "1:1", "custom")
ASPECT_METHODS = ("crop", "fit_blur", "fit_color", "resize")
DENOISE_LEVELS = (None, "light", "medium", "strong")
SPEED_MIN, SPEED_MAX = 0.25, 4.0
MIN_CLIP = 0.1          # shortest allowed clip, seconds
MAX_TRANSITION_SHARE = 0.45  # a transition may use at most 45% of the shorter neighbour
DEFAULT_TRANSITION_DURATION = 0.8


class TimelineError(ValueError):
    pass


def new_id(prefix: str = "c") -> str:
    return f"{prefix}{uuid.uuid4().hex[:10]}"


def empty_timeline() -> dict[str, Any]:
    return {
        "schemaVersion": SCHEMA_VERSION,
        "settings": default_settings(),
        "tracks": {"video": [], "audio": [], "text": []},
        "sceneOverrides": {},
    }


def default_settings() -> dict[str, Any]:
    return {
        "aspect": "source", "width": None, "height": None,
        "aspectMethod": "fit_blur", "bgColor": "#000000", "cropX": 0.5, "cropY": 0.5,
        "fps": None, "normalizeLoudness": False, "loudnessTarget": -14.0,
    }


def default_color() -> dict[str, float]:
    return {"brightness": 0.0, "contrast": 1.0, "saturation": 1.0, "gamma": 1.0, "temperature": 0.0}


def default_clip_audio() -> dict[str, Any]:
    return {"muted": False, "volume": 1.0, "fadeIn": 0.0, "fadeOut": 0.0, "denoise": None, "muteRanges": []}


def clean_ranges(raw: Any, lo: float, hi: float) -> list[list[float]]:
    """Validate silent sections ([start, end] in source seconds): clamp to lo..hi, sort, merge."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise TimelineError("Muted sections must be a list.")
    spans = []
    for r in raw:
        if not isinstance(r, (list, tuple)) or len(r) != 2:
            raise TimelineError("Each muted section needs a start and an end.")
        a, b = sorted((_num(r[0], "Mute start"), _num(r[1], "Mute end")))
        a, b = max(lo, a), min(hi, b)
        if b - a >= 0.05:
            spans.append([round(a, 3), round(b, 3)])
    spans.sort()
    merged: list[list[float]] = []
    for a, b in spans:
        if merged and a <= merged[-1][1] + 0.01:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return merged


def new_clip(media_id: str, in_: float, out: float) -> dict[str, Any]:
    return {
        "id": new_id("c"), "kind": "video", "mediaId": media_id,
        "in": round(in_, 3), "out": round(out, 3), "speed": 1.0, "rotate": 0, "crop": None,
        "color": default_color(), "audio": default_clip_audio(), "transitionOut": None,
    }


def new_freeze(media_id: str, at: float, duration: float) -> dict[str, Any]:
    c = new_clip(media_id, at, at)
    c["kind"] = "freeze"
    c["duration"] = round(duration, 3)
    return c


def new_card(text: str, duration: float, bg_color: str = "#000000", style: dict | None = None) -> dict[str, Any]:
    c = new_clip("", 0.0, 0.0)
    c.update({"kind": "card", "mediaId": None, "duration": round(duration, 3), "text": text,
              "bgColor": bg_color, "style": {**default_text_style("title"), **(style or {})}})
    c["audio"]["muted"] = True
    return c


def clip_duration(clip: dict) -> float:
    """Length of the clip on the output timeline (before transitions)."""
    if clip.get("kind") in ("freeze", "card"):
        return float(clip.get("duration") or 0)
    return max(0.0, (float(clip["out"]) - float(clip["in"])) / float(clip.get("speed") or 1))


def max_transition(a: dict, b: dict) -> float:
    return round(MAX_TRANSITION_SHARE * min(clip_duration(a), clip_duration(b)), 3)


def total_duration(timeline: dict) -> float:
    clips = timeline["tracks"]["video"]
    total = sum(clip_duration(c) for c in clips)
    for a, b in zip(clips, clips[1:]):
        t = a.get("transitionOut")
        if t and t.get("type") not in (None, "none") and t.get("audioMode") != "preserve":
            total -= float(t["duration"])
    return round(max(0.0, total), 3)


def clip_starts(timeline: dict) -> list[float]:
    """Where each clip starts on the output timeline."""
    starts, pos = [], 0.0
    clips = timeline["tracks"]["video"]
    for i, c in enumerate(clips):
        starts.append(round(pos, 3))
        pos += clip_duration(c)
        t = c.get("transitionOut")
        if i < len(clips) - 1 and t and t.get("type") not in (None, "none") and t.get("audioMode") != "preserve":
            pos -= float(t["duration"])
    return starts


def _num(v: Any, name: str, lo: float | None = None, hi: float | None = None) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise TimelineError(f"{name} must be a number.")
    if math.isnan(f) or math.isinf(f):
        raise TimelineError(f"{name} must be a number.")
    if lo is not None and f < lo:
        raise TimelineError(f"{name} must be at least {lo}.")
    if hi is not None and f > hi:
        raise TimelineError(f"{name} must be at most {hi}.")
    return f


def normalise(timeline: dict, media: dict[str, dict]) -> dict:
    """Validate everything and fix what can be fixed safely (clamps, last-clip transition).

    `media` maps media id -> {"duration", "has_audio", "kind"}. Raises TimelineError on
    anything that can't be repaired.
    """
    t = copy.deepcopy(timeline)
    if not isinstance(t, dict) or t.get("schemaVersion") != SCHEMA_VERSION:
        raise TimelineError("Unsupported timeline format")
    tracks = t.get("tracks")
    if not isinstance(tracks, dict) or not all(isinstance(tracks.get(k), list) for k in ("video", "audio", "text")):
        raise TimelineError("Timeline tracks are malformed")
    settings = {**default_settings(), **(t.get("settings") or {})}
    if settings["aspect"] not in ASPECTS:
        raise TimelineError("Unknown aspect ratio.")
    if settings["aspectMethod"] not in ASPECT_METHODS:
        raise TimelineError("Unknown aspect conversion method.")
    if settings["aspect"] == "custom":
        w = int(_num(settings.get("width"), "Width", 16, 7680))
        h = int(_num(settings.get("height"), "Height", 16, 7680))
        settings["width"], settings["height"] = w - w % 2, h - h % 2
    settings["cropX"] = _num(settings["cropX"], "Crop position", 0, 1)
    settings["cropY"] = _num(settings["cropY"], "Crop position", 0, 1)
    if settings["fps"] is not None:
        settings["fps"] = _num(settings["fps"], "Frame rate", 1, 120)
    t["settings"] = settings
    t.setdefault("sceneOverrides", {})

    clips = tracks["video"]
    seen: set[str] = set()
    for c in clips:
        if c.get("id") in seen or not c.get("id"):
            raise TimelineError("Duplicate or missing clip id.")
        seen.add(c["id"])
        c.setdefault("kind", "video")
        if c["kind"] == "card":
            _normalise_card(c)
            continue
        m = media.get(c.get("mediaId"))
        if m is None:
            raise TimelineError("A clip refers to a video that is no longer in the project.")
        if c["kind"] not in ("video", "freeze"):
            raise TimelineError("Unknown clip type.")
        c["speed"] = round(_num(c.get("speed", 1), "Speed", SPEED_MIN, SPEED_MAX), 3)
        if int(c.get("rotate", 0)) not in (0, 90, 180, 270):
            raise TimelineError("Rotation must be 0, 90, 180 or 270 degrees.")
        c["rotate"] = int(c.get("rotate", 0))
        src_dur = float(m["duration"])
        if c["kind"] == "freeze":
            at = min(max(0.0, _num(c["in"], "Freeze time")), max(0.0, src_dur - 0.05))
            c["in"] = c["out"] = round(at, 3)
            c["duration"] = round(_num(c.get("duration"), "Freeze duration", MIN_CLIP, 60), 3)
        else:
            a = max(0.0, _num(c["in"], "Start"))
            b = min(src_dur, _num(c["out"], "End"))
            if b - a < MIN_CLIP - 1e-6:
                raise TimelineError(f"A clip must be at least {MIN_CLIP} seconds long.")
            c["in"], c["out"] = round(a, 3), round(b, 3)
        crop = c.get("crop")
        if crop is not None:
            x, y = _num(crop.get("x", 0), "Crop", 0, 1), _num(crop.get("y", 0), "Crop", 0, 1)
            w, h = _num(crop.get("w", 1), "Crop", 0.05, 1), _num(crop.get("h", 1), "Crop", 0.05, 1)
            w, h = min(w, 1 - x), min(h, 1 - y)
            c["crop"] = None if (x, y, w, h) == (0, 0, 1, 1) else {"x": round(x, 4), "y": round(y, 4), "w": round(w, 4), "h": round(h, 4)}
        col = {**default_color(), **(c.get("color") or {})}
        col["brightness"] = _num(col["brightness"], "Brightness", -1, 1)
        col["contrast"] = _num(col["contrast"], "Contrast", 0, 3)
        col["saturation"] = _num(col["saturation"], "Saturation", 0, 3)
        col["gamma"] = _num(col["gamma"], "Gamma", 0.1, 3)
        col["temperature"] = _num(col["temperature"], "Temperature", -1, 1)
        c["color"] = col
        au = {**default_clip_audio(), **(c.get("audio") or {})}
        au["muted"] = bool(au["muted"]) or not m.get("has_audio", True)
        au["volume"] = _num(au["volume"], "Volume", 0, 4)
        dur = clip_duration(c)
        au["fadeIn"] = min(_num(au["fadeIn"], "Fade in", 0, 30), dur)
        au["fadeOut"] = min(_num(au["fadeOut"], "Fade out", 0, 30), dur)
        au["muteRanges"] = clean_ranges(au.get("muteRanges"), c["in"], c["out"]) if c["kind"] == "video" else []
        if au["denoise"] not in DENOISE_LEVELS:
            raise TimelineError("Noise reduction must be Light, Medium or Strong.")
        c["audio"] = au

    for i, c in enumerate(clips):
        tr = c.get("transitionOut")
        if i == len(clips) - 1 or not tr or tr.get("type") in (None, "none"):
            c["transitionOut"] = None
            continue
        if tr.get("type") not in TRANSITIONS:
            raise TimelineError(f"Unknown transition: {tr.get('type')}")
        mode = tr.get("audioMode", "crossfade")
        if mode not in AUDIO_MODES:
            raise TimelineError("Unknown audio transition mode.")
        limit = max_transition(c, clips[i + 1])
        d = min(_num(tr.get("duration", DEFAULT_TRANSITION_DURATION), "Transition duration", 0.04, 10), limit)
        if d < 0.04:
            c["transitionOut"] = None  # clips too short for any transition
            continue
        c["transitionOut"] = {"type": tr["type"], "duration": round(d, 3), "audioMode": mode}

    total = total_duration(t)
    for a in tracks["audio"]:
        m = media.get(a.get("mediaId"))
        if m is None:
            raise TimelineError("An audio item refers to a file that is no longer in the project.")
        if a.get("role") not in ("music", "narration", "replace"):
            raise TimelineError("Audio role must be music, narration or replace.")
        a["start"] = round(_num(a.get("start", 0), "Audio position", 0), 3)
        a["in"] = round(max(0.0, _num(a.get("in", 0), "Audio start")), 3)
        a["out"] = round(min(float(m["duration"]), _num(a.get("out", m["duration"]), "Audio end")), 3)
        if a["out"] - a["in"] < MIN_CLIP - 1e-6:
            raise TimelineError("An audio item must be at least 0.1 seconds long.")
        a["volume"] = _num(a.get("volume", 1), "Volume", 0, 4)
        a["fadeIn"] = _num(a.get("fadeIn", 0), "Fade in", 0, 30)
        a["fadeOut"] = _num(a.get("fadeOut", 0), "Fade out", 0, 30)
        a["duck"] = bool(a.get("duck", False))
        a["muteRanges"] = clean_ranges(a.get("muteRanges"), a["in"], a["out"])
        a.setdefault("id", new_id("a"))

    for x in tracks["text"]:
        if x.get("kind") not in ("text", "title", "subtitle"):
            raise TimelineError("Unknown text type.")
        if not isinstance(x.get("text"), str) or not x["text"].strip():
            raise TimelineError("Text can't be empty.")
        if len(x["text"]) > 500:
            raise TimelineError("Text must be 500 characters or fewer.")
        x["start"] = round(_num(x.get("start", 0), "Text start", 0), 3)
        x["duration"] = round(_num(x.get("duration", 3), "Text duration", 0.1, 3600), 3)
        x.setdefault("id", new_id("t"))
        x["style"] = _normalise_style(x.get("style") or {}, x["kind"])
    tracks["text"].sort(key=lambda x: x["start"])
    t["_total"] = total  # convenience for the UI; recomputed every time
    return t


FONTS = ("Sans", "Serif", "Mono", "Rounded")


def _normalise_style(st: dict, kind: str) -> dict:
    st = {**default_text_style(kind), **(st or {})}
    st["size"] = int(_num(st["size"], "Text size", 8, 300))
    st["x"] = _num(st["x"], "Text position", 0, 1)
    st["y"] = _num(st["y"], "Text position", 0, 1)
    for key in ("color", "bgColor"):
        if not _is_hex_color(st.get(key)):
            raise TimelineError("Colours must look like #RRGGBB.")
    st["bgOpacity"] = _num(st.get("bgOpacity", 0.5), "Background opacity", 0, 1)
    if st.get("font") not in FONTS:
        raise TimelineError("Unknown font.")
    st["bold"] = bool(st.get("bold"))
    return st


def _normalise_card(c: dict) -> None:
    text = c.get("text")
    if not isinstance(text, str) or not text.strip():
        raise TimelineError("A title card needs some text.")
    if len(text) > 300:
        raise TimelineError("Title card text must be 300 characters or fewer.")
    c["mediaId"] = None
    c["duration"] = round(_num(c.get("duration", 3), "Title card duration", 0.5, 60), 3)
    if not _is_hex_color(c.get("bgColor")):
        raise TimelineError("Colours must look like #RRGGBB.")
    c["style"] = _normalise_style(c.get("style") or {}, "title")
    c["speed"], c["rotate"], c["crop"] = 1.0, 0, None
    c["in"] = c["out"] = 0.0
    c["color"] = {**default_color(), **(c.get("color") or {})}
    c["audio"] = {**default_clip_audio(), **(c.get("audio") or {}), "muted": True, "denoise": None}


def default_text_style(kind: str) -> dict[str, Any]:
    if kind == "subtitle":
        return {"font": "Sans", "size": 42, "color": "#FFFFFF", "bgColor": "#000000", "bgOpacity": 0.55,
                "x": 0.5, "y": 0.88, "bold": False}
    if kind == "title":
        return {"font": "Sans", "size": 84, "color": "#FFFFFF", "bgColor": "#000000", "bgOpacity": 0.0,
                "x": 0.5, "y": 0.5, "bold": True}
    return {"font": "Sans", "size": 56, "color": "#FFFFFF", "bgColor": "#000000", "bgOpacity": 0.0,
            "x": 0.5, "y": 0.2, "bold": True}


def _is_hex_color(v: Any) -> bool:
    if not isinstance(v, str) or len(v) != 7 or v[0] != "#":
        return False
    try:
        int(v[1:], 16)
        return True
    except ValueError:
        return False


def validate_timeline(doc: Any) -> dict[str, Any]:
    """Structural check used when no media info is at hand."""
    if not isinstance(doc, dict) or doc.get("schemaVersion") != SCHEMA_VERSION:
        raise ValueError("Unsupported timeline format")
    tracks = doc.get("tracks")
    if not isinstance(tracks, dict) or not all(isinstance(tracks.get(k), list) for k in ("video", "audio", "text")):
        raise ValueError("Timeline tracks are malformed")
    return doc
