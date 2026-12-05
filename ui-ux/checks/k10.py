"""Line K10: at most two typefaces.

The scan reads each CSS font-family a rule sets, each variable read through,
and takes its first family: the face the project chose. The rest of the list
are fallbacks. Generic families (sans-serif, system-ui and the like) and the
system stacks (-apple-system, BlinkMacSystemFont, Segoe UI, Roboto) are left
out. So is a face for code: a rule for code, pre, kbd or samp, or a list that
ends in monospace. The first place a third face is set is named. @font-face
rules only load a face, so they are left out. The font shorthand and inline
styles are not read.
"""
from __future__ import annotations

import re

from scanlib import house_result, split_list, style_rules
from uiux_core import FAIL, Finding

LINE = "K10"
HOUSE = house_result(LINE)
MOST = 2
GENERIC = {"serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui", "ui-serif", "ui-sans-serif",
           "ui-monospace", "ui-rounded", "math", "emoji", "fangsong", "inherit", "initial", "unset", "revert",
           "-apple-system", "blinkmacsystemfont", "segoe ui", "roboto", "helvetica neue", "arial", "helvetica",
           "noto sans", "apple color emoji", "segoe ui emoji", "segoe ui symbol", "noto color emoji"}
_CODE = re.compile(r"(^|[\s>+~,(])(code|pre|kbd|samp)\b", re.I)


def first_face(value: str):
    """The first family of a font-family list that is not generic or a system face, or None."""
    names = [n.strip().strip("'\"").strip() for n in split_list(value)]
    if names and names[-1].lower() in ("monospace", "ui-monospace"):
        return None
    for n in names:
        if n and n.lower() not in GENERIC and "var(" not in n:
            return n
    return None


def scan_project(files):
    faces: dict[str, str] = {}
    found = 0
    for sr in style_rules(files):
        value = sr.read("font-family")
        if value is None or _CODE.search(sr.rule.selector):
            continue
        face = first_face(value)
        if face is None or face.lower() in faces:
            continue
        if len(faces) >= 2:
            found += 1
            if found > MOST:
                return
            yield Finding(LINE, FAIL, {"file": sr.path, "line": sr.line_of("font-family")},
                          f'a third typeface "{face}", after {" and ".join(faces.values())}', "at most two typefaces")
        else:
            faces[face.lower()] = face
