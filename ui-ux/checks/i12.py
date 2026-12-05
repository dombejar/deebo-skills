"""Line I12: no bounce on everyday parts.

Flags: a cubic-bezier with y1 or y2 below 0 or above 1 (overshoot); a
@keyframes or animation name holding bounce, elastic, wobble, jello or rubber;
the Tailwind class animate-bounce; in scripts, a spring with `bounce:` above 0,
and an easing name holding back, elastic or bounce (`ease: "backOut"`), or an
`ease: [..]` array that overshoots.
Leaves out: `bounce: 0`, cubic-bezier with y in 0 to 1, and anything in a comment.
"""
from __future__ import annotations

import re

from uiux_core import FAIL, Finding
from scanlib import (STYLE_FILES, MARKUP_FILES, SCRIPTS, STYLE_SHEETS, animations, blank_comments,
                     css_rules, house_result, line_of)

LINE = "I12"
HOUSE = house_result(LINE)
LIMIT = "no overshoot or bounce on everyday parts"
FILES = tuple(dict.fromkeys(STYLE_FILES + MARKUP_FILES + SCRIPTS))

BEZIER = re.compile(r"cubic-bezier\(\s*([^()]*?)\s*\)", re.I)
NUM = re.compile(r"-?\d*\.?\d+")
BOUNCY = re.compile(r"bounce|elastic|wobble|jello|rubber", re.I)
CLASS = re.compile(r"(?<![\w.-])animate-bounce(?![\w-])")
SPRING = re.compile(r"(?<![\w$])bounce\s*:\s*(-?\d*\.?\d+)")
EASE = re.compile(r"(?<![\w$])(?:ease|easing)\s*:\s*([\"'`])([^\"'`]*)\1")
EASE_ARRAY = re.compile(r"(?<![\w$])(?:ease|easing)\s*:\s*\[([^\]]*)\]")


def _overshoots(args: str) -> bool:
    ys = NUM.findall(args)
    return len(ys) == 4 and any(float(y) < 0 or float(y) > 1 for y in (ys[1], ys[3]))


def _f(path, text, pos, value):
    return Finding(LINE, FAIL, {"file": path, "line": line_of(text, pos)}, " ".join(value.split())[:100], LIMIT)


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    for m in BEZIER.finditer(text):
        if _overshoots(m.group(1)):
            args = ", ".join(NUM.findall(m.group(1)))
            yield _f(path, text, m.start(), f"cubic-bezier({args}) overshoots")
    for r in css_rules(path, text):
        if r.is_at:
            km = re.match(r"@(?:-[a-z]+-)?keyframes\s+([\w-]+)", r.prelude, re.I)
            if km and BOUNCY.search(km.group(1)):
                yield _f(path, text, r.start, f"@keyframes {km.group(1)}")
        else:
            for name, _, _, _, pos in animations(r):
                if BOUNCY.search(name):
                    yield _f(path, text, pos, f"animation {name}")
    for m in CLASS.finditer(text):
        yield _f(path, text, m.start(), "class animate-bounce")
    if path.lower().endswith(STYLE_SHEETS):
        return
    for m in SPRING.finditer(text):
        if float(m.group(1)) > 0:
            yield _f(path, text, m.start(), f"spring bounce: {m.group(1)}")
    for m in EASE.finditer(text):
        if re.search(r"back|elastic|bounce", m.group(2), re.I):
            yield _f(path, text, m.start(), f'ease "{m.group(2)}"')
    for m in EASE_ARRAY.finditer(text):
        if _overshoots(m.group(1)):
            yield _f(path, text, m.start(), f"ease [{', '.join(NUM.findall(m.group(1)))}] overshoots")
