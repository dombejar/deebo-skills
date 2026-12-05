"""Line K12: A heading is at least 1.25 times its body text.

A page check. Reads the body text size (the size most characters are set
in, outside headings and buttons) and each shown heading (h1 to h6, or
role heading, when the text sits in the heading element itself). A heading
under 1.25 times the body size fails; from 1.2 up it is near. Leaves out
text that is not shown, headings whose words sit in a child element (a span
in the heading), and pages with no body text to compare. Up to 30 findings.
"""
from __future__ import annotations

import layoutlib
from scanlib import house_result
from uiux_core import Finding, judge, number

LINE = "K12"
HOUSE = house_result(LINE)
RATIO = 1.25
NEAR_BY = 0.05
MAX_FINDINGS = 30


def measure(page, run):
    found = layoutlib.texts(page)
    body = layoutlib.body_size(found)
    if not body:
        return
    n = 0
    for t in found:
        if not t["heading"] or n >= MAX_FINDINGS:
            continue
        ratio = round(t["size"] / body, 3)
        result = judge(ratio, RATIO, NEAR_BY)
        if result == "pass":
            continue
        n += 1
        yield Finding(LINE, result, {"page": run.label, "element": t["element"]},
                      f"{number(t['size'])} px is {round(ratio, 2):g} times body {number(body)} px",
                      f"{RATIO} times body text")
