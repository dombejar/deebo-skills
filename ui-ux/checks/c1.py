"""Line C1: a switch is for two opposite states. It acts at once. It never sits
in a form that also needs Save.

Finds each switch (role="switch", a `switch` attribute, or an input, label
or wrapper with a switch, toggle, custom-switch or form-switch class) inside
a <form> that also has a submit button.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, blank_comments, elements, line_of, tags
from uiux_core import FAIL, WARN, Finding

LINE = "C1"
# The house rule: sure R, and no number in its words, so a broken C1 warns.
HOUSE = WARN
LIMIT = "a switch acts at once, never in a form with Save"
FILES = MARKUP_FILES

SWITCH_CLASS = re.compile(r"(?<![\w-])(?:switch|toggle|toggle-switch|custom-switch|form-switch)(?![\w-])", re.I)


def _switch(t) -> bool:
    if (t.attr("role") or "").lower() == "switch" or t.has("switch"):
        return True
    return t.name in ("input", "label", "div", "span") and bool(SWITCH_CLASS.search(t.classes()))


def _submits(t) -> bool:
    if _switch(t):
        return False
    kind = (t.attr("type") or ("submit" if t.name == "button" else "")).lower()
    return kind == "submit"


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    for form in elements(text, ["form"]):
        controls = list(tags(form.inner, ["input", "button", "div", "span", "label"]))
        if not any(_submits(t) for t in controls if t.name in ("input", "button")):
            continue
        seen = set()
        for t in controls:
            n = line_of(text, form.inner_start + t.start)
            if _switch(t) and n not in seen:
                seen.add(n)
                yield Finding(LINE, FAIL, {"file": path, "line": n},
                              "a switch in a form with a submit button", LIMIT)
