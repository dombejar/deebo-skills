"""Line B11: the app shell is `100dvh`, with `100vh` only as a fallback. Full
width is `100%`, never `100vw`.

Faults: any `100vw`; a `100vh` that the same rule does not follow with
`100dvh` for the same selector and property (in a style file, in any block), or that has no `100dvh` on
its own line (inline styles and scripts); and the Tailwind classes
`w-screen`, `h-screen`, `min-h-screen` and `max-h-screen`.
"""
from __future__ import annotations

import re

from markup import ALL_FILES, STYLE_SHEETS, blank_comments, css_rules, ext, line_of
from uiux_core import FAIL, Finding

LINE = "B11"
# The house rule: sure R, and a number in its words, so a broken B11 fails.
HOUSE = FAIL
LIMIT = "100dvh, with 100vh only as a fallback; 100% for full width, never 100vw"
FILES = ALL_FILES

VH = re.compile(r"(?<![\w.-])100vh\b")
VW = re.compile(r"(?<![\w.-])100vw\b")
PROP = re.compile(r"([\w-]+)['\"]?\s*:\s*['\"]?[^;,'\"\n]*$")
TAILWIND = re.compile(r"(?<![\w-])(w-screen|h-screen|min-h-screen|max-h-screen)(?![\w-])")


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    covered = []
    rules = list(css_rules(path, text))
    # A 100dvh for the same selector and property anywhere in the file, as in @supports.
    dvh = {(r.selector, p) for r in rules for p, v, _ in r.decls() if "100dvh" in v}
    for rule in rules:
        covered.append((rule.body_start, rule.body_start + len(rule.body)))
        for prop, value, pos in rule.decls():
            if VW.search(value) or (VH.search(value) and (rule.selector, prop) not in dvh):
                yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, pos)}, f"{prop}: {value}", LIMIT)
    for rx in (VW, VH):
        for m in rx.finditer(text):
            if any(a <= m.start() < b for a, b in covered):
                continue
            start = text.rfind("\n", 0, m.start()) + 1
            end = text.find("\n", m.end())
            row = text[start:len(text) if end < 0 else end]
            if rx is VH and "100dvh" in row:
                continue
            prop = PROP.search(text[start:m.start()])
            shown = f"{prop.group(1)}: {m.group(0)}" if prop else m.group(0)
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, m.start())}, shown, LIMIT)
    if ext(path) not in STYLE_SHEETS:
        for m in TAILWIND.finditer(text):
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, m.start())},
                          f"class {m.group(1)}", LIMIT)
