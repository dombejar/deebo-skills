"""Line J5: The padding around a box's contents is the same as or more than the gaps between them.

A page check. Reads each box that shows an edge (a border, a background, a
shadow) and holds 2 or more visible parts, stacked or in a row. Takes its
smallest padding: from the box's inner edge (inside its border) to the union
of its parts' visible boxes, on each side. Takes the largest gap between two
parts that follow each other, measured from one visible edge to the next
(line J12; see layoutlib). A box whose smallest padding is less than its
largest gap, by more than 0.5 px, is named.
Leaves out: parts the browser draws (img, svg, input, button, select,
textarea, video, hr), html and body, boxes with words of their own among
their parts, inline and placed (absolute or fixed) parts, boxes whose parts
overlap, and boxes with fewer than 2 visible parts.
"""
from __future__ import annotations

import layoutlib
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "J5"
HOUSE = house_result(LINE)
LIMIT = "padding the same as the gaps, or more"
SLACK = 0.5
MAX_FINDINGS = 30

READ = r"""() => {
  const L = window.__lay;
  const SKIP = ['HTML', 'BODY', 'IMG', 'SVG', 'INPUT', 'BUTTON', 'SELECT', 'TEXTAREA', 'VIDEO', 'CANVAS', 'HR',
                'IFRAME', 'PICTURE', 'OBJECT', 'EMBED', 'METER', 'PROGRESS', 'SCRIPT', 'STYLE', 'TEMPLATE', 'NOSCRIPT'];
  const out = [];
  for (const el of document.querySelectorAll('body *')) {
    if (SKIP.includes(el.tagName.toUpperCase()) || !L.shown(el) || !L.hasEdge(el)) continue;
    const r = el.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) continue;
    if ([...el.childNodes].some(k => k.nodeType === 3 && k.textContent.trim())) continue;
    const kids = [...el.children].filter(k => {
      const s = getComputedStyle(k);
      return s.display !== 'inline' && s.display !== 'contents' && s.position !== 'absolute' && s.position !== 'fixed';
    }).map(k => L.vbox(k)).filter(b => b);
    if (kids.length < 2) continue;
    let overlap = false, gap = 0, all = null;
    for (let i = 0; i < kids.length; i++) {
      all = L.join(all, kids[i]);
      if (i === 0) continue;
      const a = kids[i - 1], b = kids[i];
      const dy = Math.max(b.t - a.b, a.t - b.b), dx = Math.max(b.l - a.r, a.l - b.r);
      if (dy < -0.5 && dx < -0.5) overlap = true;
      gap = Math.max(gap, dy >= -0.5 && Math.abs(b.t - a.t) >= Math.abs(b.l - a.l) ? dy : dx, 0);
    }
    if (overlap) continue;
    const s = getComputedStyle(el);
    const bw = k => parseFloat(s['border' + k + 'Width']) || 0;
    const box = {l: r.left + scrollX + bw('Left'), t: r.top + scrollY + bw('Top'),
                 r: r.right + scrollX - bw('Right'), b: r.bottom + scrollY - bw('Bottom')};
    const pad = Math.max(0, Math.min(all.l - box.l, all.t - box.t, box.r - all.r, box.b - all.b));
    out.push({name: L.name(el), pad, gap});
  }
  return out;
}"""


def measure(page, run):
    layoutlib.load(page)
    n = 0
    for b in page.evaluate(READ):
        if b["pad"] < b["gap"] - SLACK and n < MAX_FINDINGS:
            n += 1
            yield Finding(LINE, FAIL, {"page": run.label, "element": b["name"]},
                          f"padding {layoutlib.num(b['pad'])} px, gap {layoutlib.num(b['gap'])} px", LIMIT)
