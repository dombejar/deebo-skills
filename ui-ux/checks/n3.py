"""Line N3: avoid the same radius on a parent and its child when there is
padding between them.

Uses the same pairs as N1: a part with a corner and a seen box inside it.
The same corner on both, with a gap between them, is named.
"""
from __future__ import annotations

from probelib import PAIRS, looks
from scanlib import house_result
from uiux_core import FAIL, Finding, number

LINE = "N3"
HOUSE = house_result(LINE)
MOST = 8


def measure(page, run):
    looks(page)
    found = 0
    for p in page.evaluate(PAIRS):
        if p["gap"] < 1 or p["ro"] <= 0 or abs(p["ri"] - p["ro"]) > 0.5:
            continue
        found += 1
        if found > MOST:
            return
        yield Finding(LINE, FAIL, {"page": run.label, "element": f"{p['inner']} in {p['outer']}"},
                      f"both {number(p['ro'])} px, {number(p['gap'])} px apart", "a smaller inner corner")
