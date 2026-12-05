"""Line A8: a sheet with Done also has Cancel or Back.

Reads each sheet in a markup file: a <dialog>, an element with role="dialog",
or one with a sheet, modal, drawer or dialog class. A sheet with a "Done"
button and no Cancel, Back or Close button is a fault.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, blank_comments, elements, line_of, name_of
from uiux_core import FAIL, WARN, Finding

LINE = "A8"
# The house rule: sure R, and no number in its words, so a broken A8 warns.
HOUSE = WARN
LIMIT = "a sheet with Done also has Cancel, Back or Close"
FILES = MARKUP_FILES

SHEET = re.compile(r"(?<![\w-])(?:sheet|bottom-sheet|modal|drawer|dialog)(?![\w-])", re.I)
# A way out that keeps nothing. Close (often an X with aria-label="Close") counts.
BACK = {"cancel", "back", "go back", "close", "x", "×", "✕", "&times;"}


def _sheet(t) -> bool:
    return t.name == "dialog" or (t.attr("role") or "").lower() == "dialog" or bool(SHEET.search(t.classes()))


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    seen = set()
    for el in elements(text, ["dialog", "div", "section", "aside"]):
        if not _sheet(el.tag):
            continue
        buttons = [(name_of(b).lower().strip(" .!"), b) for b in elements(el.inner, ["button", "a"])]
        done = [b for name, b in buttons if name == "done"]
        if done and not any(name in BACK for name, _ in buttons):
            pos = el.inner_start + done[0].tag.start
            if pos not in seen:
                seen.add(pos)
                yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, pos)},
                              'sheet with "Done" and no Cancel or Back', LIMIT)
