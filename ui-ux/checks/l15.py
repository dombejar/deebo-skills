"""Line L15: no raw color in the code. Each comes from the design file.

Reads each color the project types in a property that holds one (color,
background, border, shadow, fill, stroke and the like): hex, rgb(), hsl() and
the other color functions, and the named colors. A color typed in a rule is raw,
even when the design file has it, as it cannot follow a theme; the finding names
the design file's name for it. A color in a CSS variable's definition is raw
only when the design file does not name it. In a variable's definition, a shadow whose
whole value is one of the design file's shadows is not raw, and nor is a color
inside one of them; a shadow typed in a rule is. Left out: currentColor, transparent,
inherit and the other keywords, a fully see-through color, and text in comments,
strings and url(). With no design file, the line is not measured.
"""
from __future__ import annotations

from scanlib import (design_colors, design_shadows, house_result, norm_shadow, raw_colors, shadow_colors,
                     value_sites)
from uiux_core import FAIL, Finding, design

LINE = "L15"
HOUSE = house_result(LINE)
LIMIT = "a named color from the design file"


def scan_project(files):
    d = design()
    named, shadows = design_colors(d), design_shadows(d)
    in_shadows = {**shadow_colors(d), **named}   # a shadow's color may come from a design shadow
    seen = set()
    for site in value_sites(files):
        if site.kind == "shadow" and site.defined and norm_shadow(site.full) in shadows:
            continue
        raw = raw_colors(site, in_shadows if site.kind == "shadow" else named)
        if raw:
            known = [f"{w} is {named[c]}" for w, c in raw if c in named]
            limit = LIMIT + (f" ({'; '.join(known)} in the design file: use its name)" if known else "")
            key = (site.path, site.line, site.defined or site.shown)
            if key not in seen:   # a variable used for two properties is one finding
                seen.add(key)
                yield Finding(LINE, FAIL, {"file": site.path, "line": site.line}, site.shown, limit)
