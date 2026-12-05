"""Line C12: each field sets its type, its keyboard and its autofill name.

Reads each <input> a person types into. Faults: no `type`; no
`autocomplete`; and a `type="text"` field for a number (a postcode, a one-time
code, a phone, an amount) with no `inputmode`.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, NOT_TYPED, blank_comments, line_of, plain_name, tags
from uiux_core import FAIL, WARN, Finding

LINE = "C12"
# The house rule: sure C, and no number in its words, so a broken C12 warns.
HOUSE = WARN
LIMIT = "a type, a keyboard and an autofill name"
FILES = MARKUP_FILES

# A field for a number, even run together ("zipcode", "phonenumber").
NUMBERS = re.compile(r"zip|postcode|postal|otp|\bpin\b|cvc|cvv|phone|\btel\b|mobile|amount|\bqty\b|quantity|verification")
NUMBER_AUTOFILL = re.compile(r"^(?:postal-code|tel(?:-[\w-]+)?|one-time-code|cc-number|cc-csc|bday-(?:day|month|year))$")


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    for t in tags(text, ["input"]):
        if "{..." in t.attrs:
            continue  # a JSX spread may set any of them
        kind = t.attr("type")
        if kind is not None and kind.strip().lower() in NOT_TYPED:
            continue
        missing = []
        if kind is None:
            missing.append("no type")
        if not t.has("autocomplete", "autoComplete"):
            missing.append("no autocomplete")
        if ((kind or "text").strip().lower() == "text" and not t.has("inputmode", "inputMode")
                and (NUMBERS.search(plain_name(t.attr("name"), t.attr("id")))
                     or NUMBER_AUTOFILL.match((t.attr("autocomplete", "autoComplete") or "").strip().lower()))):
            missing.append("no inputmode")
        if missing:
            shown = t.attr("name") or t.attr("id") or "input"
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, t.start)},
                          f'input "{shown}": {", ".join(missing)}', LIMIT)
