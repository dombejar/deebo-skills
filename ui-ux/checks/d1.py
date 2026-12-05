"""Line D1: a button says what it does, in sentence case. "Save the key", not "Continue".

Reads the words of each button: a <button>, a submit or button <input>, and
an element with role="button". Faults: a vague word from VAGUE, and words
not in sentence case (Title Case, or ALL CAPS). A two-word button whose
second word is a name ("Open Slack") also reads as Title Case: it warns.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, blank_comments, elements, line_of, name_of, tags
from uiux_core import FAIL, WARN, Finding

LINE = "D1"
# The house rule: sure C, and no number in its words, so a broken D1 warns.
HOUSE = WARN
LIMIT = 'says what it does, in sentence case: "Save the key", not "Continue"'
FILES = MARKUP_FILES

# A button that says only one of these does not say what it does.
VAGUE = ("continue", "next", "submit", "proceed", "go", "go ahead", "click", "click here", "here")
# Small words that stay small in a title; they do not show sentence case.
SMALL = ("a", "an", "the", "and", "or", "but", "of", "to", "in", "on", "for", "at", "by", "with",
         "as", "from", "into", "your", "my")


def buttons(text: str):
    """(offset, words) of each button in the file."""
    for el in elements(text, ["button", "Button"]):
        yield el.tag.start, name_of(el)
    for t in tags(text, ["input"]):
        if (t.attr("type") or "").lower() in ("submit", "button"):
            yield t.start, t.attr("value") or ""
    for el in elements(text, ["a", "div", "span"]):
        if (el.tag.attr("role") or "").lower() == "button":
            yield el.tag.start, name_of(el)


def not_sentence_case(name: str) -> bool:
    letters = re.sub(r"[^A-Za-z]", "", name)
    if len(letters) >= 4 and letters.isupper():
        return True
    rest = re.findall(r"[A-Za-z][\w']*", name)[1:]
    # An acronym (CSV, PDF) keeps its capitals in sentence case.
    big = [w for w in rest if w.lower() not in SMALL and not (len(w) >= 2 and w.isupper())]
    small_capped = [w for w in rest if w.lower() in SMALL and w[0].isupper()]
    if not big or not all(w[0].isupper() for w in big):
        return False
    # "Save Changes" and "Sign Up" are Title Case. With more words, one capital
    # word is likely a name ("Sign in with Google"), so it takes two, or a capped small word.
    return len(rest) == 1 or len(big) >= 2 or bool(small_capped)


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    for pos, name in buttons(text):
        name = name.strip()
        if not name:
            continue
        if name.lower().strip(" .!?>…→") in VAGUE:
            value = f'button "{name}"'
        elif not_sentence_case(name):
            value = f'button "{name}" is not in sentence case'
        else:
            continue
        yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, pos)}, value, LIMIT)
