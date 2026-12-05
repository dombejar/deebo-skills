"""Line K7: A heading or a button has a line height of 1 to 1.35.

A page check. Reads each shown heading and each button's text, and its line
height as a ratio of its size (line-height normal is measured, as the
browser sets it: about 1.15 for most fonts, so a button left at its default
passes). A ratio outside 1 to 1.35 fails; within 0.05 of the range it is
near. Leaves out text that is not shown, and a button's words on one line:
there the line height only sets the button's height, which its padding sets
too; a button whose words wrap is read. A heading whose words sit in a
child element (a span in the h1) is read through that child. Up to 30 findings a page.
"""
from __future__ import annotations

import layoutlib
from scanlib import house_result
from uiux_core import FAIL, NEAR, Finding

LINE = "K7"
HOUSE = house_result(LINE)
LOW, HIGH, NEAR_BY = 1.0, 1.35, 0.05
EPS = 0.005
MAX_FINDINGS = 30


def measure(page, run):
    n = 0
    for t in layoutlib.texts(page):
        if not (t["heading"] or t["button"]) or n >= MAX_FINDINGS:
            continue
        if t["button"] and not t["heading"] and t["lines"] == 1:
            continue   # one line on a button: its line height only sets the height its padding sets
        r = t["ratio"]
        off = LOW - r if r < LOW else r - HIGH
        if off <= EPS:
            continue
        n += 1
        yield Finding(LINE, NEAR if off <= NEAR_BY + EPS else FAIL,
                      {"page": run.label, "element": t["element"]},
                      f"line height {round(r, 2):g}", f"{LOW:g} to {HIGH:g}")
