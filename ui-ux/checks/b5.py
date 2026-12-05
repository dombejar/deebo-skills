"""Line B5: a tab label is one word where it can be.

Reads each tab's label: a link or button in a bottom bar (its class, id or
aria-label says tab bar or bottom nav), or any element with role="tab". A
label of more than one word is a fault.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, blank_comments, elements, line_of
from uiux_core import FAIL, WARN, Finding

LINE = "B5"
# The house rule: sure R, and no number in its words, so a broken B5 warns.
HOUSE = WARN
LIMIT = "one word where it can be"
FILES = MARKUP_FILES

BAR = re.compile(r"tab-?bar|bottom-?(?:nav|tabs|navigation)", re.I)
ITEMS = ["a", "button", "Link", "NavLink", "router-link", "RouterLink", "nuxt-link", "NuxtLink"]


def tabs(text: str):
    """(offset, label) of each tab in the file."""
    for el in elements(text, ["nav", "div", "ul", "footer", "section"]):
        t = el.tag
        key = " ".join(v for v in (t.classes(), t.attr("id"), t.attr("aria-label")) if v)
        if BAR.search(key):
            for item in elements(el.inner, ITEMS):
                yield el.inner_start + item.tag.start, item.text or item.tag.attr("aria-label") or ""
    for el in elements(text, ["a", "button", "div", "li", "span"]):
        if (el.tag.attr("role") or "").lower() == "tab":
            yield el.tag.start, el.text or el.tag.attr("aria-label") or ""


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    seen = set()
    for pos, label in tabs(text):
        if pos in seen or len(label.split()) < 2:
            continue
        seen.add(pos)
        yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, pos)}, f'tab label "{label}"', LIMIT)
