"""Line K13: reading text is set left, never spread to both edges.

The scan reads each text-align a project types: in CSS and in inline
style, at the place the value is typed (a variable's definition, not each
rule that names it). A value of justify is named, and so is the
Tailwind class text-justify in markup. Other alignments, such as center for
a heading, are left to the reviewer.
"""
from __future__ import annotations

import re

from scanlib import MARKUP_FILES, blank_comments, ext, house_result, line_of, value_sites
from uiux_core import FAIL, Finding

LINE = "K13"
HOUSE = house_result(LINE)
LIMIT = "reading text set left"
MOST = 12
_CLASS = re.compile(r"""(class|className)\s*=\s*["'{`][^"'}`]*?(?<![\w-])((?:[\w-]+:)*text-justify)(?![\w-])""")


def scan_project(files):
    found = 0
    for site in value_sites(files):
        if site.prop in ("text-align", "text-align-last") and re.search(r"\bjustify\b(?!-)", site.text, re.I):
            found += 1
            if found > MOST:
                return
            yield Finding(LINE, FAIL, {"file": site.path, "line": site.line}, site.shown, LIMIT)
    for path, text in files:
        if ext(path) not in MARKUP_FILES:
            continue
        t = blank_comments(path, text)
        for m in _CLASS.finditer(t):
            found += 1
            if found > MOST:
                return
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(t, m.start(2))}, f"class {m.group(2)}", LIMIT)
