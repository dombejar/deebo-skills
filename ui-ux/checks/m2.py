"""Line M2: a shadow's blur is twice its drop.

The scan reads each box-shadow a project types in CSS, each variable read
through, layer by layer. A layer that drops (its y offset is not zero) and
whose blur is not about twice the drop, 1.5 to 2.5 times, is named. Left out:
an inset layer, a layer with no drop (a glow or a ring), a layer with no blur
(a hard line, not a shadow), and a layer with a length the scan cannot read,
such as calc() or em.
"""
from __future__ import annotations

from scanlib import house_result, typed_shadows
from uiux_core import FAIL, Finding, number

LINE = "M2"
HOUSE = house_result(LINE)
LOW, HIGH = 1.5, 2.5
MOST = 12


def scan_project(files):
    found, seen = 0, set()
    for site, layers in typed_shadows(files):
        if (site.path, site.line) in seen:
            continue
        for layer in layers:
            drop = abs(layer.y)
            if layer.inset or not drop or not layer.blur or LOW * drop <= layer.blur <= HIGH * drop:
                continue
            seen.add((site.path, site.line))
            found += 1
            if found > MOST:
                return
            yield Finding(LINE, FAIL, {"file": site.path, "line": site.line},
                          f"blur {number(layer.blur)} px on a {number(drop)} px drop ({site.shown})",
                          "a blur twice the drop")
            break
