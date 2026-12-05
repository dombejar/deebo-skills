"""Line D2: a confirm button names the action. "Delete", not "OK" or "Yes".

Faults: a button that says a word from VAGUE inside a confirm (a <dialog>,
role="dialog" or "alertdialog", or a modal, dialog or confirm class); and the
browser's own `confirm()`, whose button says OK. A method named confirm, a
call with an options object, and a file that names its own confirm (a hook
or an import) are left out.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, SCRIPTS, blank_comments, elements, ext, line_of, matching, name_of, tags
from uiux_core import FAIL, WARN, Finding

LINE = "D2"
# The house rule: sure R, and no number in its words, so a broken D2 warns.
HOUSE = WARN
LIMIT = 'names the action: "Delete", not "OK" or "Yes"'
FILES = MARKUP_FILES + SCRIPTS

# A confirm button that says only one of these does not name the action.
VAGUE = ("ok", "okay", "yes", "sure", "confirm", "yes, i'm sure", "yes, i am sure")

CONFIRM = re.compile(r"(?<![\w-])(?:modal|dialog|confirm|confirmation|alert-dialog)(?![\w-])", re.I)
OWN = re.compile(r"(?:const|let|var)\s+(?:\{[^}]*\bconfirm\b[^}]*\}|confirm)\s*=|import\b[^;]*\bconfirm\b|function\s+confirm\b")
CALL = re.compile(r"(?<![\w$.])(?:window\.)?confirm\s*\(")
# In markup, a call sits only in a <script> block or an on... attribute, so a
# sentence such as "confirm (once)" is not read as one.
CODE = re.compile(r"<script\b[^>]*>.*?</script\s*>|\bon\w+\s*=\s*(\"[^\"]*\"|'[^']*')", re.S | re.I)


def _confirm(t) -> bool:
    return (t.name in ("dialog", "Dialog", "Modal", "AlertDialog") or (t.attr("role") or "").lower() in ("dialog", "alertdialog")
            or bool(CONFIRM.search(t.classes())))


def _calls(text: str, start: int = 0, end: int | None = None):
    """Each confirm(...) call between start and end, not a method or function named confirm."""
    for m in CALL.finditer(text, start, len(text) if end is None else end):
        before = text[max(0, m.start() - 16):m.start()]
        close = matching(text, m.end() - 1)
        if re.search(r"(?:function|async|get|set|static)\s*$", before) or re.match(r"\s*\{", text[close + 1:]):
            continue
        if re.match(r"\s*\{", text[m.end():]):
            continue  # confirm({...}): a library's own dialog, not the browser's
        yield m


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    seen = set()
    for box in elements(text, ["dialog", "div", "section", "aside", "form", "Dialog", "Modal", "AlertDialog"]):
        if not _confirm(box.tag):
            continue
        found = [(b.tag.start, name_of(b)) for b in elements(box.inner, ["button", "a", "Button"])]
        found += [(t.start, t.attr("value") or "") for t in tags(box.inner, ["input"])
                  if (t.attr("type") or "").lower() in ("submit", "button")]
        for pos, name in found:
            pos += box.inner_start
            if pos not in seen and name.lower().strip(" .!") in VAGUE:
                seen.add(pos)
                yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, pos)},
                              f'confirm button "{name.strip()}"', LIMIT)
    if OWN.search(text):
        return  # the file names its own confirm (a hook, an import), so a call is not the browser's
    spans = [(0, len(text))] if ext(path) in SCRIPTS else [m.span() for m in CODE.finditer(text)]
    for a, b in spans:
        for m in _calls(text, a, b):
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, m.start())},
                          "window.confirm: its button says OK", LIMIT)
