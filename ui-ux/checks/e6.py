"""Line E6: Text can grow to 200% and nothing is cut. It still fits with line height 1.5, letter space 0.12 and word space 0.16.

A page check. It first lists the text that is already cut (clipped by a
box with overflow hidden or clip, or shortened by an ellipsis). Then it
grows the text: each element's font size is set to twice its computed size,
and the text spacing of WCAG 1.4.12 is forced on all text (line height 1.5,
letter space 0.12 em, word space 0.16 em, space after a paragraph 2 em).
Each text that is cut now and was not cut before is named, with "text cut
at 200%". Cut means: part of the text's drawn lines lies outside the
padding box of itself or of an ancestor that clips (overflow hidden or
clip), which covers an ellipsis and a line clamp. Leaves out scroll boxes
(overflow auto or scroll, and what is inside them), the page's own body
and html, text that is not shown, and text already cut before growing
(that is another line's), and text in an svg or a canvas, which is part of a
picture. Up to 30 findings a page.
"""
from __future__ import annotations

import layoutlib
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "E6"
HOUSE = house_result(LINE)
LIMIT = "nothing cut at 200% size and WCAG text spacing"
MAX_FINDINGS = 30

READ = r"""() => {
  const L = window.__lay;
  const SKIP = ['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE', 'SVG'];
  // Text drawn in an svg or a canvas is part of a picture (a chart label, a logo): it is not grown.
  const all = [...document.querySelectorAll('body, body *')]
    .filter(e => !SKIP.includes(e.tagName.toUpperCase()) && !e.closest('svg, canvas'));
  const holders = all.filter(el => {
    if (!L.shown(el)) return false;
    return !!L.ownText(el);
  });
  const clips = (s) => ['hidden', 'clip'].includes(s.overflowX) || ['hidden', 'clip'].includes(s.overflowY);
  const scrolls = (s) => ['auto', 'scroll'].includes(s.overflowX) || ['auto', 'scroll'].includes(s.overflowY);
  // Is any drawn line of this element's own text outside a clipping box?
  const cut = (el) => {
    const lines = [];
    for (const k of el.childNodes) {
      if (k.nodeType !== 3 || !k.textContent.trim()) continue;
      const range = document.createRange();
      range.selectNodeContents(k);
      for (const r of range.getClientRects()) if (r.width > 0 && r.height > 0) lines.push(r);
    }
    for (let a = el; a && a !== document.body && a !== document.documentElement; a = a.parentElement) {
      const s = getComputedStyle(a);
      if (scrolls(s)) return false;
      if (!clips(s)) continue;
      const b = a.getBoundingClientRect();
      const box = {l: b.left + (parseFloat(s.borderLeftWidth) || 0), r: b.right - (parseFloat(s.borderRightWidth) || 0),
                   t: b.top + (parseFloat(s.borderTopWidth) || 0), b: b.bottom - (parseFloat(s.borderBottomWidth) || 0)};
      const x = ['hidden', 'clip'].includes(s.overflowX), y = ['hidden', 'clip'].includes(s.overflowY);
      for (const r of lines) {
        if (x && (r.right > box.r + 1 || r.left < box.l - 1)) return true;
        if (y && (r.bottom > box.b + 1 || r.top < box.t - 1)) return true;
      }
    }
    return false;
  };
  const before = holders.map(cut);
  const sizes = all.map(e => parseFloat(getComputedStyle(e).fontSize));
  all.forEach((e, i) => e.style.setProperty('font-size', (sizes[i] * 2) + 'px', 'important'));
  const st = document.createElement('style');
  st.textContent = 'body, body * { line-height: 1.5 !important; letter-spacing: 0.12em !important; '
    + 'word-spacing: 0.16em !important; } body p { margin-bottom: 2em !important; }';
  document.head.appendChild(st);
  const out = [];
  holders.forEach((el, i) => { if (!before[i] && cut(el)) out.push(L.name(el)); });
  return out;
}"""


def measure(page, run):
    layoutlib.load(page)
    for name in page.evaluate(READ)[:MAX_FINDINGS]:
        yield Finding(LINE, FAIL, {"page": run.label, "element": name}, "text cut at 200%", LIMIT)
