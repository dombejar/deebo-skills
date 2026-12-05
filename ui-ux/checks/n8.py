"""Line N8: a picture to the edge is clipped by its card. A picture set in
follows N1.

For each picture in a part with a corner: when it runs to the corner, the
card must clip it or the picture must have the card's corner, or its square
corner shows. When it is set in, its corner should be the card's minus the gap.
"""
from __future__ import annotations

from probelib import PAIRS, looks
from scanlib import house_result
from uiux_core import FAIL, Finding, number

LINE = "N8"
HOUSE = house_result(LINE)
EVEN = 1.0


def measure(page, run):
    looks(page)
    for p in page.evaluate(PAIRS):
        if not p["picture"]:
            continue
        part = {"page": run.label, "element": f"{p['inner']} in {p['outer']}"}
        if p["gap"] < 1:
            if p["clips"] or p["ri"] >= p["ro"] - EVEN:
                continue
            yield Finding(LINE, FAIL, part,
                          f"square corner shows through a {number(p['ro'])} px card corner",
                          "clipped by the card, or the card's corner")
        elif p["gap"] < p["ro"] and not p["full"]:
            want = p["ro"] - p["gap"]
            if abs(p["ri"] - want) > EVEN:
                yield Finding(LINE, FAIL, part,
                              f"set in {number(p['gap'])} px with a {number(p['ri'])} px corner",
                              f"card {number(p['ro'])} px - gap = {number(want)} px")
