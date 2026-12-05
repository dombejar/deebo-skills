"""Line Q10: at 400% zoom the page reflows with no sideways scroll. A wide table may scroll inside its own box.

400% zoom of a 1280 px screen is a 320 px wide view, so the page is laid out
320 px wide. A page wider than that scrolls sideways. The part that pushes it
out is named: the first part past the edge whose own parent is not. A part
inside a box that scrolls or clips sideways is left out.
"""
from __future__ import annotations

from probelib import sideways
from scanlib import house_result
from uiux_core import FAIL, Finding, number

LINE = "Q10"
HOUSE = house_result(LINE)
WIDTH = 320
LIMIT = f"no sideways scroll at {WIDTH} px wide (400% zoom)"


def measure(page, run):
    vp = page.viewport_size or {"height": 800}
    found = sideways(page, WIDTH, max(256, vp["height"] // 4))
    if found:
        yield Finding(LINE, FAIL, {"page": run.label, "element": found["name"]},
                      f"scrolls sideways by {number(found['over'])} px", LIMIT)
