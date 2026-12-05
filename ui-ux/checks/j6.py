"""Line J6: A heading has at least 1.5 times as much space above it as below.

A page check. Reads each heading (h1 to h6, and role=heading). Takes the
space above it, from the bottom edge of the part before it to the heading's
top edge, and the space below it, from its bottom edge to the top edge of the
part after it. Edges are visible edges (line J12; see layoutlib): a text's
edge is its line box. The part before is the nearest earlier visible sibling,
or, when the heading is first among plain wrappers (a div, header or hgroup
with no edge), the wrapper's earlier sibling; the part after likewise. The
ratio above / below passes at 1.5 or more, is near from 1.4 up, and fails
below that.
Leaves out: a heading with nothing visible before it in its box (first in a
card or section: the box's padding is above it), one with nothing after it,
one that sits beside its neighbour instead of above or below it, and one
with 0.5 px or less below it.
"""
from __future__ import annotations

import layoutlib
from scanlib import house_result
from uiux_core import FAIL, NEAR, Finding, judge

LINE = "J6"
HOUSE = house_result(LINE)
LIMIT = "space above at least 1.5 times the space below"
NEED = 1.5
NEAR_BY = 0.1
MAX_FINDINGS = 30

READ = r"""() => {
  const L = window.__lay;
  const WRAP = ['DIV', 'HEADER', 'HGROUP'];
  const placed = k => { const p = getComputedStyle(k).position; return p === 'absolute' || p === 'fixed'; };
  // The nearest visible part before (dir -1) or after (dir 1), climbing out of plain wrappers.
  const neighbour = (el, dir) => {
    for (let cur = el; cur && cur !== document.body; cur = cur.parentElement) {
      for (let s = dir < 0 ? cur.previousElementSibling : cur.nextElementSibling; s;
           s = dir < 0 ? s.previousElementSibling : s.nextElementSibling) {
        if (placed(s)) continue;
        const b = L.vbox(s);
        if (b) return b;
      }
      const up = cur.parentElement;
      if (!up || !WRAP.includes(up.tagName) || L.hasEdge(up)) return null;
    }
    return null;
  };
  const out = [];
  for (const el of document.querySelectorAll('h1,h2,h3,h4,h5,h6,[role=heading]')) {
    if (!L.shown(el)) continue;
    const h = L.vbox(el);
    if (!h) continue;
    const before = neighbour(el, -1), after = neighbour(el, 1);
    if (!before || !after) continue;
    const above = h.t - before.b, below = after.t - h.b;
    if (above < -0.5 || below < -0.5) continue;
    out.push({name: L.name(el), above: Math.max(0, above), below: Math.max(0, below)});
  }
  return out;
}"""


def measure(page, run):
    layoutlib.load(page)
    n = 0
    for h in page.evaluate(READ):
        if h["below"] <= 0.5:
            continue
        result = judge(h["above"] / h["below"], NEED, NEAR_BY)
        if result in (FAIL, NEAR) and n < MAX_FINDINGS:
            n += 1
            yield Finding(LINE, result, {"page": run.label, "element": h["name"]},
                          f"above {layoutlib.num(h['above'])} px, below {layoutlib.num(h['below'])} px", LIMIT)
