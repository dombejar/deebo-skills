"""Line C19: the form checks and shows its own errors. It does not rely on the
browser's "required" check.

A <form> with no `novalidate` that holds a field with `required`, `pattern`
or `minlength` is a fault: the browser's own bubble shows the error.
"""
from __future__ import annotations

from markup import MARKUP_FILES, blank_comments, elements, line_of, tags
from uiux_core import FAIL, WARN, Finding

LINE = "C19"
# The house rule: sure C, and no number in its words, so a broken C19 warns.
HOUSE = WARN
LIMIT = "novalidate, and the form shows its own errors"
FILES = MARKUP_FILES


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    for form in elements(text, ["form"]):
        off = form.tag.attr("novalidate", "noValidate")
        if off is not None and off.strip().lower() != "false":
            continue
        if any(t.has("required", "pattern", "minlength", "minLength")
               for t in tags(form.inner, ["input", "select", "textarea"])):
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, form.tag.start)},
                          "a form that leans on the browser's own check", LIMIT)
