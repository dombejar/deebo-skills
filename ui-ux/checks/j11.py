"""Line J11: Every part lines up with an edge of another part.

A page check. Reads the visible parts of the page: each block of text (as
drawn: its text's own box, line boxes as in line J12; see layoutlib), each
image, svg, button, field, select, and each box that shows an edge (a border,
a background, a shadow). For each part it takes three lines across: its left
edge, its right edge and its center. A part lines up when one of those three
is within 1 px of one of the three of some other part. A part that lines up
with no other part is named, with its three lines.
Text inset inside a box (a card's padding) is named unless another part shares
its edge, so two cards with the same padding line up with each other.
Leaves out: parts smaller than 8 px in either size, text set inline inside a
line (it is part of its block), the label inside a button, parts inside an
svg, parts placed absolute or fixed, html and body, hidden parts, and pages
with fewer than 2 parts. At most 20 parts are named on a page, and only the
first 400 parts of a page are read.
"""
from __future__ import annotations

import layoutlib
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "J11"
HOUSE = house_result(LINE)
LIMIT = "an edge or center shared with another part, within 1 px"
SLACK = 1
MAX_FINDINGS = 20

READ = r"""() => {
  const L = window.__lay;
  const DRAWN = ['IMG', 'SVG', 'VIDEO', 'CANVAS', 'INPUT', 'SELECT', 'TEXTAREA', 'BUTTON', 'IFRAME', 'METER', 'PROGRESS'];
  const SKIP = ['HTML', 'BODY', 'SCRIPT', 'STYLE', 'TEMPLATE', 'NOSCRIPT', 'HR', 'OPTION'];
  const parts = [];
  for (const el of document.querySelectorAll('body *')) {
    if (parts.length >= 400) break;
    const tag = el.tagName.toUpperCase();
    if (SKIP.includes(tag) || !L.shown(el)) continue;
    if (el.parentElement && el.parentElement.closest('svg, button')) continue;
    if (el.closest('svg') && tag !== 'SVG') continue;
    const s = getComputedStyle(el);
    if (s.position === 'absolute' || s.position === 'fixed' || s.display === 'contents') continue;
    let box = null;
    if (DRAWN.includes(tag) || (L.hasEdge(el) && s.display !== 'inline')) {
      const r = el.getBoundingClientRect();
      if (r.width > 0 && r.height > 0) box = {l: r.left + scrollX, t: r.top + scrollY, r: r.right + scrollX, b: r.bottom + scrollY};
    } else if (s.display !== 'inline') {
      for (const k of el.childNodes) if (k.nodeType === 3) box = L.join(box, L.textBox(k));
    }
    if (!box || box.r - box.l < 8 || box.b - box.t < 8) continue;
    parts.push({name: L.name(el), l: box.l, r: box.r, c: (box.l + box.r) / 2});
  }
  return parts;
}"""


def measure(page, run):
    layoutlib.load(page)
    parts = page.evaluate(READ)
    if len(parts) < 2:
        return
    n = 0
    for i, p in enumerate(parts):
        lines = (p["l"], p["r"], p["c"])
        if any(abs(a - b) <= SLACK for j, q in enumerate(parts) if j != i
               for a in lines for b in (q["l"], q["r"], q["c"])):
            continue
        if n < MAX_FINDINGS:
            n += 1
            yield Finding(LINE, FAIL, {"page": run.label, "element": p["name"]},
                          f"left {layoutlib.num(p['l'])}, right {layoutlib.num(p['r'])}, "
                          f"center {layoutlib.num(p['c'])} px: none shared", LIMIT)
