"""Line C5: more than about 15 options: a search field that filters a list.
Never a long dropdown that scrolls.

A one-pick <select> with more than 15 real options is a fault, and so is a
radio group of more than 15.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, blank_comments, elements, line_of, tags
from uiux_core import FAIL, WARN, Finding

LINE = "C5"
# The house rule: sure holds H, so a broken C5 warns.
HOUSE = WARN
LIMIT = "over 15 options: a search field that filters a list"
FILES = MARKUP_FILES
LOOP = re.compile(r"\bv-for\s*=|\.map\s*\(|\{#each\b|\*ngFor")
MOST = 15


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    for el in elements(text, ["select"]):
        n = sum(1 for t in tags(el.inner, ["option"]) if t.attr("value") != "" and not t.on("disabled", "hidden"))
        if not el.tag.on("multiple") and n > MOST and not LOOP.search(el.inner):
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, el.tag.start)},
                          f"a dropdown with {n} options", LIMIT)
    forms = [(f.tag.start, f.inner_start + len(f.inner)) for f in elements(text, ["form"])]
    groups: dict = {}
    for t in tags(text, ["input"]):
        if (t.attr("type") or "").lower() == "radio" and t.attr("name"):
            form = next((i for i, (a, b) in enumerate(forms) if a < t.start < b), -1)
            groups.setdefault((form, t.attr("name")), []).append(t)
    for (_, name), radios in groups.items():
        if len(radios) > MOST:
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, radios[-1].start)},
                          f"{len(radios)} radios in group {name}", LIMIT)
