"""Line A2: a screen has one main button. Two strong buttons at most.

Counts the strong buttons in each screen: a button or link with a primary
class (`btn-primary`, `primary`, `cta`) or a strong variant
(`variant="primary"`, `contained`, `filled`, `solid`), and a JSX <Button>
with one. Each <section>, <dialog> or role="dialog" is a screen of its own,
and the rest of the file is one more. More than two in one screen is a fault.
A button the person does not see is not counted: one marked hidden or
aria-hidden, styled display none or visibility hidden, or with a class that
hides it (hidden, d-none, is-hidden, invisible, sr-only, visually-hidden,
unless another class shows it at a wider screen, as "hidden md:block"),
or one inside a box hidden in any of these ways or inside a template. A
button hidden by any other class, or by a script, is counted.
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
HIDDEN_CLASSES = {"hidden", "d-none", "is-hidden", "invisible", "sr-only", "visually-hidden"}
# A class that shows the part again at a wider screen, as Tailwind's "hidden md:block"
# or Bootstrap's "d-none d-md-block": the part shows on some screens, so it counts.
SHOWN_AT_SIZE = re.compile(r"(?:^|\s)(?:(?:sm|md|lg|xl|2xl):(?:block|flex|inline|inline-block|inline-flex|grid|table)"
                           r"|d-(?:sm|md|lg|xl|xxl)-(?:block|flex|inline|inline-block|inline-flex|grid|table))(?=\s|$)")
# Boxes that may hide the buttons inside them, as a later step of a form.
HOLDERS = ["div", "section", "form", "fieldset", "aside", "nav", "main", "header", "footer",
           "ul", "ol", "li", "p", "span", "template"]


def _hidden(t) -> bool:
    """A part the person does not see: hidden, aria-hidden, styled out of view,
    or a class that hides it (hidden, d-none, sr-only and the like)."""
    return (t.attr("hidden") is not None or (t.attr("aria-hidden") or "").lower() == "true"
            or bool(HIDDEN_STYLE.search(t.attr("style") or ""))
            or (bool(HIDDEN_CLASSES & set(t.classes().split())) and not SHOWN_AT_SIZE.search(t.classes())))


def _hidden_spans(text: str) -> list:
    """(start, end) of each box that hides what is inside it."""
    return [(el.tag.start, el.inner_start + len(el.inner)) for el in elements(text, HOLDERS)
            if el.tag.name == "template" or _hidden(el.tag)]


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
    hid = _hidden_spans(text)
    strong = [t for t in tags(text, ["button", "a", "input", "Button"])
              if _strong(t) and not any(a <= t.start < b for a, b in hid)]
    screens = _screens(text)
    groups: dict = {}
    for t in strong:
        screen = next((i for i, (a, b) in enumerate(screens) if a <= t.start < b), -1)
        groups.setdefault(screen, []).append(t)
    for here in groups.values():
        if len(here) > 2:
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, here[2].start)},
                          f"{len(here)} strong buttons in one screen", LIMIT)
