"""Line G6: The top fonts are loaded early, each with a matched fallback, and each says how it loads.

Reads style sheets and markup together. Three faults: an @font-face (or a
Google Fonts link) with no font-display; url() fonts with no @font-face that
sets size-adjust or ascent-override; an HTML project with url() fonts and no
<link rel="preload" as="font">. A project that imports next/font skips the
last two. Leaves out comments and fonts loaded some other way (JS).
"""
from __future__ import annotations

import re

from scanlib import MARKUP, SCRIPTS, STYLE_FILES, blank_comments, css_rules, ext, house_result, line_of, tags
from uiux_core import FAIL, Finding

LINE = "G6"
HOUSE = house_result(LINE)
LIMIT = "each font loads early, with a matched fallback and a font-display"

NEXT_FONT = re.compile(r"""(?:from\s*|import\s*\(?\s*|require\s*\(\s*)["']next/font""")


def scan_project(files):
    faces = []     # (path, text, rule)
    html_files = []
    next_font = False
    preload = False
    for path, text in files:
        e = ext(path)
        clean = blank_comments(path, text)
        if e in SCRIPTS and NEXT_FONT.search(clean):
            next_font = True
        if e in STYLE_FILES:
            for rule in css_rules(path, clean):
                if rule.is_at and rule.prelude.lower().startswith("@font-face"):
                    faces.append((path, clean, rule))
        if e in MARKUP:
            for tag in tags(clean, ["link"]):
                href = tag.attr("href") or ""
                if "fonts.googleapis.com/css" in href and "display=" not in href:
                    yield Finding(LINE, FAIL, {"file": path, "line": line_of(clean, tag.start)},
                                  "Google Fonts link with no display=", LIMIT)
                if (tag.attr("rel") or "").lower() == "preload" and (tag.attr("as") or "").lower() == "font":
                    preload = True
        if e in (".html", ".htm"):
            html_files.append(path)
    for path, clean, rule in faces:
        # A local() face is a fallback: it loads nothing, so it needs no font-display.
        if "url(" in (rule.get("src") or "").lower() and rule.get("font-display") is None:
            fam = (rule.get("font-family") or "").strip("\"' ")
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(clean, rule.start)},
                          f'@font-face "{fam}" with no font-display', LIMIT)
    if next_font:
        return
    first = next((f for f in faces if "url(" in (f[2].get("src") or "").lower()), None)
    if not first:
        return
    where = {"file": first[0], "line": line_of(first[1], first[2].start)}
    if not any(r.get("size-adjust") is not None or r.get("ascent-override") is not None for _, _, r in faces):
        yield Finding(LINE, FAIL, where, "no matched fallback (@font-face with size-adjust)", LIMIT)
    if html_files and not preload:
        yield Finding(LINE, FAIL, where, 'no <link rel="preload" as="font">', LIMIT)
