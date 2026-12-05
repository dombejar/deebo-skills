"""Line Q7: a one-letter shortcut can be turned off or works only with focus.
A shortcut is never the only way. The shortcuts are listed.

Finds a one-letter shortcut on the whole page: a key handler on `document`
or `window` (given inline, or by the name of a function or useCallback in the same file)
that tests one letter with no Ctrl, Meta or Alt test on that line or the two
before it; and a hotkey library bound to one letter. A handler on one element
works only with focus, so it is left out. Whether the shortcut can be turned
off, and whether it is listed, is for a person to read.
"""
from __future__ import annotations

import re

from markup import MARKUP, SCRIPTS, blank_comments, line_of, matching
from uiux_core import FAIL, WARN, Finding

LINE = "Q7"
# The house rule: sure holds H, so a broken Q7 warns.
HOUSE = WARN
LIMIT = "a one-letter shortcut can be turned off, or works only with focus"
FILES = MARKUP + SCRIPTS

LISTEN = re.compile(r"(?<![\w$])(?:document|window|document\.body)\s*\.\s*addEventListener\(\s*(['\"`])key(?:down|up|press)\1\s*,\s*")
PROPERTY = re.compile(r"(?<![\w$])(?:document|window)\s*\.\s*onkey(?:down|up|press)\s*=\s*")
NAME = re.compile(r"[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*")
LETTER = re.compile(r"""\.key(?:\.toLowerCase\(\)|\.toUpperCase\(\))?\s*===?\s*(['"`])(?P<a>[A-Za-z])\1"""
                    r"""|(['"`])(?P<b>[A-Za-z])\3\s*===?\s*[\w.]*\.key\b"""
                    r"""|\bcase\s+(['"`])(?P<c>[A-Za-z])\5\s*:"""
                    r"""|\.code\s*===?\s*(['"`])Key(?P<d>[A-Z])\7""")
MODIFIER = re.compile(r"ctrlKey|metaKey|altKey")
LIBRARY = re.compile(r"(?<![\w$.])(?:useHotkeys|hotkeys|Mousetrap\.bind|mousetrap\.bind)\s*\(\s*(['\"`])([A-Za-z])\1")
NEAR_LINES = 2


def _body(text: str, at: int):
    """(start, end) of the handler that begins at `at`: an inline function, or
    the body of a function the file defines under that name. None if unknown."""
    m = NAME.match(text, at)
    if m and m.group(0) not in ("function", "async") and not re.match(r"\s*(?:=>|\()", text[m.end():]):
        name = re.escape(m.group(0).split(".")[-1])
        found = re.search(r"function\s+" + name + r"\s*\(|(?<![\w$])" + name
                          + r"\s*=\s*(?:useCallback\s*\(\s*)?(?:async\s*)?(?:function\b|\(|[\w$]+\s*=>)", text)
        if not found:
            return None
        at = found.end()
    arrow = re.match(r"\s*(?:async\s*)?(?:\([^()]*\)|[\w$]+)\s*=>\s*", text[at:])
    if arrow and text[at + arrow.end():at + arrow.end() + 1] != "{":
        end = text.find("\n", at)
        return at, len(text) if end < 0 else end  # e => go(e): its body is the rest of the line
    brace = text.find("{", at)
    if brace < 0 or brace > at + 200:
        return None
    return at, matching(text, brace) + 1


def _handlers(text: str):
    for m in LISTEN.finditer(text):
        span = _body(text, m.end())
        if span:
            yield span
    for m in PROPERTY.finditer(text):
        span = _body(text, m.end())
        if span:
            yield span


def scan_file(path: str, text: str):
    text = blank_comments(path, text)

    def at(pos, key):
        return Finding(LINE, FAIL, {"file": path, "line": line_of(text, pos)},
                       f'one-letter shortcut "{key.lower()}" on the whole page', LIMIT)

    seen = set()
    for start, end in _handlers(text):
        for m in LETTER.finditer(text, start, end):
            pos = m.start()
            line_start = pos
            for _ in range(NEAR_LINES + 1):
                line_start = text.rfind("\n", 0, max(line_start - 1, 0)) + 1 if line_start else 0
            line_end = text.find("\n", pos)
            if MODIFIER.search(text[line_start:len(text) if line_end < 0 else line_end]) or pos in seen:
                continue
            seen.add(pos)
            key = next(v for v in (m.group("a"), m.group("b"), m.group("c"), m.group("d")) if v)
            yield at(pos, key)
    for m in LIBRARY.finditer(text):
        yield at(m.start(), m.group(2))
