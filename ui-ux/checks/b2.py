"""Line B2: the bottom bar holds 3 to 5 sections. Never so many that a "More" tab shows.

Finds each bottom bar in a markup file: an element whose class, id or
aria-label says tab bar or bottom nav. Counts its links and buttons (router
links too). Fewer than 3, more than 5, or a "More" tab is a fault. A bar whose
items come from a loop (`v-for`, `.map(`, `{#each}`) cannot be counted, so it
is left out, and so is a bar with no item the scan can see.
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

# A tab bar or a bottom nav. Not a bare "bottom bar", which may hold actions.
BAR = re.compile(r"tab-?bar|bottom-?(?:nav|tabs|navigation)", re.I)
ITEMS = ["a", "button", "Link", "NavLink", "router-link", "RouterLink", "nuxt-link", "NuxtLink"]
LOOP = re.compile(r"\bv-for\s*=|\.map\s*\(|\{#each\b|\*ngFor")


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
        if LOOP.search(bar.inner):
            continue
        items = list(elements(bar.inner, ITEMS)) or list(elements(bar.inner, ["li"]))
        if not items:
            continue
        more = any(name_of(i).lower().strip(" .") == "more" for i in items)
        if more or not 3 <= len(items) <= 5:
            value = f"{len(items)} sections" + (', a "More" tab' if more else "")
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, bar.tag.start)}, value, LIMIT)
