"""Line F1: on a phone, a tap gets an answer in under 400 ms.

Taps each button three times, each on a fresh copy of the page, and times
the tap to the page's first change. The middle of the three is judged.
"""
from __future__ import annotations

from probe_kit import tap_findings

LINE = "F1"
LIMIT_MS = 400


def measure(page, run):
    return tap_findings(page, run, LINE, LIMIT_MS)
