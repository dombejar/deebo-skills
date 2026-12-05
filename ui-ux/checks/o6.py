"""Line O6: a button with only an icon has a name.

The scan reads pages and components. A button (a <button>, or a part with
role="button") that holds an icon (an <svg>, an <img>, an <i>, an icon-font
span such as material-icons, or a component named ...Icon or Icon...) and no
words is named when it has no aria-label, aria-labelledby or title, its picture
has no alt, its svg has no <title>, and the icon itself has no aria-label or
title. An icon font's word ("delete") is not a
name. A button whose words come from code ({label}, {{ label }}), or whose
attributes come from a spread ({...props}) or an Angular binding, is not judged.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, blank_comments, elements, line_of, words
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "O6"
HOUSE = house_result(LINE)
FILES = MARKUP_FILES
LIMIT = "an aria-label, a title or words a screen reader can read"

ICON_CLASS = r"(?:material-icons|material-symbols[\w-]*|icon|icons|fa|fas|far|fab|fa-[\w-]+|bi|bi-[\w-]+|glyphicon[\w-]*|lucide[\w-]*)"
ICON = re.compile(r"<svg\b|<img\b|<i\b|<(?:[A-Z]\w*Icon|Icon[A-Z]?\w*|Fa[A-Z]\w*|Md[A-Z]\w*|Bi[A-Z]\w*)\b"
                  r"|class(?:Name)?\s*=\s*[\"'][^\"']*(?<![\w-])" + ICON_CLASS + r"(?![\w-])")
ICON_FONT = re.compile(r"<(span|i)\b[^>]*class(?:Name)?\s*=\s*[\"'][^\"']*(?<![\w-])" + ICON_CLASS
                       + r"(?![\w-])[^\"']*[\"'][^>]*>.*?</\1\s*>", re.S)
SVG = re.compile(r"<svg\b.*?</svg\s*>", re.S)
SVG_NAME = re.compile(r"<svg\b[^>]*\baria-label\s*=\s*[\"'][^\"']+|<title\b[^>]*>\s*[^<\s]", re.S)
# A name on the icon itself, as <TrashIcon aria-label="Delete" /> or <i title="Delete">, names the button.
ICON_NAME = re.compile(r"<[\w.-]+\b[^>]*\b(?:aria-label|aria-labelledby|title)\s*=\s*(?:\"[^\"]*\S[^\"]*\"|'[^']*\S[^']*'|\{)", re.S)
ALT = re.compile(r"<img\b[^>]*\balt\s*=\s*(?:\"[^\"]*\S[^\"]*\"|'[^']*\S[^']*'|\{)", re.S)
CODE = re.compile(r"\{\{|\{(?!/)")


def _named(tag) -> bool:
    """An aria-label, aria-labelledby or title with something in it (a binding counts)."""
    if re.search(r"\{\s*\.\.\.|\[(?:attr\.)?(?:aria-label|aria-labelledby|title)\]", tag.attrs):
        return True   # a spread ({...props}) or an Angular binding may carry the name
    return any((tag.attr(a) or "").strip() for a in ("aria-label", "ariaLabel", "aria-labelledby", "title"))


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    for el in elements(text, ["button", "a", "div", "span"]):
        tag = el.tag
        if tag.name != "button" and (tag.attr("role") or "").strip() != "button":
            continue
        inner = el.inner
        if not ICON.search(inner) or _named(tag) or ALT.search(inner) or SVG_NAME.search(inner) or ICON_NAME.search(inner):
            continue
        rest = SVG.sub(" ", ICON_FONT.sub(" ", inner))
        rest = re.sub(r"<[^>]*>", " ", rest)   # tags, with their attributes
        if CODE.search(rest) or words(rest):
            continue  # words, or words from code
        yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, tag.start)},
                      "a button with only an icon has no name", LIMIT)
