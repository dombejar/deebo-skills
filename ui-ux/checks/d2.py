"""Line D2: a confirm button names the action. "Delete", not "OK" or "Yes".

Faults: a button that says a word from VAGUE inside a confirm (a <dialog>,
role="dialog" or "alertdialog", or a modal, dialog or confirm class); and the
browser's own `confirm()`, whose button says OK.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, SCRIPTS, blank_comments, elements, ext, line_of, name_of, tags
from uiux_core import FAIL, WARN, Finding

LINE = "D2"
# The house rule: sure R, and no number in its words, so a broken D2 warns.
HOUSE = WARN
LIMIT = 'names the action: "Delete", not "OK" or "Yes"'
FILES = MARKUP_FILES + SCRIPTS

# A confirm button that says only one of these does not name the action.
VAGUE = ("ok", "okay", "yes", "sure", "confirm", "yes, i'm sure", "yes, i am sure", "accept")

CONFIRM = re.compile(r"(?<![\w-])(?:modal|dialog|confirm|confirmation|alert-dialog)(?![\w-])", re.I)
# In a script, any confirm(...) call. In markup, only the clear forms, so a
# sentence such as "confirm (once)" is not read as a call.
CALL_SCRIPT = re.compile(r"(?<![\w$.])(?:window\.)?confirm\s*\(")
CALL_MARKUP = re.compile(r"window\.confirm\s*\(|return\s+confirm\s*\(")


def _confirm(t) -> bool:
    return (t.name == "dialog" or (t.attr("role") or "").lower() in ("dialog", "alertdialog")
            or bool(CONFIRM.search(t.classes())))


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    seen = set()
    for box in elements(text, ["dialog", "div", "section", "aside", "form"]):
        if not _confirm(box.tag):
            continue
        found = [(b.tag.start, name_of(b)) for b in elements(box.inner, ["button", "a"])]
        found += [(t.start, t.attr("value") or "") for t in tags(box.inner, ["input"])
                  if (t.attr("type") or "").lower() in ("submit", "button")]
        for pos, name in found:
            pos += box.inner_start
            if pos not in seen and name.lower().strip(" .!") in VAGUE:
                seen.add(pos)
                yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, pos)},
                              f'confirm button "{name.strip()}"', LIMIT)
    call = CALL_SCRIPT if ext(path) in SCRIPTS else CALL_MARKUP
    for m in call.finditer(text):
        before = text[max(0, m.start() - 12):m.start()]
        if re.search(r"function\s*$", before):
            continue  # a function named confirm, not a call
        yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, m.start())},
                      "window.confirm: its button says OK", LIMIT)
