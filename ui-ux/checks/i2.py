"""Line I2: never `transition: all`. Name each property."""
from __future__ import annotations

import re

from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "I2"
# Its words give no number, so by the house rule its fails show as warn.
HOUSE = house_result(LINE)
LIMIT = "name each property, never all"
STYLE_SHEETS = (".css", ".scss", ".sass", ".less")
FILES = (".css", ".scss", ".sass", ".less", ".html", ".htm", ".js", ".jsx", ".mjs",
         ".ts", ".tsx", ".vue", ".svelte", ".astro")

# CSS `transition: ...`, `transition-property: ...`, vendor prefixes, and the
# JS style key `transitionProperty`.
DECL = re.compile(r"(?<![\w])((?:-[a-z]+-)?transition(?:-property)?|transitionProperty)\s*:\s*")
# The Tailwind class that sets transition-property: all.
CLASS = re.compile(r"(?<![\w-])transition-all(?![\w-])")


COMMENT = re.compile(r"/\*.*?\*/|<!--.*?-->", re.S)
MAX_VALUE = 400


def _blank_comments(text: str) -> str:
    """Comments become spaces; newlines stay, so line numbers hold."""
    return COMMENT.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)


def _value(text: str, start: int) -> str:
    quote = text[start] if start < len(text) and text[start] in "'\"`" else ""
    if quote:
        end = text.find(quote, start + 1)
        end = len(text) if end < 0 else end
        return text[start + 1:end][:MAX_VALUE]
    # An unquoted value ends at ; { } a quote, < or >, or a newline. A list
    # that ends a line with a comma goes on to the next line.
    end = start
    while end < len(text) and end - start < MAX_VALUE:
        ch = text[end]
        if ch in ";{}'\"`<>":
            break
        if ch == "\n" and not text[start:end].rstrip().endswith(","):
            break
        end += 1
    return text[start:end]


def _names_all(value: str) -> bool:
    # `all` may stand anywhere in a part: `all 1s`, `0.3s ease all`.
    for seg in value.split(","):
        words = seg.strip().strip("'\"`").split()
        if any(w.lower() == "all" for w in words):
            return True
    return False


def scan_file(path: str, text: str):
    text = _blank_comments(text)
    for m in DECL.finditer(text):
        value = _value(text, m.end())
        if _names_all(value):
            n = text.count("\n", 0, m.start()) + 1
            shown = f"{m.group(1)}: {' '.join(value.split())}"
            yield Finding(LINE, FAIL, {"file": path, "line": n}, shown, LIMIT)
    if path.lower().endswith(STYLE_SHEETS):
        return  # a style sheet defines .transition-all; the rule above holds it
    for m in CLASS.finditer(text):
        n = text.count("\n", 0, m.start()) + 1
        yield Finding(LINE, FAIL, {"file": path, "line": n}, "class transition-all", LIMIT)
