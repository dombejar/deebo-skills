"""Line L3: text contrast is 4.5 to 1; large text 3 to 1. Never rounded up.

Reads each text part's color against the real background: a screenshot of
the page with all text hidden gives the pixel under its words, so a picture
or a gradient counts. Large text is 24 px, or 18.66 px in bold. The ratio is
cut, never rounded: 4.49 is under 4.5. Greyed-out text is left out.
"""
from __future__ import annotations

from probelib import low_texts, ratio_text
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "L3"
HOUSE = house_result(LINE)
MOST = 12


def measure(page, run):
    for t, need in low_texts(page)[:MOST]:
        yield Finding(LINE, FAIL, {"page": run.label, "element": t["name"]},
                      f"{ratio_text(t['ratio'])}, {t['fg']} on {t['bg']}", f"{need:g} to 1, never rounded up")
