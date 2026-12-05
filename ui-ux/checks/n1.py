"""Line N1: inner radius is outer radius minus the padding.

For each part with a corner and a seen box inside it (a fill, a border, a
picture), whose top-left corner sits in from the outer one by the same gap
on both sides: the inner corner should be the outer one minus that gap. A
gap as wide as the outer corner lets any inner corner fit, and a circle or
pill keeps its own shape, so both are left out. A picture that runs to the
edge is N8's.
"""
from __future__ import annotations

from probelib import PAIRS, looks
from scanlib import house_result
from uiux_core import FAIL, Finding, number

LINE = "N1"
HOUSE = house_result(LINE)
EVEN = 1.0   # px either way still counts as matching
MOST = 8


def measure(page, run):
    looks(page)
    found = 0
    for p in page.evaluate(PAIRS):
        if p["gap"] < 1 or p["gap"] >= p["ro"] or p["full"]:
            continue  # flush, set in past the corner (any inner corner fits), or a circle or pill
        want = max(0.0, p["ro"] - p["gap"])
        if abs(p["ri"] - want) <= EVEN:
            continue
        found += 1
        if found > MOST:
            return
        yield Finding(LINE, FAIL, {"page": run.label, "element": f"{p['inner']} in {p['outer']}"},
                      f"inner {number(p['ri'])} px, outer {number(p['ro'])} px, gap {number(p['gap'])} px",
                      f"inner = outer - gap = {number(want)} px")
