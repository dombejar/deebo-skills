"""Line G2: Every picture has a width and a height.

Reads each <img> tag (any case) in markup and JSX files: it needs `width` and
`height` attributes, or an inline style that sets both. A JSX <Image> (capital
I) needs both, or `fill`. A tag with a JSX spread ({...props}) may carry the
size, so it is left out. Leaves out comments, <picture>, <source>, CSS
background pictures and aspect-ratio.
"""
from __future__ import annotations

import re

from scanlib import MARKUP_FILES, blank_comments, line_of, house_result, jsx_prop_object, style_attr_decls, tags, top_keys
from uiux_core import FAIL, Finding

LINE = "G2"
HOUSE = house_result(LINE)
LIMIT = "give every picture a width and a height"
FILES = MARKUP_FILES


def _style_keys(tag) -> set[str]:
    v = tag.attr("style")
    if v is None:
        return set()
    v = v.strip()
    if v.startswith("{"):   # JSX style={{ width: 1, height: 2 }}
        return {k.lower() for k in top_keys(jsx_prop_object(tag, "style"))}
    return set(style_attr_decls(v))


def _missing(tag, allow_fill: bool) -> str | None:
    if allow_fill and tag.attr("fill") is not None:
        return None
    if re.search(r"\{\s*\.\.\.", tag.attrs):
        return None   # a JSX spread ({...props}) may carry the size: cannot tell
    sk = _style_keys(tag)
    no_w = tag.attr("width") is None and "width" not in sk
    no_h = tag.attr("height") is None and "height" not in sk
    if no_w and no_h:
        return "no width or height"
    return "no width" if no_w else "no height" if no_h else None


def _report(path, text, found, shown, allow_fill):
    for tag in found:
        gap = _missing(tag, allow_fill)
        if gap:
            src = tag.attr("src")
            what = f'<{shown} src="{" ".join(src.split())[:60]}">' if src else f"<{shown}>"
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, tag.start)}, f"{what} with {gap}", LIMIT)


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    yield from _report(path, text, tags(text, ["img"]), "img", False)
    yield from _report(path, text, tags(text, ["Image"], ignore_case=False), "Image", True)
