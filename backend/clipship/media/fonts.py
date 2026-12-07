"""Find a system font file for each font family (no bundled fonts, no extra dependency)."""
from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path

_CANDIDATES: dict[str, list[str]] = {
    "Sans": [
        "/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/SFNS.ttf",
        "/Library/Fonts/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf",
        "C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/TTF/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ],
    "Serif": [
        "/System/Library/Fonts/Supplemental/Georgia.ttf", "/System/Library/Fonts/Times.ttc",
        "C:/Windows/Fonts/georgia.ttf", "C:/Windows/Fonts/times.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf", "/usr/share/fonts/dejavu/DejaVuSerif.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
    ],
    "Mono": [
        "/System/Library/Fonts/Menlo.ttc", "/System/Library/Fonts/Monaco.ttf",
        "C:/Windows/Fonts/consola.ttf", "C:/Windows/Fonts/cour.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "/usr/share/fonts/dejavu/DejaVuSansMono.ttf",
    ],
    "Rounded": [
        "/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf", "/System/Library/Fonts/Avenir Next.ttc",
        "C:/Windows/Fonts/comic.ttf", "C:/Windows/Fonts/segoeui.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    ],
}
_BOLD: dict[str, list[str]] = {
    "Sans": ["/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf",
             "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
             "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"],
}


@lru_cache(maxsize=None)
def font_file(family: str, bold: bool = False) -> str | None:
    env = os.environ.get("CLIPSHIP_FONT")
    if env and Path(env).is_file():
        return env
    lists = (_BOLD.get(family, []) if bold else []) + _CANDIDATES.get(family, []) + _CANDIDATES["Sans"]
    for p in lists:
        if Path(p).is_file():
            return p
    if sys.platform.startswith("linux"):
        for root in ("/usr/share/fonts", "/usr/local/share/fonts"):
            for f in Path(root).rglob("*.ttf") if Path(root).is_dir() else []:
                return str(f)
    return None
