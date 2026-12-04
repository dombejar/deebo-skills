"""Line I2: never `transition: all`. Name each property."""
from __future__ import annotations

import re

from uiux_core import FAIL, Finding

LINE = "I2"
LIMIT = "name each property, never all"
STYLE_SHEETS = (".css", ".scss", ".sass", ".less")
FILES = (".css", ".scss", ".sass", ".less", ".html", ".htm", ".js", ".jsx", ".mjs",
         ".ts", ".tsx", ".vue", ".svelte", ".astro")

# CSS `transition: ...`, `transition-property: ...`, vendor prefixes, and the
# JS style key `transitionProperty`.
DECL = re.compile(r"(?<![\w])((?:-[a-z]+-)?transition(?:-property)?|transitionProperty)\s*:\s*")
# The Tailwind class that sets transition-property: all.
CLASS = re.compile(r"(?<![\w-])transition-all(?![\w-])")


def _value(text: str, start: int) -> str:
    quote = text[start] if start < len(text) and text[start] in "'\"`" else ""
    if quote:
        end = text.find(quote, start + 1)
        end = len(text) if end < 0 else end
        return text[start + 1:end]
    end = start
    while end < len(text) and text[end] not in ";{}\n":
        end += 1
    return text[start:end]


def _names_all(value: str) -> bool:
    for seg in value.split(","):
        words = seg.strip().strip("'\"`").split()
        if words and words[0].lower() == "all":
            return True
    return False


def scan_file(path: str, text: str):
    for m in DECL.finditer(text):
        value = _value(text, m.end())
        if _names_all(value):
            n = text.count("\n", 0, m.start()) + 1
            shown = f"{m.group(1)}: {value.strip()}"
            yield Finding(LINE, FAIL, {"file": path, "line": n}, shown, LIMIT)
    if path.lower().endswith(STYLE_SHEETS):
        return  # a style sheet defines .transition-all; the rule above holds it
    for m in CLASS.finditer(text):
        n = text.count("\n", 0, m.start()) + 1
        yield Finding(LINE, FAIL, {"file": path, "line": n}, "class transition-all", LIMIT)
