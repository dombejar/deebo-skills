"""Line T9: every value on a screen comes from a named value in the design file.

Reads every value the project types, through CSS variables to their definitions,
and asks where it comes from in the design file:
- a gap or a position: a step of the space scale;
- a text size: a step of the text scale;
- a corner: a step of the radius scale (a pill or a circle is left out);
- a motion time or delay: a step of the duration scale, in ms. A time of 1ms or
  less, as in a reduced-motion reset, is no motion;
- an order on top (z-index): a step of the z scale, read with its sign. 1 and -1
  order a part against its neighbour, so they are left out;
- a shadow: one of the design file's shadows, through a variable. A shadow typed
  in a rule is typed by hand, even when it copies one. A variable that holds only
  a color is read as a color, even when a shadow uses it;
- a color: as L15 reads it.
A kind whose scale the design file lacks is "not measured", once, when the code
types a value of that kind; the other kinds still run. As in J1 and J2, a hairline
-1px and a spacing value whose line notes an exception are left out, and so is a
length read through a variable inside calc(). Zero, keywords, %, em, viewport
units and math are left out, and so is text in comments, strings and url(). With
no design file, the line is not measured.
"""
from __future__ import annotations

from scanlib import (LOCAL_LAYERS, colors_in, design_colors, design_shadows, house_result, lengths, norm_shadow,
                     on_scale, raw_colors, shadow_colors, shadow_numbers, site_lengths, times_ms, value_sites)
from uiux_core import FAIL, NOT_MEASURED, Finding, design, design_path

LINE = "T9"
HOUSE = house_result(LINE)
SCALE_OF = {"space": "space", "position": "space", "text": "text", "radius": "radius", "motion": "duration", "z": "z"}
WHAT = {"space": "gaps", "text": "text sizes", "radius": "corners", "duration": "motion times", "z": "z-index values"}


def _numbers(site):
    """(as written, value, signed) for each number at this site that must be a step."""
    if site.kind == "motion":
        return [(f"{v:g}ms", v, False) for v in times_ms(site.text) if abs(v) > 1]
    if site.kind == "z":
        return [(w, v, True) for w, v in lengths(site.text, bare=True) if v not in LOCAL_LAYERS]
    return [(w, v, False) for w, v in site_lengths(site)]


def scan_project(files):
    d = design()
    raw_scales = d.get("scales") if isinstance(d.get("scales"), dict) else {}
    named, shadows = design_colors(d), design_shadows(d)
    in_shadows = {**shadow_colors(d), **named}   # a shadow's color may come from a design shadow
    missing, seen = [], set()
    for site in value_sites(files):
        if not site.text.strip() or (site.noted and site.kind in ("space", "position")):
            continue
        why, as_color = [], site.colors
        if site.kind == "shadow":
            nums = shadow_numbers(site)
            if site.defined and not nums:
                pass                    # a variable that holds only a color: read as a color below
            elif not nums and not colors_in(site.text):
                as_color = False        # none, 0 0 0 0, inherit: no shadow typed here
            elif not site.defined:
                why.append("a shadow typed by hand: name it from the design file's shadows")
                as_color = False
            elif norm_shadow(site.full) not in shadows:
                why.append("not one of the design file's shadows")
                as_color = False
            else:
                as_color = False
        elif site.kind in SCALE_OF:
            name = SCALE_OF[site.kind]
            nums = _numbers(site)
            steps = raw_scales.get(name)
            if nums and not isinstance(steps, list):
                if name not in missing:
                    missing.append(name)
            elif nums:
                off = list(dict.fromkeys(w for w, v, signed in nums if not on_scale(v, steps, signed)))
                if off:
                    why.append(f"{', '.join(off)} not on the {name} scale")
        if as_color:
            raw = raw_colors(site, in_shadows if site.kind == "shadow" else named)
            if raw:
                why.append(f"{', '.join(dict.fromkeys(w for w, _ in raw))} not a named color")
        key = (site.path, site.line, site.defined or site.shown, tuple(why))
        if why and key not in seen:
            seen.add(key)
            yield Finding(LINE, FAIL, {"file": site.path, "line": site.line}, site.shown,
                          "a named value from the design file: " + "; ".join(why))
    where = design_path().name if design_path() is not None else "the design file"
    for name in missing:
        yield Finding(LINE, NOT_MEASURED, {}, note=f'no scale "{name}" in {where}, so its {WHAT[name]} are not measured')
