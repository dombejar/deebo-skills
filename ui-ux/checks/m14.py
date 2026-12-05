"""Line M14: the dim layer behind a dialog has one set strength: about one
third black.

The scan reads each CSS rule for a dim layer: ::backdrop, or a class with
backdrop or scrim in it, or overlay as the whole class or beside modal,
dialog, drawer or sheet (modal-overlay). Its background is read, each
variable read through. A dark layer (each of red, green and blue under 64)
whose strength is not about one third, 25% to 45%, is named. When dim layers
of more than one strength are set, the second strength is named too. A light
or colored layer, a gradient and a picture are left out. Inline styles and
Tailwind classes are not read.
"""
from __future__ import annotations

import re

from scanlib import colors_in, house_result, style_rules
from uiux_core import FAIL, Finding

LINE = "M14"
HOUSE = house_result(LINE)
LOW, HIGH = 0.25, 0.45
DARK = 64
SAME = 0.03   # strengths this close are one strength
LIMIT = "one strength, about one third black (25% to 45%)"


def is_dim(compound: str) -> bool:
    if "::backdrop" in compound.lower():
        return True
    for cls in re.findall(r"\.([\w-]+)", compound):
        words = [w for w in re.split(r"[-_]+", cls.lower()) if w]
        if {"backdrop", "scrim"} & set(words):
            return True
        if "overlay" in words and (words == ["overlay"] or {"modal", "dialog", "drawer", "sheet"} & set(words)):
            return True
    return False


def strength(value: str):
    """(alpha 0 to 1, as written) of one dark color, or None."""
    found = colors_in(value)
    if len(found) != 1 or re.search(r"gradient\(|url\(", value, re.I):
        return None
    written, c = found[0]
    if not (c.startswith("#") and len(c) == 9):
        return None
    if max(int(c[i:i + 2], 16) for i in (1, 3, 5)) >= DARK:
        return None
    return int(c[7:9], 16) / 255, written


def scan_project(files):
    seen: list[float] = []
    for sr in style_rules(files):
        if not any(is_dim(c) for c in sr.last_part()):
            continue
        prop = "background-color" if sr.read("background-color") is not None else "background"
        value = sr.read(prop)
        got = strength(value) if value else None
        if got is None:
            continue
        alpha, written = got
        part = {"file": sr.path, "line": sr.line_of(prop)}
        if not LOW <= alpha <= HIGH:
            yield Finding(LINE, FAIL, part, f"dim layer {written} at {round(alpha * 100)}% black", LIMIT)
        if seen and all(abs(alpha - a) > SAME for a in seen):
            yield Finding(LINE, FAIL, part, f"a second strength, {round(alpha * 100)}%, after "
                                            f"{', '.join(f'{round(a * 100)}%' for a in seen)}", LIMIT)
        if all(abs(alpha - a) > SAME for a in seen):
            seen.append(alpha)
