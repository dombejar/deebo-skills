"""Line Q2: a sticky bar never hides the focused part entirely.

Presses Tab through the page. After each press the browser has scrolled the
part into view; points across the part are checked for what sits on top. A
part whose every point lies under a fixed or sticky bar is named, with the bar.
"""
from __future__ import annotations

from probelib import KEY_NAME, MAX_TABS, tab
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "Q2"
HOUSE = house_result(LINE)
LIMIT = "a sticky bar never hides the focused part entirely"

COVER = r"""(key) => {
""" + KEY_NAME + r"""
  const el = document.querySelector('[data-uiux-f="' + key + '"]');
  const r = el.getBoundingClientRect();
  const w = innerWidth, h = innerHeight;
  const xs = [r.left + 2, r.left + r.width / 2, r.right - 2], ys = [r.top + 2, r.top + r.height / 2, r.bottom - 2];
  const stuck = (n) => {
    for (let up = n; up && up.nodeType === 1; up = up.parentElement) {
      const p = getComputedStyle(up).position;
      if (p === 'fixed' || p === 'sticky') return up;
    }
    return null;
  };
  let inside = 0, bar = null;
  for (const x of xs) for (const y of ys) {
    if (x < 0 || y < 0 || x >= w || y >= h) continue;
    inside += 1;
    const hit = document.elementFromPoint(x, y);
    if (!hit || hit === el || el.contains(hit) || hit.contains(el)) return null;
    const s = stuck(hit);
    if (!s || s.contains(el)) return null;
    bar = bar || s;
  }
  return inside && bar ? uiuxKeyName(bar).split(' "')[0] : null;
}"""


def measure(page, run):
    page.evaluate("() => { if (document.activeElement) document.activeElement.blur(); window.scrollTo(0, 0); }")
    seen = set()
    for _ in range(MAX_TABS):
        f = tab(page)
        if f is None or f["key"] in seen:
            break
        seen.add(f["key"])
        bar = page.evaluate(COVER, f["key"])
        if bar:
            yield Finding(LINE, FAIL, {"page": run.label, "element": f["name"]}, f"hidden under {bar}", LIMIT)
