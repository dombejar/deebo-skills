"""Line H6: Never turn off zoom.

Reads viewport meta tags (user-scalable=no or 0, maximum-scale of 1 or less),
a Next.js viewport object (userScalable: false, maximumScale: 1 or less), and
CSS rules on html, body or :root that set touch-action to none, or to pan values
without pinch-zoom.
Leaves out: maximum-scale above 1, initial-scale, touch-action: manipulation,
and touch-action on other selectors.
"""
from __future__ import annotations

import re

from scanlib import (ALL_FILES, MARKUP_FILES, SCRIPTS, STYLE_SHEETS, blank_comments,
                     css_rules, house_result, line_of, split_list, tags)
from uiux_core import FAIL, Finding

LINE = "H6"
HOUSE = house_result(LINE)
LIMIT = "never turn off zoom"
FILES = tuple(dict.fromkeys(MARKUP_FILES + SCRIPTS + STYLE_SHEETS))

NO_SCALE = re.compile(r"user-scalable\s*=\s*(?:no|0)\b", re.I)
MAX_SCALE = re.compile(r"maximum-scale\s*=\s*([\d.]+)", re.I)
JS_USER = re.compile(r"\buserScalable\s*:\s*false\b")
JS_MAX = re.compile(r"\bmaximumScale\s*:\s*([\d.]+)")


def _num(s):
    try:
        return float(s.rstrip("."))
    except ValueError:
        return None


def scan_file(path, text):
    text = blank_comments(path, text)
    low = path.lower()
    if not low.endswith(STYLE_SHEETS):
        for tag in tags(text, ["meta"]):
            if (tag.attr("name") or "").strip("'\" ").lower() != "viewport":
                continue
            content = tag.attr("content") or ""
            n = line_of(text, tag.start)
            if NO_SCALE.search(content):
                yield Finding(LINE, FAIL, {"file": path, "line": n}, "viewport user-scalable=no", LIMIT)
            m = MAX_SCALE.search(content)
            if m and (_num(m.group(1)) is not None) and _num(m.group(1)) <= 1:
                yield Finding(LINE, FAIL, {"file": path, "line": n},
                              f"viewport maximum-scale={m.group(1)}", LIMIT)
    if low.endswith(SCRIPTS):
        for m in JS_USER.finditer(text):
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, m.start())},
                          "viewport userScalable: false", LIMIT)
        for m in JS_MAX.finditer(text):
            v = _num(m.group(1))
            if v is not None and v <= 1:
                yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, m.start())},
                              f"viewport maximumScale: {m.group(1)}", LIMIT)
    for r in css_rules(path, text):
        if r.is_at:
            continue
        parts = [" ".join(p.split()) for p in split_list(r.selector)]
        root = next((p for p in parts if p.lower() in ("html", "body", ":root")), None)
        if not root:
            continue
        value = r.get("touch-action")
        if value is None:
            continue
        v = " ".join(value.split()).lower()
        words = v.split()
        if v == "none" or (("pan-x" in words or "pan-y" in words) and "pinch-zoom" not in words):
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, r.start)},
                          f"{root} touch-action: {v}", LIMIT)
