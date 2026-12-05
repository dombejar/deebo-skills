"""Line J1: every gap and every padding is on one scale (the scan half).

Reads each margin, padding and gap the project types, through CSS variables to
their definitions, and finds a length in px or rem (rem at 16) that is not a step
of the design file's space scale. A comment on the same line that notes an
exception leaves that value out, as J2 says. Zero, auto, %, em, viewport units
and math such as calc() are left out. With no space scale, the line is not
measured. The probe half (measured gaps on the page) is ticket 191's.
"""
from __future__ import annotations

from scanlib import house_result, off_scale, value_sites
from uiux_core import FAIL, Finding, number, scale

LINE = "J1"
HOUSE = house_result(LINE)
KINDS = ("space",)


def scan_project(files):
    steps = scale("space")
    limit = "on the space scale: " + ", ".join(number(s) for s in steps)
    for site in value_sites(files):
        if site.kind in KINDS and not site.noted:
            off = off_scale(site, steps)
            if off:
                yield Finding(LINE, FAIL, {"file": site.path, "line": site.line}, site.shown, limit)
