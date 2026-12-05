"""Line C7: radios are for one pick. Side by side only when there are two short options.

A radio is side by side when it, or an element around it, has an inline or
radio-row class. A group is the radios with one name in one form. Faults: more than two side-by-side radios in one
group, and two side by side when one label is long (over 20 letters or 3 words).
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, blank_comments, elements, labels, line_of, tags
from uiux_core import FAIL, WARN, Finding

LINE = "C7"
# The house rule: sure C, and no number in its words, so a broken C7 warns.
HOUSE = WARN
LIMIT = "side by side only for two short options"
FILES = MARKUP_FILES

# Words that put radios side by side. Generic layout words (flex-row) are left
# out: they are as often on a wrapper that holds a stacked group.
INLINE = re.compile(r"(?<![\w-])(?:inline|form-check-inline|radio-inline|radio-row|radios-inline)(?![\w-])", re.I)
LONG = 20


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    spans = [(el.tag.start, el.inner_start + len(el.inner))
             for el in elements(text, ["div", "span", "p", "li", "ul", "fieldset", "label"])
             if INLINE.search(el.tag.classes())]
    labs = labels(text)
    forms = [(f.tag.start, f.inner_start + len(f.inner)) for f in elements(text, ["form"])]
    groups: dict = {}
    for t in tags(text, ["input"]):
        if (t.attr("type") or "").lower() != "radio" or not t.attr("name"):
            continue
        if INLINE.search(t.classes()) or any(a < t.start < b for a, b in spans):
            form = next((i for i, (a, b) in enumerate(forms) if a < t.start < b), -1)
            groups.setdefault((form, t.attr("name")), []).append(t)
    for (_, name), radios in groups.items():
        if len(radios) > 2:
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, radios[2].start)},
                          f"{len(radios)} radios side by side in group {name}", LIMIT)
            continue
        for t in radios:
            label = labs.of(t) or ""
            if len(label) > LONG or len(label.split()) > 3:
                yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, t.start)},
                              f'side by side with a long option "{label}"', LIMIT)
