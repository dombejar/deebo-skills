"""Line O1: one icon family, so one stroke weight, on a 24 square.

Reads the stroke weight of the icons in each file, as one screen: the
stroke-width (or JSX strokeWidth) of each <svg> icon and the shapes in it,
of each icon component such as <Search strokeWidth={1.5} />, and of CSS rules
for icons. Two or more weights in one file are named at the first that
differs. An <svg> drawn wider or taller than 48, or with a viewBox that is not
square and no size, is a picture or a chart, not an icon. A weight held in a variable cannot be read and is left out. The 24
square is not checked.
"""
from __future__ import annotations

import re

from scanlib import ALL_FILES, MARKUP_FILES, blank_comments, css_rules, ext, house_result, line_of, style_attr_decls, tags
from uiux_core import FAIL, Finding

LINE = "O1"
HOUSE = house_result(LINE)
LIMIT = "one stroke weight for the icons on a screen"
FILES = ALL_FILES
ICON_MAX = 48
SHAPES = ["svg", "path", "line", "circle", "polyline", "polygon", "rect", "ellipse", "g", "use"]
_NUM = re.compile(r"\s*(\d*\.?\d+)\s*(?:px)?\s*")
_ICON_RULE = re.compile(r"icon", re.I)
_SVG_RULE = re.compile(r"(?<![\w-])(svg|path|line|circle|polyline|polygon|rect|ellipse|use)(?![\w-])", re.I)
_NOT_ICON = re.compile(r"chart|graph|plot|map|diagram", re.I)


def _weight(value) -> float | None:
    m = _NUM.fullmatch(value or "")
    return float(m.group(1)) if m else None


def _stroke(tag) -> float | None:
    for name in ("stroke-width", "strokeWidth"):
        v = tag.attr(name)
        if v is not None:
            return _weight(v)
    style = tag.attr("style")
    if style and not style.lstrip().startswith("{"):
        return _weight(style_attr_decls(style).get("stroke-width"))
    return None


def _size(tag) -> float:
    """The larger of an <svg>'s width and height; with neither set, its
    viewBox size, or 0 for a square viewBox (an icon drawn on a 256 grid is
    still an icon)."""
    sizes = [w for w in (_weight(tag.attr("width")), _weight(tag.attr("height"))) if w is not None]
    if sizes:
        return max(sizes)
    nums = re.findall(r"-?\d*\.?\d+", tag.attr("viewBox") or "")
    if len(nums) == 4 and float(nums[2]) != float(nums[3]):
        return max(float(nums[2]), float(nums[3]))
    return 0


def _svg_spans(text: str) -> list[tuple[int, int, bool]]:
    """(start, end, is an icon) for each <svg> ... </svg>."""
    out = []
    for tag in tags(text, ["svg"]):
        close = re.compile(r"</svg\s*>", re.I).search(text, tag.start)
        out.append((tag.start, close.end() if close else len(text), _size(tag) <= ICON_MAX))
    return out


def _markup_weights(text: str):
    spans = _svg_spans(text)

    def where(pos):
        return next((icon for a, b, icon in spans if a <= pos < b), None)

    for tag in tags(text, SHAPES):
        w = _stroke(tag)
        if w is not None and where(tag.start):
            yield w, tag.start
    comps = sorted(set(re.findall(r"<([A-Z][\w.]*)", text)))
    if comps:
        for tag in tags(text, comps, ignore_case=False):
            w = _stroke(tag)
            if w is not None and where(tag.start) is not False:
                yield w, tag.start


def _css_weights(path: str, text: str):
    for rule in css_rules(path, text):
        if rule.is_at:
            continue
        icon = _ICON_RULE.search(rule.selector) or (_SVG_RULE.search(rule.selector)
                                                    and not _NOT_ICON.search(rule.selector))
        if not icon:
            continue
        for prop, value, pos in rule.decls():
            w = _weight(value) if prop == "stroke-width" else None
            if w is not None:
                yield w, pos


def _list(ws: list[float]) -> str:
    shown = [f"{w:g}" for w in ws]
    return shown[0] if len(shown) == 1 else ", ".join(shown[:-1]) + " and " + shown[-1]


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    found = list(_css_weights(path, text))
    if ext(path) in MARKUP_FILES:
        found += list(_markup_weights(text))
    found.sort(key=lambda f: f[1])
    seen: list[float] = []
    first_odd = None
    for w, pos in found:
        if w not in seen:
            seen.append(w)
            if len(seen) == 2:
                first_odd = pos
    if len(seen) >= 2:
        yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, first_odd)},
                      f"stroke weights {_list(seen)} on one screen", LIMIT)
