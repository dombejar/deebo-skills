"""Line K4: A screen uses about four text sizes from one scale. Never more than six.

A page check. Counts the different font sizes of the text shown on the
page, each rounded to the nearest 0.5 px. More than six fails, naming the
count and the sizes. If the project's design file has a "type" scale, each
size that is not a step of it (within 0.5 px) is also named, with one
element that uses it. With no scale it only counts: the count needs none.
Leaves out text that is not shown and elements with no text of their own
(an icon, an image). It does not judge "about four": only the six cap and
the scale. A house warn line (it is shown, it does not block).
"""
from __future__ import annotations

import layoutlib
from scanlib import house_result
from uiux_core import FAIL, Finding, NoScale, number, scale

LINE = "K4"
HOUSE = house_result(LINE)
MAX_SIZES = 6
SLACK = 0.5
MAX_FINDINGS = 20


def measure(page, run):
    found = layoutlib.texts(page)
    by_size: dict[float, str] = {}
    for t in found:
        by_size.setdefault(round(t["size"] * 2) / 2, t["element"])
    sizes = sorted(by_size)
    page_part = {"page": run.label, "element": "the page"}
    if len(sizes) > MAX_SIZES:
        yield Finding(LINE, FAIL, page_part,
                      f"{len(sizes)} text sizes: " + ", ".join(number(s) for s in sizes),
                      f"at most {MAX_SIZES} text sizes")
    try:
        steps = scale("type")
    except NoScale:
        return
    n = 0
    for s in sizes:
        if all(abs(s - step) > SLACK for step in steps) and n < MAX_FINDINGS:
            n += 1
            yield Finding(LINE, FAIL, {"page": run.label, "element": by_size[s]},
                          f"{number(s)} px is off the scale",
                          "on the type scale: " + ", ".join(number(x) for x in steps))
