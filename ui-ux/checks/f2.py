"""Line F2: on a desktop tool, a click gets its result in under 1 s.

Clicks each button three times, each on a fresh copy of the page, and times
the click to the page's first change. The middle of the three is judged. The
line's 10 s part (show how far, and a way to stop) is left to the eye.
"""
from __future__ import annotations

from probe_kit import tap_findings

LINE = "F2"
LIMIT_MS = 1000


def measure(page, run):
    return tap_findings(page, run, LINE, LIMIT_MS)
