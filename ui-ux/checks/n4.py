"""Line N4: a pill is only for a part that holds one line: a chip, an
avatar, a switch.

A pill is a part whose corner is at least half its height. When it shows two
or more lines of text, it is named.
"""
from __future__ import annotations

from probelib import looks
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "N4"
HOUSE = house_result(LINE)

PILLS = r"""() => {
  const L = __looks, out = [];
  let n = 0;
  for (const el of document.querySelectorAll('body *')) {
    if (++n > 2000 || out.length >= 8) break;
    if (!L.shown(el) || !L.boxed(el)) continue;
    const r = el.getBoundingClientRect();
    if (L.radii(el)[0] < r.height / 2 - 1) continue;
    const lines = L.lines(el);
    if (lines >= 2) out.push({name: L.name(el), lines, raw: getComputedStyle(el).borderTopLeftRadius});
  }
  return out;
}"""


def measure(page, run):
    looks(page)
    for p in page.evaluate(PILLS):
        yield Finding(LINE, FAIL, {"page": run.label, "element": p["name"]},
                      f"pill corner ({p['raw']}) on {p['lines']} lines", "a pill holds one line")
