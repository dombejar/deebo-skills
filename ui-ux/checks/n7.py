"""Line N7: a ring drawn outside a part has the inner radius plus the gap.

Gives each control focus. An outline or a box-shadow ring follows the
part's corner on its own. A ring drawn by a ::before or ::after part, set
out by a gap, should have the part's corner plus that gap. A corner in %
is read against the ring's own box, so a round ring on a round part fits.
"""
from __future__ import annotations

from probelib import block_writes, looks
from scanlib import house_result
from uiux_core import FAIL, Finding, number

LINE = "N7"
HOUSE = house_result(LINE)
EVEN = 1.0

RINGS = r"""() => {
  const L = __looks, out = [];
  for (const el of L.controls().slice(0, 24)) {
    el.focus({preventScroll: true});
    for (const pseudo of ['::before', '::after']) {
      const ps = getComputedStyle(el, pseudo);
      if (ps.content === 'none' || ps.position !== 'absolute') continue;
      const drawn = parseFloat(ps.borderTopWidth) > 0 || parseFloat(ps.outlineWidth) > 0 || ps.boxShadow !== 'none';
      const gap = -parseFloat(ps.top), gapLeft = -parseFloat(ps.left);
      if (!drawn || !(gap > 0) || Math.abs(gap - gapLeft) > 0.5) continue;
      const r = el.getBoundingClientRect(), side = Math.min(r.width, r.height) + 2 * gap, raw = ps.borderTopLeftRadius.split(' ')[0];
      const ring = Math.min(side / 2, raw.endsWith('%') ? parseFloat(raw) / 100 * side : parseFloat(raw) || 0);
      out.push({name: L.name(el), pseudo, gap, ring, part: L.radii(el)[0]});
    }
    el.blur();
  }
  return out;
}"""


def measure(page, run):
    block_writes(page)   # it focuses parts; a focus handler could save
    looks(page)
    for r in page.evaluate(RINGS)[:8]:
        want = r["part"] + r["gap"]
        if abs(r["ring"] - want) <= EVEN:
            continue
        yield Finding(LINE, FAIL, {"page": run.label, "element": r["name"]},
                      f"{r['pseudo']} ring corner {number(r['ring'])} px, {number(r['gap'])} px out",
                      f"part {number(r['part'])} px + gap = {number(want)} px")
