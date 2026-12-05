"""Line N6: a part that touches an edge has no corner there. A docked sheet is
round on top and square below.

For each part with a seen box at least 40 px wide: a side that touches the
screen's left or right edge, or the top or bottom when the part is fixed,
must have square corners on that side. A part fixed to the top or bottom
is docked there: only its corners on that edge must be square. A part
partly off the screen, as in a carousel, is left out.
"""
from __future__ import annotations

from probelib import looks
from scanlib import house_result
from uiux_core import FAIL, Finding, number

LINE = "N6"
HOUSE = house_result(LINE)

EDGES = r"""() => {
  const L = __looks, out = [], w = document.documentElement.clientWidth, h = innerHeight;
  let n = 0;
  for (const el of document.querySelectorAll('body *')) {
    if (++n > 2000 || out.length >= 8) break;
    if (!L.shown(el) || !L.boxed(el)) continue;
    const r = el.getBoundingClientRect();
    if (r.width < 40 || r.height < 16) continue;
    const [tl, tr, br, bl] = L.radii(el), fixed = ['fixed', 'sticky'].includes(getComputedStyle(el).position);
    if (r.left < -0.5 || r.right > w + 0.5) continue;  // partly off the screen, as in a carousel
    const atL = r.left <= 0.5, atR = r.right >= w - 0.5, atT = fixed && Math.abs(r.top) <= 0.5,
          atB = fixed && Math.abs(r.bottom - h) <= 0.5;
    // A part docked to the top or bottom keeps its free corners: a sheet is round on top.
    const corners = [['top-left', tl, atT ? 'top' : atL && !atB ? 'left' : ''],
                     ['top-right', tr, atT ? 'top' : atR && !atB ? 'right' : ''],
                     ['bottom-right', br, atB ? 'bottom' : atR && !atT ? 'right' : ''],
                     ['bottom-left', bl, atB ? 'bottom' : atL && !atT ? 'left' : '']];
    const hit = corners.find(([, c, side]) => side && c > 0.5);
    if (hit) out.push({name: L.name(el), corner: hit[0], c: hit[1], side: hit[2]});
  }
  return out;
}"""


def measure(page, run):
    looks(page)
    for p in page.evaluate(EDGES):
        yield Finding(LINE, FAIL, {"page": run.label, "element": p["name"]},
                      f"{number(p['c'])} px {p['corner']} corner at the {p['side']} edge of the screen", "no corner at an edge")
