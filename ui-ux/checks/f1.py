"""Line F1: on a phone, a tap gets an answer in under 400 ms.

Taps each button three times, each on a fresh copy of the page, and times
the tap to the page's first change. The middle of the three is judged.
"""
from __future__ import annotations

from probe_kit import tap_findings
from scanlib import house_result

LINE = "F1"
HOUSE = house_result(LINE)  # warn: a house line (its 400 is a house number); a project file may move it to fail
LIMIT_MS = 400


def measure(page, run):
    return tap_findings(page, run, LINE, LIMIT_MS)
