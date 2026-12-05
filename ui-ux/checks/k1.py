"""Line K1: Body text on a phone is 16 or more. No text under 11.

A page check, for a phone app only. Reads the body text size (the size most
characters are set in, outside headings and buttons) and each shown text.
Body text under 16 px fails; from 15.5 px it is near. Each text under 11 px
fails and is named (up to 20 a page). Leaves out text that is not shown and
pages with no text outside headings and buttons (no body size to read).
"""
from __future__ import annotations

import layoutlib
from scanlib import house_result
from uiux_core import FAIL, Finding, judge, number

LINE = "K1"
HOUSE = house_result(LINE)
BODY_MIN = 16
BODY_NEAR = 0.5
SMALL_MIN = 11
MAX_SMALL = 20


def measure(page, run):
    found = layoutlib.texts(page)
    body = layoutlib.body_size(found)
    if body is not None:
        result = judge(body, BODY_MIN, BODY_NEAR)
        if result != "pass":
            user = next(t for t in found if not t["heading"] and not t["button"] and round(t["size"], 1) == body)
            yield Finding(LINE, result, {"page": run.label, "element": user["element"]},
                          f"body text {number(body)} px", f"{BODY_MIN} px or more")
    n = 0
    for t in found:
        if t["size"] < SMALL_MIN and n < MAX_SMALL:
            n += 1
            yield Finding(LINE, FAIL, {"page": run.label, "element": t["element"]},
                          f"{number(t['size'])} px", f"{SMALL_MIN} px or more")
