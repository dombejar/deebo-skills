"""Line C6: what the person knows by heart is typed, not picked: a date of
birth, a count.

Faults: a <select> whose name, id, aria-label, autocomplete or label speaks
of a birth date, an age or a count (a quantity); and a date picker
(`type="date"`) for a birth date.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, blank_comments, elements, labels, line_of, plain_name, tags
from uiux_core import FAIL, WARN, Finding

LINE = "C6"
# The house rule: sure R, and no number in its words, so a broken C6 warns.
HOUSE = WARN
LIMIT = "typed, not picked: a date of birth, a count"
FILES = MARKUP_FILES

# A birth date, even run together ("birthdate", "dateofbirth"), or autocomplete="bday".
BIRTH = re.compile(r"birth|\bdob|bday")
BY_HEART = re.compile(r"birth|\bdob|bday|\b(?:age|count|quantity|qty)\b")


def _key(t, labs) -> str:
    return plain_name(t.attr("name"), t.attr("id"), t.attr("aria-label"), t.attr("autocomplete"), labs.of(t))


def _shown(t) -> str:
    return t.attr("name") or t.attr("id") or t.attr("aria-label") or t.name


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    labs = labels(text)
    for el in elements(text, ["select"]):
        if BY_HEART.search(_key(el.tag, labs)):
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, el.tag.start)},
                          f'a dropdown for "{_shown(el.tag)}"', LIMIT)
    for t in tags(text, ["input"]):
        if (t.attr("type") or "").lower() == "date" and BIRTH.search(_key(t, labs)):
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, t.start)},
                          f'a date picker for "{_shown(t)}"', LIMIT)
