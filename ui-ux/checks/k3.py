"""Line K3: Small text is about 2 less than body text.

A page check. Reads the body text size (the size most characters are set
in, outside headings and buttons) and each smaller size that body-style
text uses on the page: sizes are rounded to 0.5 px, and a size counts when
at least 8 characters of text outside headings and buttons are set in it
and it is at least 0.5 px under body. Each such size should be body minus
1.5 to 2.5. Outside that is a fault, named with the size and one element
that uses it; within 0.5 px of the range it is near. Leaves out headings,
buttons, text that is not shown, and sizes bigger than body. It is
literal to the line on purpose: a 12 px tag beside 16 px body is 4 less
and fails, because the line says about 2 less.
"""
from __future__ import annotations

import layoutlib
from scanlib import house_result
from uiux_core import FAIL, NEAR, Finding, number

LINE = "K3"
HOUSE = house_result(LINE)
LOW, HIGH, NEAR_BY = 1.5, 2.5, 0.5
MIN_CHARS = 8
MAX_FINDINGS = 20


def measure(page, run):
    found = layoutlib.texts(page)
    body = layoutlib.body_size(found)
    if not body:
        return
    sizes: dict[float, dict] = {}
    for t in found:
        if t["heading"] or t["button"]:
            continue
        s = round(t["size"] * 2) / 2
        if body - s < 0.5:
            continue
        e = sizes.setdefault(s, {"chars": 0, "element": t["element"]})
        e["chars"] += t["chars"]
    n = 0
    for s in sorted(sizes, reverse=True):
        e = sizes[s]
        if e["chars"] < MIN_CHARS or n >= MAX_FINDINGS:
            continue
        less = body - s
        off = LOW - less if less < LOW else less - HIGH if less > HIGH else 0
        if off <= 0:
            continue
        n += 1
        yield Finding(LINE, NEAR if off <= NEAR_BY else FAIL, {"page": run.label, "element": e["element"]},
                      f"{number(s)} px is {number(less)} less than body {number(body)} px",
                      f"body minus {LOW:g} to {HIGH:g}")
