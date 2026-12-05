"""Line F4: show something at once. A blank screen reads as a fault.

Times the first paint with something in it (the browser's first contentful
paint) over three loads: the load as opened, then two more. The middle of
the three is judged.
"""
from __future__ import annotations

from probe_kit import MOST_MS, RUNS, judge_time, middle, runs_text
from scanlib import house_result
from uiux_core import PASS, Finding, number

LINE = "F4"
HOUSE = house_result(LINE)  # warn: the line's text gives no number
LIMIT_MS = 1000

FIRST_PAINT = """() => {
  const e = performance.getEntriesByName('first-contentful-paint')[0];
  return e ? e.startTime : null;
}"""


def first_paint(page):
    try:
        page.wait_for_function(FIRST_PAINT, timeout=MOST_MS)
    except Exception:
        return None
    return page.evaluate(FIRST_PAINT)


def measure(page, run):
    times = []
    for i in range(RUNS):
        if i:
            page.reload(wait_until="load")
        t = first_paint(page)
        times.append(float("inf") if t is None else t)
    mid = middle(times)
    result = judge_time(mid, LIMIT_MS)
    if result == PASS:
        return
    value = f"nothing shown in {MOST_MS} ms" if mid == float("inf") else runs_text(mid)
    yield Finding(LINE, result, {"page": run.label, "element": "first paint"}, value, f"{number(LIMIT_MS)} ms")
