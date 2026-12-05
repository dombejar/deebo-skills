"""Line C13: never block paste. Accept any text, then check it.

Faults: an `onpaste` attribute that returns false or calls preventDefault;
Vue `@paste.prevent` or Svelte `on:paste|preventDefault`, with any other
modifiers; and a JSX `onPaste`, a paste listener or an `onpaste =` handler
that calls preventDefault or returns false. A handler that stops the paste
and then puts the cleaned text in itself (insertText, setRangeText, a
`.value =`, a React setter fed from the clipboard) accepts the text, so it is left out.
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

ATTR = re.compile(r"""onpaste\s*=\s*(["'])([^"']*)\1""", re.I)
FRAMEWORK = re.compile(r"(?:@|v-on:)paste(?:\.\w+)*\.prevent\b|on:paste(?:\|\w+)*\|preventDefault\b")
STOPS = re.compile(r"preventDefault\s*\(|return\s+false|=>\s*false\b")
# The handler puts the text in itself: it accepts the paste. A React setter
# counts only when the handler reads the clipboard, so setError("...") does not.
PUTS_BACK = re.compile(r"insertText|setRangeText|execCommand|\.value\s*\+?=|textContent\s*=")
SETTER = re.compile(r"\bset[A-Z]\w*\s*\(")
READS = re.compile(r"clipboardData|getData\s*\(")
JSX = re.compile(r"onPaste\s*=\s*\{")
LISTENER = re.compile(r"addEventListener\(\s*(['\"`])paste\1")
PROPERTY = re.compile(r"\.onpaste\s*=")


def _blocks(body: str) -> bool:
    puts_back = PUTS_BACK.search(body) or (SETTER.search(body) and READS.search(body))
    return bool(STOPS.search(body)) and not puts_back


def scan_file(path: str, text: str):
    text = blank_comments(path, text)

    def at(pos, value):
        return Finding(LINE, FAIL, {"file": path, "line": line_of(text, pos)}, value, LIMIT)

    for m in ATTR.finditer(text):
        if _blocks(m.group(2)):
            yield at(m.start(), f'onpaste="{" ".join(m.group(2).split())}"')
    for m in FRAMEWORK.finditer(text):
        yield at(m.start(), m.group(0))
    for m in JSX.finditer(text):
        if _blocks(text[m.end() - 1:matching(text, m.end() - 1) + 1]):
            yield at(m.start(), "onPaste that calls preventDefault")
    for m in LISTENER.finditer(text):
        paren = text.index("(", m.start())
        if _blocks(text[paren:matching(text, paren) + 1]):
            yield at(m.start(), "a paste listener that calls preventDefault")
    for m in PROPERTY.finditer(text):
        brace = text.find("{", m.end())
        end = matching(text, brace) + 1 if 0 <= brace < m.end() + 80 else text.find("\n", m.end())
        if _blocks(text[m.end():len(text) if end < 0 else end]):
            yield at(m.start(), "an onpaste handler that calls preventDefault")
