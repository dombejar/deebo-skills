"""Line L2: greys carry a little of the brand color, under 5% saturation, and
are all warm or all cool.

Reads every text, fill and border color on the page. A grey is a color with
under 25% saturation (HSL) that is not near black or white. Saturation is
HSL's, as the line counts it, so a dark slate grey reads higher than it
looks. A grey at 5% or
more is named. Tinted greys on both sides (warm: red to yellow, cool: cyan
to blue) are named once.
"""
from __future__ import annotations

from probelib import looks
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "L2"
HOUSE = house_result(LINE)

GREYS = r"""() => {
  const L = __looks, seen = new Map();
  let n = 0;
  for (const el of document.querySelectorAll('body *')) {
    if (++n > 1500) break;
    if (!L.shown(el)) continue;
    const cs = getComputedStyle(el), cols = [L.rgba(cs.backgroundColor)];
    if ([...el.childNodes].some(c => c.nodeType === 3 && c.textContent.trim())) cols.push(L.rgba(cs.color));
    const b = L.border(el); if (b) cols.push(b);
    for (const c of cols) {
      if (c[3] < 0.5) continue;
      const hex = L.hex(c);
      if (seen.has(hex)) continue;
      const [h, s, l] = L.hsl(c);
      if (s >= 0.25 || l < 0.08 || l > 0.92 || s < 0.005) continue;
      seen.set(hex, {hex, h, s, where: L.name(el)});
    }
  }
  return [...seen.values()];
}"""


def side(h: float) -> str:
    if h < 70 or h >= 300:
        return "warm"
    if 170 <= h < 280:
        return "cool"
    return ""


def measure(page, run):
    looks(page)
    greys = page.evaluate(GREYS)
    for g in [g for g in greys if g["s"] >= 0.05][:6]:
        yield Finding(LINE, FAIL, {"page": run.label, "element": g["where"]},
                      f"grey {g['hex']} at {g['s'] * 100:.1f}% saturation", "under 5%")
    warm = [g for g in greys if side(g["h"]) == "warm" and g["s"] >= 0.01]
    cool = [g for g in greys if side(g["h"]) == "cool" and g["s"] >= 0.01]
    if warm and cool:
        yield Finding(LINE, FAIL, {"page": run.label, "element": "greys"},
                      f"warm {warm[0]['hex']} and cool {cool[0]['hex']}", "all warm or all cool")
