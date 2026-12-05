"""Line F3: a save finishes in under 500 ms.

Taps each button whose words say it saves, three times on a fresh page.
A save has finished at its last change, or at the end of the last request
the tap started, whichever is later. The middle of the three is judged.

Known limit: writes are blocked, as in every probe (probelib.block_writes,
through tap_findings). So the save's request is stopped, and the page may
then show its error state. F3 still times the feedback a person sees, which
comes before the response, and the stopped request ends at once.
"""
from __future__ import annotations

import re

from probe_kit import tap_findings

LINE = "F3"
LIMIT_MS = 500
SAVES = re.compile(r"\b(save|submit|send|update|apply|confirm|done|post|publish)\b", re.I)


def says_save(name: str) -> bool:
    """Its words say it saves. The name is tag#id "words": only the words count."""
    words = name.split(' "', 1)[1] if ' "' in name else ""
    return bool(SAVES.search(words))


def measure(page, run):
    return tap_findings(page, run, LINE, LIMIT_MS, until="finish", pick=says_save)
