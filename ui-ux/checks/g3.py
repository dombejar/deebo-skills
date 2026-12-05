"""Line G3: late content has its space kept: banners, counts, errors.

Watches the page load from its first moment. Names each element that came
or grew after the page first showed something, sits in the page flow, and
pushed something after it.
"""
from __future__ import annotations

from probe_kit import NAME_JS, watch
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "G3"
HOUSE = house_result(LINE)  # warn: the line's text gives no number

PUSHERS = "() => { " + NAME_JS + r"""
  const W = window.__uiuxWatch;
  if (!W) return [];
  const out = [], named = new Set();
  for (const L of W.late) {
    const el = L.el;
    if (!el.isConnected || !el.offsetHeight) continue;
    if (['absolute', 'fixed'].includes(getComputedStyle(el).position)) continue;
    const m = W.moves.find(m => m.time >= L.time - 20 && m.dy !== 0 && !el.contains(m.el)
      && (el.compareDocumentPosition(m.el) & Node.DOCUMENT_POSITION_FOLLOWING));
    if (!m) continue;
    const name = uiuxName(el);
    if (named.has(name)) continue;
    named.add(name);
    out.push({name, pushed: uiuxName(m.el), by: Math.round(Math.abs(m.dy))});
  }
  return out;
}"""


def measure(page, run):
    watch(page)
    for p in page.evaluate(PUSHERS)[:5]:
        yield Finding(LINE, FAIL, {"page": run.label, "element": p["name"]},
                      f"no space kept: pushed {p['pushed']} {p['by']} px", "space kept")
