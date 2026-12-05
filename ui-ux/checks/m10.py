"""Line M10: a flat card on a desktop has an edge line (desk).

A card is a part at least 120 by 64 px with a round corner and a fill of
its own, that is not a control. A card with no shadow needs a border. A
card whose fill stands 7 points or more from its page shows its own edge and
is left out.
"""
from __future__ import annotations

from probelib import looks
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "M10"
HOUSE = house_result(LINE)
MOST = 8
STANDS_OUT = 7

FLAT = r"""(apart) => {
  const L = __looks, out = [];
  let n = 0;
  for (const el of document.querySelectorAll('body *')) {
    if (++n > 2000 || out.length >= 40) break;
    if (el.matches('button, input, select, textarea, a, [role=button], img, video') || !L.shown(el)) continue;
    const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
    if (r.width < 120 || r.height < 64 || L.raw(el) <= 0 || cs.boxShadow !== 'none' || L.border(el)) continue;
    if (L.rgba(cs.backgroundColor)[3] < 0.9) continue;
    const own = L.bg(el), under = L.bg(el, false);
    if (!own || !under) continue;
    const d = Math.abs(L.light(own) - L.light(under)) * 100;
    if (d < apart) out.push({name: L.name(el), own: L.hex(own), under: L.hex(under)});
  }
  return out;
}"""


def measure(page, run):
    looks(page)
    for c in page.evaluate(FLAT, STANDS_OUT)[:MOST]:
        yield Finding(LINE, FAIL, {"page": run.label, "element": c["name"]},
                      f"no shadow and no border, {c['own']} on {c['under']}", "a flat card has an edge line")
