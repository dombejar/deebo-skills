"""Line M14: the dim layer behind a dialog has one set strength: about one
third black.

The scan reads each CSS rule for a dim layer: ::backdrop, or a class with
backdrop or scrim in it, or overlay beside modal, dialog, drawer or sheet
(modal-overlay). A bare overlay is left out: it is as often a tint on a
picture. Its background is read, each variable read through, times its
opacity: the rule's own, or one set on the same class in another rule
(.modal-backdrop.show), leaving out an opacity of 0 (a hidden state). When
an opacity cannot be read, the layer is left out. A dark layer (each of red,
green and blue under 64) whose strength is not about one third, 25% to 45%,
is named. When dim layers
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
        if "overlay" in words and {"modal", "dialog", "drawer", "sheet"} & set(words):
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


def _opacity(sr, rules):
    """The layer's opacity, 0 to 1: its own, else one set on the same class elsewhere, else 1.
    None when one is set and cannot be read."""
    own = sr.read_any("opacity")
    if own is None:
        marks = set(re.findall(r"\.[\w-]+|::backdrop", " ".join(sr.last_part())))
        others = [r.read("opacity") for r in rules if r is not sr and r.read("opacity") is not None
                  and marks & set(re.findall(r"\.[\w-]+|::backdrop", " ".join(r.last_part())))]
        values = []
        for v in others:
            try:
                values.append(float(v.strip().rstrip("%")) / (100 if v.strip().endswith("%") else 1))
            except ValueError:
                return None
        values = [v for v in values if v > 0]
        return max(values) if values else 1.0
    try:
        v = own.strip()
        return float(v.rstrip("%")) / (100 if v.endswith("%") else 1)
    except ValueError:
        return None


def scan_project(files):
    seen: list[float] = []
    rules = style_rules(files)
    for sr in rules:
        if not any(is_dim(c) for c in sr.last_part()):
            continue
        prop = "background-color" if sr.read("background-color") is not None else "background"
        value = sr.read(prop)
        got = strength(value) if value else None
        if got is None:
            continue
        alpha, written = got
        opacity = _opacity(sr, rules)
        if opacity is None:
            continue
        alpha *= opacity
        part = {"file": sr.path, "line": sr.line_of(prop)}
        if not LOW <= alpha <= HIGH:
            yield Finding(LINE, FAIL, part, f"dim layer {written} at {round(alpha * 100)}% black", LIMIT)
        if seen and all(abs(alpha - a) > SAME for a in seen):
            yield Finding(LINE, FAIL, part, f"a second strength, {round(alpha * 100)}%, after "
                                            f"{', '.join(f'{round(a * 100)}%' for a in seen)}", LIMIT)
        if all(abs(alpha - a) > SAME for a in seen):
            seen.append(alpha)
