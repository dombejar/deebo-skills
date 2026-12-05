"""Line B11: the app shell is `100dvh`, with `100vh` only as a fallback. Full
width is `100%`, never `100vw`.

Faults: any `100vw`; a `100vh` with no `100dvh` for the same selector and
property in any block of the file (a style sheet or <style> block), or with
no `100dvh` on its own line (inline styles and scripts); and the Tailwind classes
`w-screen`, `h-screen`, `min-h-screen` and `max-h-screen`.
"""
from __future__ import annotations

import re
from bisect import bisect_right

from markup import ALL_FILES, STYLE_SHEETS, blank_comments, css_rules, ext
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
    # The offset of each newline, so a line number is a bisect, not a count from the top.
    lines = [-1] + [i for i, ch in enumerate(text) if ch == "\n"] + [len(text)]
    covered = []
    rules = list(css_rules(path, text))
    # A 100dvh for the same selector and property anywhere in the file, as in @supports.
    dvh = {(r.selector, p) for r in rules for p, v, _ in r.decls() if "100dvh" in v}
    for rule in rules:
        covered.append((rule.body_start, rule.body_start + len(rule.body)))
        for prop, value, pos in rule.decls():
            if VW.search(value) or (VH.search(value) and (rule.selector, prop) not in dvh):
                yield Finding(LINE, FAIL, {"file": path, "line": bisect_right(lines, pos)}, f"{prop}: {value}", LIMIT)
    covered.sort()
    starts = [a for a, _ in covered]
    dvh_lines = {bisect_right(lines, m.start()) for m in re.finditer("100dvh", text)}
    for rx in (VW, VH):
        for m in rx.finditer(text):
            k = bisect_right(starts, m.start()) - 1
            if k >= 0 and m.start() < covered[k][1]:
                continue
            row = bisect_right(lines, m.start())
            if rx is VH and row in dvh_lines:
                continue
            start = lines[row - 1] + 1
            prop = PROP.search(text[max(start, m.start() - 80):m.start()])
            shown = f"{prop.group(1)}: {m.group(0)}" if prop else m.group(0)
            yield Finding(LINE, FAIL, {"file": path, "line": row}, shown, LIMIT)
    if ext(path) not in STYLE_SHEETS:
        for m in TAILWIND.finditer(text):
            yield Finding(LINE, FAIL, {"file": path, "line": bisect_right(lines, m.start())},
                          f"class {m.group(1)}", LIMIT)
