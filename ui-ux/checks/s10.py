"""Line S10: check the screen at 1280, 1440 and 1920 wide.

Lays the page out at each of the three widths, 900 px high, and names the
width at which it scrolls sideways, with the part that pushes it out.
"""
from __future__ import annotations

from probelib import sideways
from scanlib import house_result
from uiux_core import FAIL, Finding, number

LINE = "S10"
HOUSE = house_result(LINE)
WIDTHS = (1280, 1440, 1920)
LIMIT = "no sideways scroll at 1280, 1440 or 1920 wide"


def measure(page, run):
    for width in WIDTHS:
        found = sideways(page, width, 900)
        if found:
            yield Finding(LINE, FAIL, {"page": run.label, "element": found["name"]},
                          f"scrolls sideways by {number(found['over'])} px at {width} wide", LIMIT)
