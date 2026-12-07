"""Auto Edit scene numbering (rule-based, no AI).

A filename must contain the word "Scene" (any case) followed by a positive whole number,
as a prefix or suffix: Scene_1.mp4, scene 3.mov, Laboratory_Scene_6.mp4, Scene4.mkv.
"Scenery_3", "1080p", dates and other numbers are ignored.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

# "scene" must start a word (not "MyScene"), then optional separators, then digits that
# aren't followed by more digits.
_SCENE = re.compile(r"(?<![a-z])scene[\s_\-.]*(\d+)(?!\d)", re.IGNORECASE)


@dataclass
class SceneParse:
    number: int | None
    problem: str | None = None   # "missing" | "zero" | "multiple"


def parse_scene(filename: str) -> SceneParse:
    stem = Path(filename).stem
    found = [int(m.group(1)) for m in _SCENE.finditer(stem)]
    if not found:
        return SceneParse(None, "missing")
    if len(set(found)) > 1:
        return SceneParse(None, "multiple")
    if found[0] == 0:
        return SceneParse(None, "zero")
    return SceneParse(found[0])


@dataclass
class SceneItem:
    media_id: str
    name: str
    detected: int | None
    override: int | None
    problem: str | None

    @property
    def scene(self) -> int | None:
        return self.override if self.override is not None else self.detected


@dataclass
class Validation:
    ok: bool
    errors: list[str] = field(default_factory=list)
    order: list[str] = field(default_factory=list)   # media ids, Scene 1 first


def validate(items: list[SceneItem]) -> Validation:
    errors: list[str] = []
    numbered: dict[int, list[SceneItem]] = {}
    if not items:
        return Validation(False, ["No video clips to arrange. Import a folder of Scene clips first."])
    for it in items:
        if it.scene is None:
            if it.problem == "zero" and it.override is None:
                errors.append(f"{it.name}: Scene numbering must begin at 1 (Scene 0 isn't allowed).")
            elif it.problem == "multiple" and it.override is None:
                errors.append(f"{it.name} contains more than one scene number. Set the right one below.")
            else:
                errors.append(f"Scene number is missing from {it.name}.")
            continue
        numbered.setdefault(it.scene, []).append(it)
    for n, group in sorted(numbered.items()):
        if len(group) > 1:
            errors.append(f"Duplicate Scene {n} detected ({', '.join(g.name for g in group)}).")
    if numbered:
        lo, hi = min(numbered), max(numbered)
        if lo != 1:
            errors.append("Scene numbering must begin at 1.")
        for n in range(max(lo, 1), hi + 1):
            if n not in numbered:
                errors.append(f"Scene {n} is missing.")
    order = [g[0].media_id for _, g in sorted(numbered.items())]
    return Validation(not errors, errors, order if not errors else [])
