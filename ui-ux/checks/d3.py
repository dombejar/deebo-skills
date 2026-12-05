"""Line D3: an error says what happened and how to fix it. Never "Error"
alone. It does not blame the person.

Reads the words of each error: an element with role="alert" or an error,
invalid-feedback or alert-danger class, and the text given to alert(), setError(),
showError() or toast.error(). Faults: words from VAGUE alone, and a phrase
from BLAME.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, SCRIPTS, blank_comments, elements, line_of
from uiux_core import FAIL, WARN, Finding

LINE = "D3"
# The house rule: sure R, and no number in its words, so a broken D3 warns.
HOUSE = WARN
LIMIT = "says what happened and how to fix it, and does not blame the person"
FILES = MARKUP_FILES + SCRIPTS

# An error that says only one of these does not say what happened.
VAGUE = ("error", "an error occurred", "an error has occurred", "something went wrong", "oops",
         "invalid", "invalid input", "invalid value", "failed", "unknown error")
# An error that holds one of these blames the person.
BLAME = ("you entered", "you did not", "you didn't", "you forgot", "you failed", "your mistake", "illegal")

# An error class. Not a bare "danger" or "invalid", which also mark badges and states.
ERROR_CLASS = re.compile(r"(?:^|[\s_-])(?:error|errors)(?:$|[\s_-])|invalid-feedback|alert-danger", re.I)
CALL = re.compile(r"(?<![\w$.])(?:alert|setError|showError|toast\.error|notify\.error|message\.error)"
                  r"\(\s*(['\"`])(.*?)\1", re.S)


def problem(words: str) -> str:
    """Why these error words break the line, or ""."""
    plain = " ".join(words.split())
    if plain.lower().strip(" .!…") in VAGUE:
        return f'error "{plain}"'
    if any(b in plain.lower() for b in BLAME):
        return f'error blames the person: "{plain}"'
    return ""


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    seen = set()
    for el in elements(text, ["p", "div", "span", "small", "li", "output", "strong"]):
        t = el.tag
        if (t.attr("role") or "").lower() != "alert" and not ERROR_CLASS.search(t.classes()):
            continue
        value = problem(el.text)
        n = line_of(text, t.start)
        if value and (n, value) not in seen:
            seen.add((n, value))
            yield Finding(LINE, FAIL, {"file": path, "line": n}, value, LIMIT)
    for m in CALL.finditer(text):
        value = problem(m.group(2))
        if value:
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, m.start())}, value, LIMIT)
