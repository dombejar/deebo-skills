"""Line L9: a border is darker than both sides on a light screen, and lighter
than both on a dark one.

For each part with a border, compares the border's brightness with the fill
inside and the color outside. The screen is light or dark by its page color.
"""
from __future__ import annotations

from probelib import looks
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "L9"
HOUSE = house_result(LINE)
MOST = 8

BORDERS = r"""() => {
  const L = __looks, out = [], dark = L.light(L.page()) < 0.5;
  let n = 0;
  for (const el of document.querySelectorAll('body *')) {
    if (++n > 1500 || out.length >= 40) break;
    const b = L.border(el);
    if (!b || !L.shown(el) || el.getBoundingClientRect().width < 16) continue;
    const outside = L.bg(el, false), inside = L.bg(el);
    if (!outside || !inside) continue;
    const line = L.over(b, outside), [lb, li, lo] = [line, inside, outside].map(L.light);
    const sides = L.hex(line) === L.hex(inside) ? [lo] : [li, lo];  // a border in its own fill: the outside only
    const ok = dark ? lb > Math.max(...sides) : lb < Math.min(...sides);
    if (!ok) out.push({name: L.name(el), line: L.hex(line), inside: L.hex(inside), outside: L.hex(outside), dark});
  }
  return out;
}"""


def measure(page, run):
    looks(page)
    for b in page.evaluate(BORDERS)[:MOST]:
        way = "lighter" if b["dark"] else "darker"
        yield Finding(LINE, FAIL, {"page": run.label, "element": b["name"]},
                      f"border {b['line']} beside {b['inside']} inside and {b['outside']} outside",
                      f"{way} than both sides on a {'dark' if b['dark'] else 'light'} screen")
