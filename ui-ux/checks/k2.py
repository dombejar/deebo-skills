"""Line K2: Body text on a desktop tool is 13 to 14. No text under 10.

A page check, for a desktop app only. Reads the body text size (the size
most characters are set in, outside headings and buttons) and each shown
text. Body text outside 13 to 14 px fails; within 0.5 px of the range it is
near. Each text under 10 px fails and is named (up to 20 a page). Leaves out
text that is not shown and pages with no text outside headings and buttons.
"""
from __future__ import annotations

import layoutlib
from scanlib import house_result
from uiux_core import FAIL, NEAR, Finding, number

LINE = "K2"
HOUSE = house_result(LINE)
LOW, HIGH, NEAR_BY = 13, 14, 0.5
SMALL_MIN = 10
MAX_SMALL = 20


def measure(page, run):
    found = layoutlib.texts(page)
    body = layoutlib.body_size(found)
    if body is not None and not (LOW <= body <= HIGH):
        off = LOW - body if body < LOW else body - HIGH
        user = next(t for t in found if not t["heading"] and not t["button"] and round(t["size"], 1) == body)
        yield Finding(LINE, NEAR if off <= NEAR_BY else FAIL, {"page": run.label, "element": user["element"]},
                      f"body text {number(body)} px", f"{LOW} to {HIGH} px")
    n = 0
    for t in found:
        if t["size"] < SMALL_MIN and n < MAX_SMALL:
            n += 1
            yield Finding(LINE, FAIL, {"page": run.label, "element": t["element"]},
                          f"{number(t['size'])} px", f"{SMALL_MIN} px or more")
