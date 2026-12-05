"""Line M6: a raised part is lighter than what is under it, in light and in dark.

A raised part has a shadow and a fill of its own, and is not a control (a
filled button is dark on purpose). Its fill is compared with
the color under it, first in light, then in dark when the page has a dark
form, unless the page was dark already. A raised part more than half a
point darker is named.
"""
from __future__ import annotations

from probelib import DARK_ALREADY, in_dark, looks
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "M6"
HOUSE = house_result(LINE)
MOST = 8

RAISED = r"""() => {
  const L = __looks, out = [];
  let n = 0;
  for (const el of document.querySelectorAll('body *')) {
    if (++n > 2000 || out.length >= 40) break;
    const cs = getComputedStyle(el);
    if (cs.boxShadow === 'none' || L.rgba(cs.backgroundColor)[3] < 0.9 || !L.shown(el)) continue;
    if (el.matches('button, a, input, select, textarea, label, [role=button], [role=tab], [role=switch]')) continue;
    const own = L.bg(el), under = L.bg(el, false);
    if (!own || !under) continue;
    const d = (L.light(own) - L.light(under)) * 100;
    if (d < -0.5) out.push({name: L.name(el), own: L.hex(own), under: L.hex(under), d});
  }
  return out;
}"""


def _darker(page, run, mode):
    looks(page)
    for r in page.evaluate(RAISED)[:MOST]:
        yield Finding(LINE, FAIL, {"page": run.label, "element": r["name"]},
                      f"in {mode}, {abs(r['d']):.1f} points darker than what is under it ({r['own']} on {r['under']})",
                      "a raised part is lighter")


def measure(page, run):
    yield from _darker(page, run, "light")
    if not page.evaluate(DARK_ALREADY) and in_dark(page, run):
        yield from _darker(page, run, "dark")
