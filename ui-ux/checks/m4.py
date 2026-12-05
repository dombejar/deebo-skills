"""Line M4: a shadow is tinted with the hue under it. It is not black.

The scan reads each box-shadow a project types in CSS, each variable read
through, layer by layer. A layer whose color has no hue (black, or a dark
grey whose red, green and blue are within 2 of each other) is named. Left
out: a layer that names no color (it takes the text color), a rule's own
layer whose color is a variable (it is read where the variable holds a whole
shadow), a light grey or
white layer (a highlight), an inset layer, and a layer with a length the
scan cannot read. Which hue is under the shadow is not read.
"""
from __future__ import annotations

from scanlib import house_result, typed_shadows
from uiux_core import FAIL, Finding

LINE = "M4"
HOUSE = house_result(LINE)
SPREAD = 2       # channels this close together are a grey, with no hue; a faint tint is a hue
DARK = 128       # a grey this dark or darker is a black shadow, not a highlight
MOST = 12


def no_hue(color: str) -> bool:
    if not (color and color.startswith("#") and len(color) == 9) or color.endswith("00"):
        return False   # no color named, or fully see-through: no shadow at all
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return max(r, g, b) - min(r, g, b) <= SPREAD and max(r, g, b) < DARK


def scan_project(files):
    found, seen = 0, set()
    for site, layers in typed_shadows(files):
        if (site.path, site.line) in seen:
            continue
        for layer in layers:
            if layer.inset or not no_hue(layer.color):
                continue
            seen.add((site.path, site.line))
            found += 1
            if found > MOST:
                return
            yield Finding(LINE, FAIL, {"file": site.path, "line": site.line},
                          f"shadow color {layer.written} has no hue ({site.shown})",
                          "a shadow tinted with the hue under it")
            break
