"""Line P11: a hover note holds no step the person must read, and no link or
button. It stays while the pointer is on it. Escape closes it.

The scan half only: a hover note (role="tooltip", a tooltip-text or
tooltip-content class, or a bare tooltip class with no such part inside and no data-tip or title) that
holds a link, a button or a field is a fault. Whether it stays and whether
Escape closes it needs the probe, which comes later.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, blank_comments, elements, line_of, tags
from uiux_core import FAIL, WARN, Finding

LINE = "P11"
# The house rule: sure C, and no number in its words, so a broken P11 warns.
HOUSE = WARN
LIMIT = "a hover note holds no link or button"
FILES = MARKUP_FILES

# The note's own element. A bare "tooltip" class is often a wrapper that holds
# the trigger too, so it counts only when it holds no content element.
CONTENT = re.compile(r"(?<![\w-])(?:tooltip-?(?:text|content|inner|body)|tooltiptext)(?![\w-])", re.I)
WRAPPER = re.compile(r"(?<![\w-])tooltip(?![\w-])", re.I)
KINDS = {"a": "link", "button": "button", "input": "field", "select": "field", "textarea": "field"}


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    for el in elements(text, ["div", "span", "p", "section", "aside"]):
        t = el.tag
        note = (t.attr("role") or "").lower() == "tooltip" or CONTENT.search(t.classes())
        wrapper = WRAPPER.search(t.classes()) and not CONTENT.search(el.inner) and not t.has("data-tip", "title")
        if not note and not wrapper:
            continue
        inside = [i for i in tags(el.inner, list(KINDS)) if i.name != "a" or i.has("href")]
        if inside:
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, t.start)},
                          f"a hover note holds a {KINDS[inside[0].name]}", LIMIT)
