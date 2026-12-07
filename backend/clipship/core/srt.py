"""SubRip (.srt) subtitle parsing and writing."""
from __future__ import annotations

import re

_TIME = re.compile(r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})")
_LINE = re.compile(rf"{_TIME.pattern}\s*-->\s*{_TIME.pattern}")


class SrtError(ValueError):
    pass


def _secs(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000


def parse_srt(text: str, max_items: int = 5000) -> list[dict]:
    text = text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
    items = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = [l for l in block.split("\n") if l.strip() != ""]
        idx = next((i for i, l in enumerate(lines) if "-->" in l), None)
        if idx is None:
            continue
        m = _LINE.search(lines[idx])
        if not m:
            raise SrtError(f"Couldn't read the time line: {lines[idx][:60]}")
        start = _secs(*m.groups()[:4])
        end = _secs(*m.groups()[4:])
        body = "\n".join(lines[idx + 1:]).strip()
        body = re.sub(r"</?(i|b|u|font)[^>]*>", "", body)  # strip basic formatting tags
        if not body or end <= start:
            continue
        items.append({"start": round(start, 3), "duration": round(end - start, 3), "text": body[:500]})
        if len(items) > max_items:
            raise SrtError("That subtitle file is too large.")
    if not items:
        raise SrtError("No subtitles were found in that file.")
    return items


def _fmt(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(items: list[dict]) -> str:
    out = []
    for i, it in enumerate(sorted(items, key=lambda x: x["start"]), 1):
        out.append(f"{i}\n{_fmt(it['start'])} --> {_fmt(it['start'] + it['duration'])}\n{it['text']}\n")
    return "\n".join(out)
