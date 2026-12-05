"""Line P11: a hover note holds no step the person must read, and no link or
button. It stays while the pointer is on it. Escape closes it.

The scan half: a hover note (role="tooltip", a tooltip-text or
tooltip-content class, or a bare tooltip class with no such part inside and no data-tip or title) that
holds a link, a button or a field is a fault.

The probe half: for each part whose aria-describedby names a role="tooltip"
note, the pointer rests on the part until the note shows, then moves onto the
note. The note must stay. Then Escape must close it.
"""
from __future__ import annotations

import json
import re

from markup import MARKUP_FILES, blank_comments, elements, line_of, tags
from probelib import block_writes, hover_notes, note_shown, wait_note
from uiux_core import FAIL, WARN, Finding

LINE = "P11"
# The house rule: sure C, and no number in its words, so a broken P11 warns.
HOUSE = WARN
LIMIT = "a hover note holds no link or button"
FILES = MARKUP_FILES

# The note's own element. A bare "tooltip" class is often a wrapper that holds
# the trigger too, so it counts only when it holds no content element.
CONTENT = re.compile(r"(?<![\w-])(?:tooltip-?(?:text|content|inner|body)|tooltiptext)(?![\w-])", re.I)
WRAPPER = re.compile(r"(?<![\w-])tooltip(?![\w-])", re.I)
KINDS = {"a": "link", "button": "button", "input": "field", "select": "field", "textarea": "field"}


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    for el in elements(text, ["div", "span", "p", "section", "aside"]):
        t = el.tag
        note = (t.attr("role") or "").lower() == "tooltip" or CONTENT.search(t.classes())
        wrapper = WRAPPER.search(t.classes()) and not CONTENT.search(el.inner) and not t.has("data-tip", "title")
        if not note and not wrapper:
            continue
        inside = [i for i in tags(el.inner, list(KINDS)) if i.name != "a" or i.has("href")]
        if inside:
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, t.start)},
                          f"a hover note holds a {KINDS[inside[0].name]}", LIMIT)


PROBE_LIMIT = "it stays while the pointer is on it, and Escape closes it"


def measure(page, run):
    block_writes(page)   # it only hovers and presses Escape; the fence is there all the same
    for n in hover_notes(page):
        page.mouse.move(0, 0)
        try:
            page.hover(f'[data-uiux-h="{n["key"]}"]', timeout=3000)
        except Exception:  # covered or gone: this part is not read
            continue
        if wait_note(page, n["tip"]) is None:
            continue
        part = {"page": run.label, "element": n["name"]}
        box = page.locator("[id=%s]" % json.dumps(n["tip"])).bounding_box()
        if box:
            page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, steps=8)
            page.wait_for_timeout(300)
            if not note_shown(page, n["tip"]):
                yield Finding(LINE, FAIL, part, "the hover note goes when the pointer moves onto it", PROBE_LIMIT)
                page.hover(f'[data-uiux-h="{n["key"]}"]')
                wait_note(page, n["tip"])
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        if note_shown(page, n["tip"]):
            yield Finding(LINE, FAIL, part, "Escape does not close the hover note", PROBE_LIMIT)
