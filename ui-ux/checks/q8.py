"""Line Q8: every control has a name. Native elements first. Headings in
order. Errors are announced.

The scan half only. Faults: a button or link with no name (no words, no
aria-label, aria-labelledby or title, no image with alt text, no svg title);
a field with no label; a div, span or li that takes a click with no role;
and a heading that skips a level. Whether errors are announced needs the
probe, which comes later. A name written as an expression ({...}) in the text
counts as a name, since the scan cannot read it; one inside a tag does not.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, blank_comments, elements, labels, line_of, name_of, tags
from uiux_core import FAIL, WARN, Finding

LINE = "Q8"
# The house rule: sure C, and no number in its words, so a broken Q8 warns.
HOUSE = WARN
NAMED = "every control has a name"
NATIVE = "native elements first"
ORDER = "headings in order"
FILES = MARKUP_FILES

NOT_FIELDS = {"hidden", "submit", "button", "reset", "image"}
CLICK = re.compile(r"(?<![\w-])(?:onclick|onClick|@click(?:\.\w+)*|v-on:click(?:\.\w+)*|on:click(?:\|\w+)*)\s*=")
ALT = re.compile(r"""<img\b[^>]*\balt\s*=\s*(["'])\s*[^"'\s]""", re.I)
SVG_TITLE = re.compile(r"<title>\s*\S", re.I)


def _named(el) -> bool:
    t = el.tag
    if name_of(el) or t.has("aria-labelledby", "ariaLabelledby", "aria-labelledBy"):
        return True
    # A {...} in the text (not in a tag such as <Icon size={16}/>) is a name the scan cannot read.
    return "{" in re.sub(r"<[^>]*>", " ", el.inner) or bool(ALT.search(el.inner) or SVG_TITLE.search(el.inner))


def scan_file(path: str, text: str):
    text = blank_comments(path, text)

    def at(pos, value, limit):
        return Finding(LINE, FAIL, {"file": path, "line": line_of(text, pos)}, value, limit)

    for el in elements(text, ["button", "a"]):
        if el.tag.name == "a" and not el.tag.has("href", ":href"):
            continue
        if "{..." not in el.tag.attrs and not _named(el):
            kind = "button" if el.tag.name == "button" else "link"
            yield at(el.tag.start, f"{kind} with no name", NAMED)
    labs = labels(text)
    for t in tags(text, ["input", "select", "textarea"]):
        if t.name == "input" and (t.attr("type") or "").lower() in NOT_FIELDS:
            continue
        if "{..." in t.attrs or t.has("aria-label", "ariaLabel", "aria-labelledby", "ariaLabelledby", "title"):
            continue
        if labs.of(t) is None:
            yield at(t.start, f'{t.name} "{t.attr("name") or t.attr("id") or "?"}" with no label', NAMED)
    for t in tags(text, ["div", "span", "li", "td", "img"]):
        if CLICK.search(t.attrs) and not t.has("role"):
            yield at(t.start, f"a {t.name} with a click: use a button", NATIVE)
    last = None
    for t in tags(text, ["h1", "h2", "h3", "h4", "h5", "h6"]):
        level = int(t.name[1])
        if last is not None and level > last + 1:
            yield at(t.start, f"h{level} after h{last}", ORDER)
        last = level
