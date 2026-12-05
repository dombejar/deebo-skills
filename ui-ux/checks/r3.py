"""Line R3: light text on dark: 87% for main text, 60% for second text, 38%
for greyed-out text.

Opens the page as a device that asks for dark. For each grey text part
lighter than what is under it, how much white over its background gives its
color. Main and second text must sit within 4 points of 87% or 60%;
greyed-out text within 4 points of 38%. Text in a color of its own (a link,
a brand color), or on a colored fill such as a button, is left out.
"""
from __future__ import annotations

from probelib import in_dark, looks, text_contrast
from scanlib import house_result
from uiux_core import FAIL, NOT_MEASURED, Finding

LINE = "R3"
HOUSE = house_result(LINE)
STEPS = (0.87, 0.60)
GREYED = 0.38
EVEN = 0.04
MOST = 12


def _hex(h: str) -> list[int]:
    return [int(h[i:i + 2], 16) for i in (1, 3, 5)]


def white_over(fg: str, bg: str) -> float | None:
    """How much white over bg gives fg, from the channel with most room; None
    for a colored text, a text on a colored fill, or one darker than its background."""
    f, b = _hex(fg), _hex(bg)
    if max(f) - min(f) > 16 or max(b) - min(b) > 16:
        return None  # a colored text, or a text on a colored fill
    k = max(range(3), key=lambda i: 255 - b[i])
    if f[k] <= b[k]:
        return None
    return (f[k] - b[k]) / max(1, 255 - b[k])


def measure(page, run):
    if not in_dark(page, run):
        yield Finding(LINE, NOT_MEASURED, {"page": run.label}, note="the page has no dark form")
        return
    looks(page)
    found = 0
    for t in text_contrast(page):
        w = white_over(t["fg"], t["bg"])
        if w is None:
            continue
        aims = (GREYED,) if t["disabled"] else STEPS
        if any(abs(w - a) <= EVEN for a in aims):
            continue
        found += 1
        if found > MOST:
            return
        limit = "38% for greyed-out text" if t["disabled"] else "87% for main text, 60% for second text"
        yield Finding(LINE, FAIL, {"page": run.label, "element": t["name"]},
                      f"text at {w * 100:.0f}% white ({t['fg']} on {t['bg']})", limit)
