"""Line T9: every value on a screen comes from a named value in the design file.

Reads every value the project types, through CSS variables to their definitions,
and asks where it comes from in the design file:
- a gap or a position: a step of the space scale;
- a text size: a step of the text scale;
- a corner: a step of the radius scale (a pill or a circle is left out);
- a motion time or delay: a step of the duration scale, in ms;
- an order on top (z-index): a step of the z scale;
- a shadow: one of the design file's shadows, through a variable (none is no shadow). A shadow typed
  in a rule is typed by hand, even when it copies one;
- a color: as L15 reads it.
A kind the design file has no scale for is named, as its values cannot come from
it. Zero, keywords, %, em, viewport units and math such as calc() are left out,
and so is text in comments, strings and url(). With no design file, the line is
not measured.
"""
from __future__ import annotations

import re

from scanlib import (colors_in, design_colors, design_shadows, house_result, lengths, norm_shadow, on_scale, raw_colors,
                     times_ms, value_sites, PILL)
from uiux_core import FAIL, Finding, design

LINE = "T9"
HOUSE = house_result(LINE)
SCALE_OF = {"space": "space", "position": "space", "text": "text", "radius": "radius", "motion": "duration", "z": "z"}


def _numbers(site):
    if site.kind == "motion":
        return [(f"{v:g}ms", v) for v in times_ms(site.text) if v]
    found = lengths(site.text, bare=site.jsx or site.kind == "z")
    if site.kind == "radius":
        found = [(w, v) for w, v in found if abs(v) < PILL]
    return found


def scan_project(files):
    d = design()
    raw_scales = d.get("scales") if isinstance(d.get("scales"), dict) else {}
    named, shadows = design_colors(d), design_shadows(d)
    for site in value_sites(files):
        if not site.text.strip():
            continue
        why = []
        if site.kind == "shadow":
            if not (re.search(r"\d", site.text) or colors_in(site.text)):
                pass   # none, inherit and the other keywords type no shadow
            elif not site.defined:
                why.append("a shadow typed by hand: name it from the design file's shadows")
            elif norm_shadow(site.full) not in shadows:
                why.append("not one of the design file's shadows")
        elif site.kind in SCALE_OF:
            name = SCALE_OF[site.kind]
            nums = _numbers(site)
            steps = raw_scales.get(name)
            if nums and not isinstance(steps, list):
                why.append(f"the design file has no {name} scale")
            elif nums:
                off = list(dict.fromkeys(w for w, v in nums if not on_scale(v, steps)))
                if off:
                    why.append(f"{', '.join(off)} not on the {name} scale")
        if site.colors and site.kind != "shadow":
            raw = raw_colors(site, named)
            if raw:
                why.append(f"{', '.join(dict.fromkeys(w for w, _ in raw))} not a named color")
        if why:
            yield Finding(LINE, FAIL, {"file": site.path, "line": site.line}, site.shown,
                          "a named value from the design file: " + "; ".join(why))
