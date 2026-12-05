"""Line F6: the loading shape has the size of the real content.

Watches the page load from its first moment. For each skeleton or shimmer
shape it notes its height, and how much its parent grew or shrank once the
real content took its place. More than 10% of the content's height fails.
"""
from __future__ import annotations

from probe_kit import NAME_JS, NEAR_SHARE, watch
from scanlib import house_result
from uiux_core import PASS, Finding, judge, number

LINE = "F6"
HOUSE = house_result(LINE)  # warn: the line's text gives no number
LIMIT = 10  # percent of the content's height

SHAPES = "() => { " + NAME_JS + r"""
  const W = window.__uiuxWatch;
  if (!W) return [];
  return W.loaders.filter(L => L.shape && L.intervals.length && L.on === null && L.parentH !== null
                               && L.parent && L.parent.isConnected)
    .map(L => ({name: uiuxName(L.el), shape: L.h, content: L.h + L.parent.getBoundingClientRect().height - L.parentH}));
}"""


def measure(page, run):
    watch(page)
    for item in page.evaluate(SHAPES):
        shape, content = item["shape"], item["content"]
        if content <= 0:
            continue
        off = abs(content - shape) * 100 / content
        result = judge(off, LIMIT, LIMIT * NEAR_SHARE, higher_is_better=False)
        if result == PASS:
            continue
        yield Finding(LINE, result, {"page": run.label, "element": item["name"]},
                      f"{number(shape)} px tall, the content {number(content)} px", f"within {LIMIT}%")
