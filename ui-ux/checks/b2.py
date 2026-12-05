"""Line B2: the bottom bar holds 3 to 5 sections. Never so many that a "More" tab shows.

Reads the whole project. A bar is an element whose class, id or aria-label
says tab bar or bottom nav. It counts only when the code places it at the
bottom: a CSS rule for its class or id (in any style sheet or <style> block)
with position fixed or sticky and bottom 0, a style attribute that says the
same, or the Tailwind classes fixed or sticky with bottom-0. Links alone never
count, and a bar the scan cannot place is skipped: a miss is better than a
false fail, and the probe can catch it later. A tablist of in-page panels
(role="tablist", or items that are all role="tab") is left out. Strings in a
<script> block are not read as markup. Counts the bar's links and buttons
(router links too). Fewer than 3, more than 5, or a "More" tab is a fault. A
bar whose items come from a loop (`v-for`, `.map(`, `{#each}`) cannot be
counted, so it is left out, and so is a bar with no item the scan can see.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, STYLE_FILES, blank_comments, css_rules, elements, ext, line_of, name_of
from uiux_core import FAIL, Finding

LINE = "B2"
# The house rule: sure C, and a number in its words, so a broken B2 fails.
HOUSE = FAIL
LIMIT = "3 to 5 sections, and no More tab"

BAR = re.compile(r"tab-?bar|bottom-?(?:nav|tabs|navigation)", re.I)
LINKS = ["Link", "NavLink", "router-link", "RouterLink", "nuxt-link", "NuxtLink"]
ITEMS = ["a", "button"] + LINKS
LOOP = re.compile(r"\bv-for\s*=|\.map\s*\(|\{#each\b|\*ngFor")
FIXED_CLASS = re.compile(r"(?<![\w:-])(?:fixed|sticky)(?![\w-])")
BOTTOM_CLASS = re.compile(r"(?<![\w:-])bottom-0(?![\w-])")
FIXED = re.compile(r"^\s*(?:fixed|sticky)\b", re.I)
ZERO = re.compile(r"^\s*0(?:px|rem|em|%)?\s*(?:!important\s*)?$", re.I)
NAME = re.compile(r"([.#])(-?[_a-zA-Z][\w-]*)")


def _role(tag) -> str:
    return (tag.attr("role") or "").strip().lower()


def _placed(decls) -> bool:
    """Whether (property, value) pairs say position fixed or sticky with bottom 0."""
    have = {}
    for prop, value in decls:
        have[prop.strip().lower()] = value
    return bool(FIXED.match(have.get("position", ""))) and bool(ZERO.match(have.get("bottom", "")))


def placed_names(files) -> set:
    """Each ".class" and "#id" whose CSS rule puts it at the bottom: the last part of each selector only."""
    names = set()
    for path, text in files:
        if ext(path) not in STYLE_FILES:
            continue
        for rule in css_rules(path, blank_comments(path, text)):
            if not _placed((p, v) for p, v, _ in rule.decls()):
                continue
            for sel in rule.selector.split(","):
                last = re.split(r"[\s>+~]+", sel.strip())[-1] if sel.strip() else ""
                names |= {kind + name for kind, name in NAME.findall(last)}
    return names


def _style(style: str):
    for part in style.split(";"):
        if ":" in part:
            prop, value = part.split(":", 1)
            yield prop, value


def at_bottom(tag, names: set) -> bool:
    """Whether the code places this bar at the bottom."""
    cls = tag.classes()
    if FIXED_CLASS.search(cls) and BOTTOM_CLASS.search(cls):
        return True
    if _placed(_style(tag.attr("style") or "")):
        return True
    own = {"." + c for c in cls.split()} | ({"#" + tag.attr("id").strip()} if tag.attr("id") else set())
    return bool(own & names)


def _items(bar):
    return list(elements(bar.inner, ITEMS)) or list(elements(bar.inner, ["li"]))


def bars(text: str, names: set = frozenset()):
    """Each bar the code places at the bottom, outermost only."""
    end = -1
    for el in elements(text, ["nav", "div", "ul", "footer", "section"]):
        t = el.tag
        key = " ".join(v for v in (t.classes(), t.attr("id"), t.attr("aria-label")) if v)
        if t.start <= end or not BAR.search(key) or not at_bottom(t, names):
            continue
        items = _items(el)
        if _role(t) == "tablist" or (items and all(_role(i.tag) == "tab" for i in items)):
            continue  # tabs that switch panels on the page
        end = el.inner_start + len(el.inner)
        yield el


def scan_project(files):
    files = list(files)
    names = placed_names(files)
    for path, text in files:
        if ext(path) in MARKUP_FILES:
            yield from _scan(path, text, names)


def _scan(path: str, text: str, names: set):
    text = blank_comments(path, text, script_strings=True)
    for bar in bars(text, names):
        if LOOP.search(bar.inner):
            continue
        items = _items(bar)
        if not items:
            continue
        more = any(name_of(i).lower().strip(" .") == "more" for i in items)
        if more or not 3 <= len(items) <= 5:
            value = f"{len(items)} sections" + (', a "More" tab' if more else "")
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, bar.tag.start)}, value, LIMIT)
