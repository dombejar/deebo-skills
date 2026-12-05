"""Line Q10: at 400% zoom the page reflows with no sideways scroll. A wide table may scroll inside its own box.

400% zoom of a 1280 px screen is a 320 px wide view, so the page is laid out
320 px wide. A page wider than that scrolls sideways. The part that pushes it
out is named: the first part past the edge whose own parent is not. A part
inside a box that scrolls or clips sideways is left out.
"""
from __future__ import annotations

from probelib import KEY_NAME
from scanlib import house_result
from uiux_core import FAIL, Finding, number

LINE = "Q10"
HOUSE = house_result(LINE)
WIDTH = 320
LIMIT = f"no sideways scroll at {WIDTH} px wide (400% zoom)"

WIDE = r"""() => {
""" + KEY_NAME + r"""
  const root = document.scrollingElement || document.documentElement;
  const cw = root.clientWidth, over = root.scrollWidth - cw;
  if (over <= 1) return null;
  const clips = (el) => {
    for (let up = el.parentElement; up && up !== document.body && up !== document.documentElement; up = up.parentElement)
      if (getComputedStyle(up).overflowX !== 'visible') return true;
    return false;
  };
  for (const el of document.body.querySelectorAll('*')) {
    const r = el.getBoundingClientRect();
    if (r.right <= cw + 1 || r.width === 0 || clips(el)) continue;
    const p = el.parentElement && el.parentElement.getBoundingClientRect();
    if (p && p.right > cw + 1 && el.parentElement !== document.body) continue;
    return {over: over, name: uiuxKeyName(el).split(' "')[0]};
  }
  return {over: over, name: 'body'};
}"""


def measure(page, run):
    vp = page.viewport_size or {"height": 800}
    page.set_viewport_size({"width": WIDTH, "height": max(256, vp["height"] // 4)})
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    found = page.evaluate(WIDE)
    if found:
        yield Finding(LINE, FAIL, {"page": run.label, "element": found["name"]},
                      f"scrolls sideways by {number(found['over'])} px", LIMIT)
