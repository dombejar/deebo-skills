"""Line L10: a card differs from its page by at most 7% brightness on a light
screen, 12% on a dark one.

A card is a part at least 100 by 48 px with its own solid fill, unlike what
is under it, and a corner, a shadow or a border. Brightness is OKLab
lightness, in points of 100. Controls are left out.
"""
from __future__ import annotations

from probelib import looks
from scanlib import house_result
from uiux_core import PASS, Finding, judge, number

LINE = "L10"
HOUSE = house_result(LINE)
LIMITS = {False: 7, True: 12}  # dark screen?
NEAR_SHARE = 0.25  # up to a quarter past the limit is near
MOST = 8

CARDS = r"""() => {
  const L = __looks, out = [], dark = L.light(L.page()) < 0.5;
  let n = 0;
  for (const el of document.querySelectorAll('body *')) {
    if (++n > 1500 || out.length >= 40) break;
    if (el.matches('button, input, select, textarea, a, [role=button]') || !L.shown(el)) continue;
    const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
    if (r.width < 100 || r.height < 48 || L.rgba(cs.backgroundColor)[3] < 0.9) continue;
    if (!(L.raw(el) > 0 || cs.boxShadow !== 'none' || L.border(el))) continue;
    const own = L.bg(el), under = L.bg(el, false);
    if (!own || !under) continue;
    const d = (L.light(own) - L.light(under)) * 100;
    if (Math.abs(d) < 0.5) continue;
    out.push({name: L.name(el), d, own: L.hex(own), under: L.hex(under), dark});
  }
  return out;
}"""


def measure(page, run):
    looks(page)
    found = 0
    for c in page.evaluate(CARDS):
        limit = LIMITS[c["dark"]]
        result = judge(abs(c["d"]), limit, limit * NEAR_SHARE, higher_is_better=False)
        if result == PASS:
            continue
        found += 1
        if found > MOST:
            break
        way = "brighter" if c["d"] > 0 else "darker"
        yield Finding(LINE, result, {"page": run.label, "element": c["name"]},
                      f"{number(abs(c['d']))}% {way} than its page ({c['own']} on {c['under']})",
                      f"at most {limit}% on a {'dark' if c['dark'] else 'light'} screen")
