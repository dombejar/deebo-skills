"""Line A2: a screen has one main button. Two strong buttons at most.

Counts the strong buttons in each screen: a button or link with a primary
class (`btn-primary`, `primary`, `cta`) or a strong variant
(`variant="primary"`, `contained`, `filled`, `solid`). A screen is a markup
file, or each <section>, <dialog> or role="dialog" in it when the file holds
more than one. More than two in one screen is a fault.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, blank_comments, elements, line_of, tags
from uiux_core import FAIL, WARN, Finding

LINE = "A2"
# The house rule: sure R, and no number in its words, so a broken A2 warns.
HOUSE = WARN
LIMIT = "one main button, two strong buttons at most"
FILES = MARKUP_FILES

STRONG_CLASS = re.compile(r"(?<![\w-])(?:btn-|button--|is-)?(?:primary|cta)(?![\w-])")
STRONG_VARIANTS = {"primary", "contained", "filled", "solid"}


def _strong(t) -> bool:
    if t.name == "input" and (t.attr("type") or "").lower() not in ("submit", "button"):
        return False
    return bool(STRONG_CLASS.search(t.classes())) or (t.attr("variant") or "").lower() in STRONG_VARIANTS


def _screens(text: str) -> list:
    """(start, end) of each screen part of the file: its sections and dialogs
    when it has more than one, else the whole file."""
    parts = [(el.tag.start, el.inner_start + len(el.inner))
             for el in elements(text, ["section", "dialog", "div", "aside"])
             if el.tag.name in ("section", "dialog") or (el.tag.attr("role") or "").lower() == "dialog"]
    outer = [p for p in parts if not any(q != p and q[0] <= p[0] and p[1] <= q[1] for q in parts)]
    return outer if len(outer) > 1 else [(0, len(text))]


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    strong = [t for t in tags(text, ["button", "a", "input"]) if _strong(t)]
    for start, end in _screens(text):
        here = [t for t in strong if start <= t.start < end]
        if len(here) > 2:
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, here[2].start)},
                          f"{len(here)} strong buttons in one screen", LIMIT)
