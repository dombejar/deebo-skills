"""Line K6: Reading text has a line height of 1.5 to 1.7. Under 1.3 is flagged.

A page check. Reads each piece of reading text (running text of 80
characters or more in a paragraph, list item, cell or the like, not a
heading, a button or a label) and its line height as a ratio of its size
(line-height normal is measured, see layoutlib). Under 1.3 fails. From 1.3 up
to short of 1.5, or over 1.7, is near. Leaves out text that is not shown,
text under 80 characters, headings and buttons. Up to 30 findings a page.
"""
from __future__ import annotations

import layoutlib
from scanlib import house_result
from uiux_core import FAIL, NEAR, Finding

LINE = "K6"
HOUSE = house_result(LINE)
LIMIT = "1.5 to 1.7, under 1.3 is flagged"
MAX_FINDINGS = 30
EPS = 0.005  # a ratio is read to two places


def measure(page, run):
    n = 0
    for t in layoutlib.texts(page):
        if not t["reading"] or n >= MAX_FINDINGS:
            continue
        r = t["ratio"]
        if r < 1.3 - EPS:
            result = FAIL
        elif r < 1.5 - EPS or r > 1.7 + EPS:
            result = NEAR
        else:
            continue
        n += 1
        yield Finding(LINE, result, {"page": run.label, "element": t["element"]},
                      f"line height {round(r, 2):g}", LIMIT)
