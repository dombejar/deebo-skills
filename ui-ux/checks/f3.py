"""Line F3: a save finishes in under 500 ms.

Taps each button whose words say it saves, three times on a fresh page.
A save has finished at its last change, or at the end of the last request
the tap started, whichever is later. The middle of the three is judged.
"""
from __future__ import annotations

import re

from probe_kit import tap_findings

LINE = "F3"
LIMIT_MS = 500
SAVES = re.compile(r"\b(save|submit|send|update|apply|confirm|done|post|publish)\b", re.I)


def measure(page, run):
    return tap_findings(page, run, LINE, LIMIT_MS, until="finish", pick=SAVES.search)
