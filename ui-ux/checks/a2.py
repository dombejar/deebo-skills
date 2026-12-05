"""Line A2: a screen has one main button. Two strong buttons at most.

Counts the strong buttons in each screen: a button or link with a primary
class (`btn-primary`, `primary`, `cta`) or a strong variant
(`variant="primary"`, `contained`, `filled`, `solid`), and a JSX <Button>
with one. Each <section>, <dialog> or role="dialog" is a screen of its own,
and the rest of the file is one more. More than two in one screen is a fault.
A button marked hidden, aria-hidden, or styled display none or visibility
hidden is not seen, so it is not counted. A button hidden by a class is.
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


HIDDEN_STYLE = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden", re.I)


def _hidden(t) -> bool:
    """A button the person does not see: hidden, aria-hidden, or styled out of view."""
    return (t.attr("hidden") is not None or (t.attr("aria-hidden") or "").lower() == "true"
            or bool(HIDDEN_STYLE.search(t.attr("style") or "")))


def _strong(t) -> bool:
    if t.name == "input" and (t.attr("type") or "").lower() not in ("submit", "button"):
        return False
    if _hidden(t):
        return False
    return bool(STRONG_CLASS.search(t.classes())) or (t.attr("variant") or "").lower() in STRONG_VARIANTS


def _screens(text: str) -> list:
    """(start, end) of each section or dialog of the file, outermost only."""
    parts = [(el.tag.start, el.inner_start + len(el.inner))
             for el in elements(text, ["section", "dialog", "div", "aside", "Dialog", "Modal"])
             if el.tag.name in ("section", "dialog", "Dialog", "Modal")
             or (el.tag.attr("role") or "").lower() == "dialog"]
    return [p for p in parts if not any(q != p and q[0] <= p[0] and p[1] <= q[1] for q in parts)]


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    strong = [t for t in tags(text, ["button", "a", "input", "Button"]) if _strong(t)]
    screens = _screens(text)
    groups: dict = {}
    for t in strong:
        screen = next((i for i, (a, b) in enumerate(screens) if a <= t.start < b), -1)
        groups.setdefault(screen, []).append(t)
    for here in groups.values():
        if len(here) > 2:
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, here[2].start)},
                          f"{len(here)} strong buttons in one screen", LIMIT)
