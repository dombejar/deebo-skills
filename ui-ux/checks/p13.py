"""Line P13: the first hover note waits 400 ms. The next ones open at once.

Hovers the first part that has a hover note (aria-describedby naming a
role="tooltip" element) and times the note. Then moves straight to the next
such part and times its note. A first note that opens in under 300 ms opens
too soon. A next note that waits over 150 ms is not at once.
"""
from __future__ import annotations

from probelib import block_writes, hover_notes, wait_note
from scanlib import house_result
from uiux_core import FAIL, Finding, number

LINE = "P13"
HOUSE = house_result(LINE)
LIMIT = "the first waits 400 ms, the next open at once"
SOON_MS = 300
NEXT_MS = 150


def measure(page, run):
    block_writes(page)   # it only hovers; a hover handler still writes nothing
    notes = hover_notes(page)
    if not notes:
        return
    page.mouse.move(0, 0)
    first = notes[0]
    try:
        page.hover(f'[data-uiux-h="{first["key"]}"]', timeout=3000)
    except Exception:  # covered or gone: not read
        return
    took = wait_note(page, first["tip"])
    if took is None:
        return
    if took < SOON_MS:
        yield Finding(LINE, FAIL, {"page": run.label, "element": first["name"]},
                      f"the first hover note opens after {number(round(took))} ms", LIMIT)
    if len(notes) > 1:
        nxt = notes[1]
        try:
            page.hover(f'[data-uiux-h="{nxt["key"]}"]', timeout=3000)
        except Exception:
            return
        took = wait_note(page, nxt["tip"])
        if took is not None and took > NEXT_MS:
            yield Finding(LINE, FAIL, {"page": run.label, "element": nxt["name"]},
                          f"the next hover note waits {number(round(took))} ms", LIMIT)
