"""Line A2: a screen has one main button. Two strong buttons at most.

Counts the strong buttons in each markup file: a button or link with a
primary class (`btn-primary`, `primary`, `cta`) or a strong variant
(`variant="primary"`, `contained`, `filled`, `solid`). More than two is a fault.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, blank_comments, line_of, tags
from uiux_core import FAIL, WARN, Finding

LINE = "A2"
# The house rule: sure R, and no number in its words, so a broken A2 warns.
HOUSE = WARN
LIMIT = "one main button, two strong buttons at most"
FILES = MARKUP_FILES

STRONG_CLASS = re.compile(r"(?<![\w-])(?:btn-|button--|is-)?(?:primary|cta)(?![\w-])")
STRONG_VARIANTS = {"primary", "contained", "filled", "solid"}


def _strong(t) -> bool:
    if t.name == "input" and (t.attr("type") or "").lower() not in ("submit", "button"):
        return False
    return bool(STRONG_CLASS.search(t.classes())) or (t.attr("variant") or "").lower() in STRONG_VARIANTS


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    strong = [t for t in tags(text, ["button", "a", "input"]) if _strong(t)]
    if len(strong) > 2:
        yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, strong[2].start)},
                      f"{len(strong)} strong buttons in one screen", LIMIT)
