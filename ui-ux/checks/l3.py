"""Line L3: text contrast is 4.5 to 1; large text 3 to 1. Never rounded up.

Reads each text part's color against the real background: a screenshot of
the page with all text hidden gives the pixel under its words, so a picture
or a gradient counts. Large text is 24 px, or 18.66 px in bold. The ratio is
cut, never rounded: 4.49 is under 4.5. Greyed-out text is left out.
"""
from __future__ import annotations

from probelib import large_text, ratio_text, text_contrast
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "L3"
HOUSE = house_result(LINE)
MOST = 12


def low_contrast(page, run, line):
    """Each text part under its limit, as findings for `line` (L3, and R5 in dark)."""
    found = 0
    for t in text_contrast(page):
        if t["disabled"]:
            continue
        need = 3.0 if large_text(t["size"], t["weight"]) else 4.5
        if t["ratio"] >= need:
            continue
        found += 1
        if found > MOST:
            break
        yield Finding(line, FAIL, {"page": run.label, "element": t["name"]},
                      f"{ratio_text(t['ratio'])}, {t['fg']} on {t['bg']}", f"{need:g} to 1, never rounded up")


def measure(page, run):
    yield from low_contrast(page, run, LINE)
