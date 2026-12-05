"""Line B12: pull and bounce are set on the shell, and held inside sheets.

Reads the whole project. Faults: no `overscroll-behavior` on the shell (html,
body, :root, #app, #root, .app or .shell) and no Tailwind `overscroll-none`
or `overscroll-contain` class anywhere; and a sheet, modal, drawer, dialog or
popover rule that scrolls with no `overscroll-behavior`.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, STYLE_FILES, STYLE_SHEETS, blank_comments, css_rules, ext, line_of
from uiux_core import FAIL, WARN, Finding

LINE = "B12"
# The house rule: sure C, and no number in its words, so a broken B12 warns.
HOUSE = WARN
LIMIT = "overscroll-behavior on the shell, and contain inside sheets"

SHELL = re.compile(r"^(?:html|body|:root|#app|#root|#__next|\.app|\.shell|\.app-shell)$")
SHEET = re.compile(r"(?<![a-z])(?:sheet|modal|drawer|dialog|popover)(?![a-z])", re.I)
CLASS = re.compile(r"(?<![\w:-])overscroll(?:-[xy])?-(?:none|contain)(?![\w-])")


def scan_project(files):
    # A shell fault names the first CSS rule, or else the first page or style sheet.
    shell_set, first_rule, first_file = False, None, None
    for path, text in files:
        e = ext(path)
        if e not in STYLE_FILES and e not in MARKUP_FILES:
            continue
        text = blank_comments(path, text)
        if first_file is None and e in STYLE_SHEETS + (".html", ".htm"):
            first_file = (path, 1)
        if e not in STYLE_SHEETS and CLASS.search(text):
            shell_set = True
        for rule in css_rules(path, text):
            if first_rule is None:
                first_rule = (path, line_of(text, rule.start))
            held = any(p.startswith("overscroll-behavior") for p, _, _ in rule.decls())
            if held and any(SHELL.match(s.strip()) for s in rule.selector.split(",")):
                shell_set = True
            flow = (rule.get("overflow-y") or rule.get("overflow") or "").lower()
            if ("auto" in flow or "scroll" in flow) and SHEET.search(rule.selector) and not held:
                yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, rule.start)},
                              f"{rule.selector}: scrolls with no overscroll-behavior", LIMIT)
    anchor = first_rule or first_file
    if not shell_set and anchor is not None:
        yield Finding(LINE, FAIL, {"file": anchor[0], "line": anchor[1]},
                      "no overscroll-behavior on the shell", LIMIT)
