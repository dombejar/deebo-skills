"""Line N2: radius follows size, on one scale (the scan half).

Reads each border radius the project types, through CSS variables to their
definitions, and finds a length in px or rem (rem at 16) that is not a step of
the design file's radius scale. A pill or a circle (999px or more, or a %) is
left out, and so are zero and math such as calc(). With no radius scale, the
line is not measured. Whether a chip and a dialog share a corner needs the page:
that is the probe half.
"""
from __future__ import annotations

from scanlib import house_result, off_scale, value_sites
from uiux_core import FAIL, Finding, number, scale

LINE = "N2"
HOUSE = house_result(LINE)


def scan_project(files):
    steps = scale("radius")
    limit = "on the radius scale: " + ", ".join(number(s) for s in steps)
    for site in value_sites(files):
        if site.kind == "radius":
            off = off_scale(site, steps)
            if off:
                yield Finding(LINE, FAIL, {"file": site.path, "line": site.line}, site.shown, limit)
