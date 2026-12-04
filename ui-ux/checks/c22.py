"""Line C22: avoid a greyed-out button. If one is needed, it has an inactive
look that a keyboard can still reach, and it says why.

Faults: a button with `disabled` (a keyboard cannot reach it), and a button
with `aria-disabled` that names no reason (no `aria-describedby`).
"""
from __future__ import annotations

from markup import MARKUP_FILES, blank_comments, elements, line_of, name_of, tags
from uiux_core import FAIL, WARN, Finding

LINE = "C22"
# The house rule: sure holds H, so a broken C22 warns.
HOUSE = WARN
LIMIT = "no greyed-out button; if one is needed, aria-disabled, and it says why"
FILES = MARKUP_FILES


def _on(t, *names) -> bool:
    v = t.attr(*names)
    return v is not None and v.strip().lower() != "false"


def buttons(text: str):
    """(tag, name) for each <button> and each submit or button <input>."""
    for el in elements(text, ["button"]):
        yield el.tag, name_of(el)
    for t in tags(text, ["input"]):
        if (t.attr("type") or "").lower() in ("submit", "button"):
            yield t, t.attr("value") or ""


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    for t, name in buttons(text):
        if _on(t, "disabled", ":disabled"):
            value = f'button "{name}" is disabled'
        elif _on(t, "aria-disabled", "ariaDisabled") and not t.has("aria-describedby", "ariaDescribedby"):
            value = f'button "{name}" says no reason'
        else:
            continue
        yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, t.start)}, value, LIMIT)
