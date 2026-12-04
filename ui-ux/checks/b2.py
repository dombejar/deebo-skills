"""Line B2: the bottom bar holds 3 to 5 sections. Never so many that a "More" tab shows.

Finds each bottom bar in a markup file: an element whose class, id or
aria-label says tab bar or bottom nav. Counts its links and buttons. Fewer
than 3, more than 5, or a "More" tab is a fault.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, blank_comments, elements, line_of, name_of
from uiux_core import FAIL, Finding

LINE = "B2"
# The house rule: sure C, and a number in its words, so a broken B2 fails.
HOUSE = FAIL
LIMIT = "3 to 5 sections, and no More tab"
FILES = MARKUP_FILES

BAR = re.compile(r"tab-?bar|bottom-?(?:nav|bar|tabs|navigation)", re.I)


def bars(text: str):
    """Each bottom bar, outermost only."""
    end = -1
    for el in elements(text, ["nav", "div", "ul", "footer", "section"]):
        t = el.tag
        key = " ".join(v for v in (t.classes(), t.attr("id"), t.attr("aria-label")) if v)
        if t.start > end and BAR.search(key):
            end = el.inner_start + len(el.inner)
            yield el


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    for bar in bars(text):
        items = list(elements(bar.inner, ["a", "button"])) or list(elements(bar.inner, ["li"]))
        more = any(name_of(i).lower().strip(" .") == "more" for i in items)
        if more or not 3 <= len(items) <= 5:
            value = f"{len(items)} sections" + (', a "More" tab' if more else "")
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, bar.tag.start)}, value, LIMIT)
