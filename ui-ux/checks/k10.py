"""Line K10: at most two typefaces.

The scan reads each CSS font-family a rule sets, each variable read through,
and takes its first family: the face the project chose. The rest of the list
are fallbacks. Generic families (sans-serif, system-ui and the like) and the
system stacks (-apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Ubuntu,
SF Pro and the like) are left out. So is a face for code (a rule for code, pre, kbd
or samp, a class for code or highlighting, or a list that ends in
monospace) and an icon font (a name with icon, awesome, glyph or symbol in
it, or a rule on ::before or ::after). A variable cut of a face ("Inter
var") is the same face. The first place a third face is set is named.
@font-face rules only load a face, so they are left out. The font shorthand
and inline styles are not read.
"""
from __future__ import annotations

import re

from scanlib import ICON_FONT, house_result, split_list, style_rules
from uiux_core import FAIL, Finding

LINE = "K10"
HOUSE = house_result(LINE)
FACES = 2   # the line's limit
MOST = 4    # findings at most
GENERIC = {"serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui", "ui-serif", "ui-sans-serif",
           "ui-monospace", "ui-rounded", "math", "emoji", "fangsong", "inherit", "initial", "unset", "revert",
           "-apple-system", "blinkmacsystemfont", "segoe ui", "roboto", "helvetica neue", "arial", "helvetica",
           "noto sans", "apple color emoji", "segoe ui emoji", "segoe ui symbol", "noto color emoji",
           "liberation sans", "ubuntu", "cantarell", "oxygen", "oxygen-sans", "fira sans", "droid sans",
           "sf pro", "sf pro text", "sf pro display", "sf pro rounded", "sf compact", "sf compact text",
           "sf compact display"}
_CODE = re.compile(r"(^|[\s>+~,(])(code|pre|kbd|samp)\b|\.[\w-]*(code|hljs|highlight|prism|mono|syntax)[\w-]*"
                   r"|::?(before|after)\b", re.I)
_CUT = re.compile(r"\s+(var|variable|vf)$", re.I)


def first_face(value: str):
    """The first family of a font-family list that is not generic or a system face, or None."""
    names = [n.strip().strip("'\"").strip() for n in split_list(value)]
    if names and names[-1].lower() in ("monospace", "ui-monospace"):
        return None
    for n in names:
        if n and n.lower() not in GENERIC and "var(" not in n:
            return None if ICON_FONT.search(n) else _CUT.sub("", n)
    return None


def scan_project(files):
    faces: dict[str, str] = {}
    named: set[str] = set()
    found = 0
    for sr in style_rules(files):
        value = sr.read("font-family")
        if value is None or _CODE.search(sr.rule.selector):
            continue
        face = first_face(value)
        if face is None or face.lower() in faces or face.lower() in named:
            continue
        if len(faces) >= FACES:
            named.add(face.lower())
            found += 1
            if found > MOST:
                return
            yield Finding(LINE, FAIL, {"file": sr.path, "line": sr.line_of("font-family")},
                          f'a third typeface "{face}", after {" and ".join(faces.values())}', "at most two typefaces")
        else:
            faces[face.lower()] = face
