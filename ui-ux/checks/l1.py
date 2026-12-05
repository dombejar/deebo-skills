"""Line L1: no pure black and no pure white.

Reads each color the project types in a property that holds one, through CSS
variables to their definitions, and the Tailwind classes such as text-black and
bg-white. Finds an opaque #000, #fff, black, white, rgb(0 0 0) or the same in
any other form. A color with any see-through in it, such as the dim layer of
M14, is not pure. A variable's definition that copies a color the design file
names is left out: the design file chose it. Needs no design file.
"""
from __future__ import annotations

from scanlib import BLACK, WHITE, colors_in, design_colors, house_result, value_sites
from uiux_core import FAIL, Finding, NoScale, design

LINE = "L1"
HOUSE = house_result(LINE)
LIMIT = "no pure black or pure white"


def scan_project(files):
    try:
        named = design_colors(design())
    except NoScale:   # this line needs no design file
        named = {}
    seen = set()
    for site in value_sites(files):
        if not site.colors:
            continue
        pure = [w for w, c in colors_in(site.text) if c in (BLACK, WHITE) and not (site.defined and c in named)]
        if pure:
            key = (site.path, site.line, site.defined or site.shown)
            if key not in seen:   # a variable used for two properties is one finding
                seen.add(key)
                yield Finding(LINE, FAIL, {"file": site.path, "line": site.line}, site.shown, LIMIT)
