"""Line R1: a dark surface is dark grey, not black.

The scan reads the dark theme: rules inside @media (prefers-color-scheme:
dark), and rules whose selector names a dark theme (.dark, .dark-mode,
.theme-dark, [data-theme=dark], [data-mode=dark], [data-color-scheme=dark]).
A selector that names the dark theme only inside :not() is not the dark
theme. A background there that is black (each of red, green and blue under
10, fully opaque) is named, and so is a variable defined there for a surface
(its name holds bg, background, surface, canvas or paper) that is black. A
name with backdrop, overlay, scrim or shadow in it is not a surface. In
markup, the Tailwind class dark:bg-black is named, alone or after a screen
size; a see-through black (dark:bg-black/50) and a state (dark:hover:) are
left out. Text, borders
and shadows in black are left to other lines.
"""
from __future__ import annotations

import re

from scanlib import MARKUP_FILES, blank_comments, colors_in, ext, house_result, line_of, style_rules
from uiux_core import FAIL, Finding

LINE = "R1"
HOUSE = house_result(LINE)
BLACK_UNDER = 10
LIMIT = "a dark grey surface, not black"
MOST = 12
_DARK_SELECTOR = re.compile(r"\.(dark|dark-mode|theme-dark)(?![\w-])|\[data-(theme|mode|color-scheme)=['\"]?dark", re.I)
_SURFACE = re.compile(r"^--[\w-]*(bg|background|surface|canvas|paper)[\w-]*$", re.I)
_NOT_SURFACE = re.compile(r"backdrop|overlay|scrim|shadow", re.I)
_SIZES = r"(?:(?:sm|md|lg|xl|2xl):)*"
_TW = re.compile(r"""(class|className)\s*=\s*["'{`][^"'}`]*?(?<![\w:/-])(""" + _SIZES + r"dark:" + _SIZES
                 + r"""bg-black)(?![\w/-])""")
_NOT = re.compile(r":not\([^()]*\)", re.I)


def black(value: str):
    """The black color as written when the value is one opaque black, else None."""
    found = colors_in(value)
    if len(found) != 1 or re.search(r"gradient\(|url\(", value, re.I):
        return None
    written, c = found[0]
    if not (c.startswith("#") and len(c) == 9) or c[7:9] != "ff":
        return None
    return written if max(int(c[i:i + 2], 16) for i in (1, 3, 5)) < BLACK_UNDER else None


def scan_project(files):
    found = 0
    for sr in style_rules(files):
        if not (sr.rule.inside(r"prefers-color-scheme\s*:\s*dark")
                or _DARK_SELECTOR.search(_NOT.sub(" ", sr.rule.selector))):
            continue
        hits = []
        for prop in ("background-color", "background"):
            value = sr.read(prop)
            if value is not None and black(value):
                hits.append((prop, f"{sr.rule.selector.strip()[:60]}: {prop} {black(value)} in the dark theme"))
                break
        for prop, value, pos in sr.rule.decls():
            name = sr.text[pos:pos + len(prop)]
            if prop.startswith("--") and _SURFACE.match(name) and not _NOT_SURFACE.search(name) and black(value):
                hits.append((prop, f"{name}: {black(value)} in the dark theme"))
        for prop, text in hits:
            found += 1
            if found > MOST:
                return
            yield Finding(LINE, FAIL, {"file": sr.path, "line": sr.line_of(prop)}, text, LIMIT)
    for path, text in files:
        if ext(path) not in MARKUP_FILES:
            continue
        t = blank_comments(path, text)
        for m in _TW.finditer(t):
            found += 1
            if found > MOST:
                return
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(t, m.start(2))}, f"class {m.group(2)}", LIMIT)
