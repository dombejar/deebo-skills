"""Line N5: a part with many lines gets a real number. Be careful with large
or full corners on a dense card.

A dense part shows four or more lines of text. A corner of 24 px or more on
it is named (a pill there is N4's).
"""
from __future__ import annotations

from probelib import looks
from scanlib import house_result
from uiux_core import FAIL, Finding, number

LINE = "N5"
HOUSE = house_result(LINE)
LARGE = 24
DENSE = 4

DENSE_JS = r"""([large, dense]) => {
  const L = __looks, out = [];
  let n = 0;
  for (const el of document.querySelectorAll('body *')) {
    if (++n > 2000 || out.length >= 8) break;
    if (!L.shown(el) || !L.boxed(el)) continue;
    const r = el.getBoundingClientRect(), c = L.radii(el)[0];
    if (c < large || c >= r.height / 2 - 1) continue;
    const lines = L.lines(el);
    if (lines >= dense) out.push({name: L.name(el), lines, c});
  }
  return out;
}"""


def measure(page, run):
    looks(page)
    for p in page.evaluate(DENSE_JS, [LARGE, DENSE]):
        yield Finding(LINE, FAIL, {"page": run.label, "element": p["name"]},
                      f"{number(p['c'])} px corner on {p['lines']} lines", f"under {LARGE} px on a dense part")
