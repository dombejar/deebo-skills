"""Line K5: A phone screen title is 28 to 40.

A page check, for a phone app only. The screen title is the first h1 shown
on the page (its own text in the h1), or, with no h1, the largest heading
that starts within the first screen (812 px down; the first of equal
ones). Its size outside 28 to 40 px fails; within 1 px of the range it is
near. A page with no such title gets no finding. Leaves out text that is
not shown and headings whose words sit in a child element.
"""
from __future__ import annotations

import layoutlib
from scanlib import house_result
from uiux_core import FAIL, NEAR, Finding, number

LINE = "K5"
HOUSE = house_result(LINE)
LOW, HIGH, NEAR_BY = 28, 40, 1
FIRST_SCREEN = 812


def measure(page, run):
    heads = [t for t in layoutlib.texts(page) if t["heading"]]
    title = next((t for t in heads if t["tag"] == "h1"), None)
    if title is None:
        top = [t for t in heads if t["box"]["t"] < FIRST_SCREEN]
        title = max(top, key=lambda t: t["size"], default=None)
    if title is None:
        return
    s = title["size"]
    off = LOW - s if s < LOW else s - HIGH if s > HIGH else 0
    if off <= 0.005:
        return
    yield Finding(LINE, NEAR if off <= NEAR_BY else FAIL, {"page": run.label, "element": title["element"]},
                  f"title {number(s)} px", f"{LOW} to {HIGH} px")
