"""Line C3: 2 to 5 options, one pick: all in view, as buttons in a row or radios.

A one-pick <select> with 2 to 5 real options is a fault. A placeholder
option (empty value, disabled or hidden) does not count. A select whose
options come from a loop (v-for, .map(, {#each}) cannot be counted.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, blank_comments, elements, line_of, tags
from uiux_core import FAIL, WARN, Finding

LINE = "C3"
# The house rule: sure holds H, so a broken C3 warns.
HOUSE = WARN
LIMIT = "2 to 5 options: all in view, as buttons in a row or radios"
FILES = MARKUP_FILES
LOOP = re.compile(r"\bv-for\s*=|\.map\s*\(|\{#each\b|\*ngFor")


def options(select) -> int:
    """The real options of a <select> element: not a placeholder."""
    return sum(1 for t in tags(select.inner, ["option"])
               if t.attr("value") != "" and not t.on("disabled", "hidden"))


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    for el in elements(text, ["select"]):
        n = options(el)
        if not el.tag.on("multiple") and 2 <= n <= 5 and not LOOP.search(el.inner):
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, el.tag.start)},
                          f"a dropdown with {n} options", LIMIT)
