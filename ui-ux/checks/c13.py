"""Line C13: never block paste. Accept any text, then check it.

Faults: `onpaste="return false"`; a JSX `onPaste`, Vue `@paste.prevent` or
Svelte `on:paste|preventDefault` that stops it; and a paste listener or
`onpaste =` handler in a script that calls `preventDefault` or returns false.
"""
from __future__ import annotations

import re

from markup import MARKUP, SCRIPTS, blank_comments, line_of, matching
from uiux_core import FAIL, WARN, Finding

LINE = "C13"
# The house rule: sure C, and no number in its words, so a broken C13 warns.
HOUSE = WARN
LIMIT = "never block paste: accept any text, then check it"
FILES = MARKUP + SCRIPTS

ATTR = re.compile(r"""onpaste\s*=\s*(["'])\s*return\s+false\s*;?\s*\1""", re.I)
FRAMEWORK = re.compile(r"@paste\.prevent|v-on:paste\.prevent|on:paste\|preventDefault")
STOPS = re.compile(r"preventDefault\s*\(|return\s+false")
JSX = re.compile(r"onPaste\s*=\s*\{")
LISTENER = re.compile(r"addEventListener\(\s*(['\"`])paste\1")
PROPERTY = re.compile(r"\.onpaste\s*=")


def scan_file(path: str, text: str):
    text = blank_comments(path, text)

    def at(pos, value):
        return Finding(LINE, FAIL, {"file": path, "line": line_of(text, pos)}, value, LIMIT)

    for m in ATTR.finditer(text):
        yield at(m.start(), 'onpaste="return false"')
    for m in FRAMEWORK.finditer(text):
        yield at(m.start(), m.group(0))
    for m in JSX.finditer(text):
        if STOPS.search(text[m.end() - 1:matching(text, m.end() - 1) + 1]):
            yield at(m.start(), "onPaste that calls preventDefault")
    for m in LISTENER.finditer(text):
        paren = text.index("(", m.start())
        if STOPS.search(text[paren:matching(text, paren) + 1]):
            yield at(m.start(), "a paste listener that calls preventDefault")
    for m in PROPERTY.finditer(text):
        brace = text.find("{", m.end())
        end = matching(text, brace) + 1 if 0 <= brace < m.end() + 80 else text.find("\n", m.end())
        if STOPS.search(text[m.end():len(text) if end < 0 else end]):
            yield at(m.start(), "an onpaste handler that calls preventDefault")
