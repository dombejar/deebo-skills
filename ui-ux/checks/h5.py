"""Line H5: Hover rules apply only where there is a pointer. A hover moves a child of the part, not the part itself.

Reads CSS rules (style sheets and <style> blocks). Flags a rule with :hover that
is not inside @media (hover: hover), (any-hover: hover) or (pointer: fine).
Flags a hover rule that moves the hovered part itself (transform with
translate/scale/rotate, the translate/scale/rotate properties, top, left,
margin-top, margin-left), also inside the @media. A hover that moves a child
(`.card:hover .icon`) is fine, and so is one that moves its ::before or ::after.
Leaves out: Tailwind hover: classes (Tailwind 4 already wraps them in a hover
media query), and :hover set in scripts.
"""
from __future__ import annotations

import re

from scanlib import STYLE_FILES, blank_comments, css_rules, line_of, split_list
from uiux_core import FAIL, Finding

from scanlib import house_result

LINE = "H5"
HOUSE = house_result(LINE)
LIMIT = "hover only where there is a pointer; a hover moves a child, not the part"
FILES = STYLE_FILES

GUARD = r"hover\s*:\s*hover|pointer\s*:\s*fine"
MOVE_FN = re.compile(r"(?:translate|scale|rotate)\w*\(", re.I)
MOVE_PROPS = ("translate", "scale", "rotate", "top", "left", "margin-top", "margin-left")


def _self_hover(selector: str) -> bool:
    for part in split_list(selector):
        last = re.split(r"[\s>+~]+", part.strip())[-1]
        if ":hover" in last and "::" not in last and ":after" not in last and ":before" not in last:
            return True
    return False


def _move(rule):
    for prop, value, _ in rule.decls():
        if prop == "transform" and MOVE_FN.search(value):
            return f"transform: {' '.join(value.split())}"
        if prop in MOVE_PROPS and value.strip().lower() not in ("0", "none", "auto", ""):
            return f"{prop}: {' '.join(value.split())}"
    return None


def scan_file(path, text):
    text = blank_comments(path, text)
    for r in css_rules(path, text):
        if r.is_at or ":hover" not in r.selector:
            continue
        sel = " ".join(r.selector.split())
        n = line_of(text, r.start)
        if not r.inside(GUARD):
            yield Finding(LINE, FAIL, {"file": path, "line": n},
                          f"{sel} outside @media (hover: hover)"[:110], LIMIT)
        if _self_hover(r.selector):
            moved = _move(r)
            if moved:
                yield Finding(LINE, FAIL, {"file": path, "line": n},
                              f"{sel} moves itself: {moved}"[:110], LIMIT)
