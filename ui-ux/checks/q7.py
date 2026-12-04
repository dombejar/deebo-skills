"""Line Q7: a one-letter shortcut can be turned off or works only with focus.
A shortcut is never the only way. The shortcuts are listed.

Finds a one-letter shortcut on the whole page: a key listener on `document`
or `window` that tests one letter with no Ctrl, Meta or Alt, and a hotkey
library bound to one letter. A listener on one element works only with
focus, so it is left out. Whether the shortcut can be turned off, and whether
it is listed, is for a person to read.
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

LISTEN = re.compile(r"(?<![\w$])(?:document|window|document\.body)\s*\.\s*addEventListener\(\s*(['\"`])key(?:down|up|press)\1")
PROPERTY = re.compile(r"(?<![\w$])(?:document|window)\s*\.\s*onkey(?:down|up|press)\s*=")
LETTER = re.compile(r"""\.key\s*===?\s*(['"`])(?P<a>[A-Za-z])\1"""
                    r"""|(['"`])(?P<b>[A-Za-z])\3\s*===?\s*[\w.]*\.key\b"""
                    r"""|\bcase\s+(['"`])(?P<c>[A-Za-z])\5\s*:"""
                    r"""|\.code\s*===?\s*(['"`])Key(?P<d>[A-Z])\7""")
MODIFIER = re.compile(r"ctrlKey|metaKey|altKey")
LIBRARY = re.compile(r"(?<![\w$.])(?:useHotkeys|hotkeys|Mousetrap\.bind|mousetrap\.bind)\s*\(\s*(['\"`])([A-Za-z])\1")


def _handlers(text: str):
    """(start, end) of each page-wide key handler."""
    for m in LISTEN.finditer(text):
        paren = text.index("(", text.index("addEventListener", m.start()))
        yield m.start(), matching(text, paren) + 1
    for m in PROPERTY.finditer(text):
        brace = text.find("{", m.end())
        yield m.start(), (matching(text, brace) + 1 if brace >= 0 else len(text))


def scan_file(path: str, text: str):
    text = blank_comments(path, text)

    def at(pos, key):
        return Finding(LINE, FAIL, {"file": path, "line": line_of(text, pos)},
                       f'one-letter shortcut "{key.lower()}" on the whole page', LIMIT)

    for start, end in _handlers(text):
        body = text[start:end]
        if MODIFIER.search(body):
            continue
        for m in LETTER.finditer(body):
            key = next(v for v in (m.group("a"), m.group("b"), m.group("c"), m.group("d")) if v)
            yield at(start + m.start(), key)
    for m in LIBRARY.finditer(text):
        yield at(m.start(), m.group(2))
