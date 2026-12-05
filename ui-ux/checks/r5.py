"""Line R5: contrast is 4.5 to 1 at least, in light and in dark.

Reads each text part's contrast against the real background, as L3 does,
first in light and then as a device that asks for dark, when the page has a
dark form and was not dark already. Large text needs 3 to 1. The aim of 7 to 1 for small text in a
custom color is not checked.
"""
from __future__ import annotations

from probelib import DARK_ALREADY, in_dark, looks, low_texts, ratio_text
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "R5"
HOUSE = house_result(LINE)
MOST = 12


def _low(page, run, mode):
    for t, need in low_texts(page)[:MOST]:
        yield Finding(LINE, FAIL, {"page": run.label, "element": t["name"]},
                      f"in {mode}, {ratio_text(t['ratio'])}, {t['fg']} on {t['bg']}", f"{need:g} to 1")


def measure(page, run):
    yield from _low(page, run, "light")
    looks(page)
    if not page.evaluate(DARK_ALREADY) and in_dark(page, run):
        yield from _low(page, run, "dark")
