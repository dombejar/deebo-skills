"""Line J2: avoid a value off the scale. A real exception is noted.

J1 holds the gaps and paddings. J2 reads the other spacing values the project
types, top, right, bottom, left and inset, through CSS variables to their
definitions, and finds a length in px or rem (rem at 16) that is not a step of
the design file's space scale. A comment on the same line that notes an
exception, such as /* exception: centres the dot */, leaves that value out.
Zero, auto, %, em, viewport units and math such as calc() are left out. With
no space scale, the line is not measured.
"""
from __future__ import annotations

from scanlib import house_result, off_scale, value_sites
from uiux_core import FAIL, Finding, number, scale

LINE = "J2"
HOUSE = house_result(LINE)
KINDS = ("position",)


def scan_project(files):
    steps = scale("space")
    limit = "on the space scale: " + ", ".join(number(s) for s in steps) + ", or an exception noted"
    for site in value_sites(files):
        if site.kind in KINDS and not site.noted:
            off = off_scale(site, steps)
            if off:
                yield Finding(LINE, FAIL, {"file": site.path, "line": site.line}, site.shown, limit)
