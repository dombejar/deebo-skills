"""Line C16: mark the optional fields "(optional)". No star for required.

Faults: a <label> whose words hold a star; an element whose only word is a
star, outside any label (not <sup>, which marks a footnote); and a CSS `content` that is a star.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, STYLE_SHEETS, blank_comments, css_rules, elements, labels, line_of
from uiux_core import FAIL, WARN, Finding

LINE = "C16"
# The house rule: sure C, and no number in its words, so a broken C16 warns.
HOUSE = WARN
LIMIT = 'mark optional fields "(optional)", never a star for required'
FILES = MARKUP_FILES + STYLE_SHEETS

STAR = re.compile(r"\*|&ast;|&#42;")
# A star as an element's whole text, even inside a JSX expression: {required && <span>*</span>}.
STAR_ELEMENT = re.compile(r">\s*(?:\*|&ast;|&#42;)\s*<")


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    for el in elements(text, ["label"]):
        if STAR.search(el.text) or STAR_ELEMENT.search(el.inner):
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, el.tag.start)},
                          f'label "{el.text or "*"}" marks a required field with a star', LIMIT)
    spans = labels(text).spans
    for el in elements(text, ["span", "abbr", "strong", "b", "i", "em"]):
        if STAR.fullmatch(el.text) and not any(a < el.tag.start < b for a, b, _ in spans):
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, el.tag.start)},
                          "a star beside a field", LIMIT)
    for rule in css_rules(path, text):
        for prop, value, pos in rule.decls():
            if prop == "content" and value.strip("\"' ") == "*":
                yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, pos)},
                              f"{rule.selector}: content {value}", LIMIT)
