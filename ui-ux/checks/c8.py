"""Line C8: many picks use checkboxes, and say how many. No native
multi-select. A dropdown is one pick only.

A <select multiple> is a fault.
"""
from __future__ import annotations

from markup import MARKUP_FILES, blank_comments, line_of, tags
from uiux_core import FAIL, WARN, Finding

LINE = "C8"
# The house rule: sure C, and no number in its words, so a broken C8 warns.
HOUSE = WARN
LIMIT = "checkboxes that say how many are picked"
FILES = MARKUP_FILES


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    for t in tags(text, ["select"]):
        many = t.attr("multiple")
        if many is not None and many.strip().lower() != "false":
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, t.start)},
                          "a native multi-select", LIMIT)
