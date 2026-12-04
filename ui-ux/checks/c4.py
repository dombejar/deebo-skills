"""Line C4: 6 to about 15 options, one pick: a dropdown on a desktop, a sheet
with a list on a phone.

A radio group (radios that share a name in one file) of 6 to 15 is a fault.
"""
from __future__ import annotations

from markup import MARKUP_FILES, blank_comments, line_of, tags
from uiux_core import FAIL, WARN, Finding

LINE = "C4"
# The house rule: sure holds H, so a broken C4 warns.
HOUSE = WARN
LIMIT = "6 to 15 options: a dropdown on a desktop, a sheet with a list on a phone"
FILES = MARKUP_FILES


def radio_groups(text: str) -> dict:
    """{group name: [radio tags]} for the named radios of a file."""
    groups: dict = {}
    for t in tags(text, ["input"]):
        name = t.attr("name")
        if (t.attr("type") or "").lower() == "radio" and name:
            groups.setdefault(name, []).append(t)
    return groups


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    for name, radios in radio_groups(text).items():
        if 6 <= len(radios) <= 15:
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, radios[-1].start)},
                          f"{len(radios)} radios in group {name}", LIMIT)
