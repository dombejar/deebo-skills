"""Line B2: the bottom bar holds 3 to 5 sections. Never so many that a "More" tab shows.

Finds each bottom bar in a markup file: an element whose class, id or
aria-label says tab bar or bottom nav. A "tab bar" counts only when it is a
bottom navigation bar: a <nav> or role="navigation", fixed or sticky at the
bottom (classes or a style attribute), or one that holds nav links. A
tablist of in-page panels (role="tablist", or items that are all role="tab")
is left out. Strings in a <script> block are not read as markup. Counts its
links and buttons (router links too). Fewer than 3, more than 5, or a "More" tab is a fault. A bar whose
items come from a loop (`v-for`, `.map(`, `{#each}`) cannot be counted, so it
is left out, and so is a bar with no item the scan can see.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, blank_comments, elements, line_of, name_of, tags
from uiux_core import FAIL, Finding

LINE = "B2"
# The house rule: sure C, and a number in its words, so a broken B2 fails.
HOUSE = FAIL
LIMIT = "3 to 5 sections, and no More tab"
FILES = MARKUP_FILES

# A tab bar or a bottom nav. Not a bare "bottom bar", which may hold actions.
BAR = re.compile(r"tab-?bar|bottom-?(?:nav|tabs|navigation)", re.I)
BOTTOM_WORD = re.compile(r"bottom-?(?:nav|tabs|navigation)", re.I)
LINKS = ["Link", "NavLink", "router-link", "RouterLink", "nuxt-link", "NuxtLink"]
ITEMS = ["a", "button"] + LINKS
LOOP = re.compile(r"\bv-for\s*=|\.map\s*\(|\{#each\b|\*ngFor")
FIXED_CLASS = re.compile(r"(?<![\w-])(?:fixed|sticky)(?![\w-])")
BOTTOM_CLASS = re.compile(r"(?<![\w-])bottom-(?:0|px|\[)")
FIXED_STYLE = re.compile(r"position\s*:\s*(?:fixed|sticky)", re.I)
BOTTOM_STYLE = re.compile(r"(?<![\w-])bottom\s*:", re.I)


def _role(tag) -> str:
    return (tag.attr("role") or "").strip().lower()


def bottom_nav(el, items) -> bool:
    """Whether a bar that says tab bar or bottom nav is a bottom navigation bar."""
    t = el.tag
    if _role(t) == "tablist" or (items and all(_role(i.tag) == "tab" for i in items)):
        return False  # tabs that switch panels on the page
    key = " ".join(v for v in (t.classes(), t.attr("id"), t.attr("aria-label")) if v)
    if BOTTOM_WORD.search(key) or t.name == "nav" or _role(t) == "navigation":
        return True
    cls, style = t.classes(), t.attr("style") or ""
    if (FIXED_CLASS.search(cls) and BOTTOM_CLASS.search(cls)) or (FIXED_STYLE.search(style) and BOTTOM_STYLE.search(style)):
        return True
    return any(True for _ in tags(el.inner, LINKS)) or any(a.has("href", "to") for a in tags(el.inner, ["a"]))


def _items(bar):
    return list(elements(bar.inner, ITEMS)) or list(elements(bar.inner, ["li"]))


def bars(text: str):
    """Each bottom navigation bar, outermost only."""
    end = -1
    for el in elements(text, ["nav", "div", "ul", "footer", "section"]):
        t = el.tag
        key = " ".join(v for v in (t.classes(), t.attr("id"), t.attr("aria-label")) if v)
        if t.start > end and BAR.search(key) and bottom_nav(el, _items(el)):
            end = el.inner_start + len(el.inner)
            yield el


def scan_file(path: str, text: str):
    text = blank_comments(path, text, script_strings=True)
    for bar in bars(text):
        if LOOP.search(bar.inner):
            continue
        items = _items(bar)
        if not items:
            continue
        more = any(name_of(i).lower().strip(" .") == "more" for i in items)
        if more or not 3 <= len(items) <= 5:
            value = f"{len(items)} sections" + (', a "More" tab' if more else "")
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, bar.tag.start)}, value, LIMIT)
