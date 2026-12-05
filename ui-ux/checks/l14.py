"""Line L14: at most two main colors and two second colors.

Reads the saturated colors on the page and groups them by hue (within 30
degrees). More than four groups is named, with one color of each.
"""
from __future__ import annotations

from probelib import PALETTE, looks
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "L14"
HOUSE = house_result(LINE)
MOST_HUES = 4
SPAN = 30


def groups(cols):
    out = []
    for c in sorted(cols, key=lambda c: c["h"]):
        for g in out:
            d = abs(g[0]["h"] - c["h"]) % 360
            if min(d, 360 - d) <= SPAN:
                g.append(c)
                break
        else:
            out.append([c])
    return out


def measure(page, run):
    looks(page)
    gs = groups(page.evaluate(PALETTE))
    if len(gs) > MOST_HUES:
        yield Finding(LINE, FAIL, {"page": run.label, "element": "palette"},
                      f"{len(gs)} colors: " + ", ".join(g[0]["hex"] for g in gs[:8]),
                      "at most 2 main and 2 second colors")
