"""Line C5: more than about 15 options: a search field that filters a list.
Never a long dropdown that scrolls.

A one-pick <select> with more than 15 real options is a fault, and so is a
radio group of more than 15.
"""
from __future__ import annotations

from markup import MARKUP_FILES, blank_comments, elements, line_of, tags
from uiux_core import FAIL, WARN, Finding

LINE = "C5"
# The house rule: sure holds H, so a broken C5 warns.
HOUSE = WARN
LIMIT = "over 15 options: a search field that filters a list"
FILES = MARKUP_FILES
MOST = 15


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    for el in elements(text, ["select"]):
        many = el.tag.attr("multiple")
        n = sum(1 for t in tags(el.inner, ["option"]) if t.attr("value") != "" and not t.has("disabled", "hidden"))
        if (many is None or many.strip().lower() == "false") and n > MOST:
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, el.tag.start)},
                          f"a dropdown with {n} options", LIMIT)
    groups: dict = {}
    for t in tags(text, ["input"]):
        if (t.attr("type") or "").lower() == "radio" and t.attr("name"):
            groups.setdefault(t.attr("name"), []).append(t)
    for name, radios in groups.items():
        if len(radios) > MOST:
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, radios[-1].start)},
                          f"{len(radios)} radios in group {name}", LIMIT)
