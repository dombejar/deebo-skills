"""Line L12: the colors in a palette differ in brightness, not only in hue.

Reads the saturated colors on the page (fills, text, borders). Two of them
whose hues differ but whose brightness (OKLab lightness) is within 3 points
are named: a person who cannot tell the hues apart sees one color.
"""
from __future__ import annotations

from probelib import PALETTE, looks
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "L12"
HOUSE = house_result(LINE)
SAME = 0.03     # brightness closer than this is the same
HUE = 40        # hues further apart than this are different colors
MOST = 4




def measure(page, run):
    looks(page)
    cols = page.evaluate(PALETTE)
    found = 0
    for i, a in enumerate(cols):
        for b in cols[i + 1:]:
            dh = abs(a["h"] - b["h"]) % 360
            if min(dh, 360 - dh) < HUE or abs(a["light"] - b["light"]) >= SAME:
                continue
            found += 1
            if found > MOST:
                return
            yield Finding(LINE, FAIL, {"page": run.label, "element": f"{a['where']} and {b['where']}"},
                          f"{a['hex']} and {b['hex']} at {a['light'] * 100:.0f}% and {b['light'] * 100:.0f}% brightness",
                          f"differ in brightness by {SAME * 100:g} points or more")
