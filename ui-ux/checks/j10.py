"""Line J10: A box with an edge has 8 padding at least. 12 to 16 is better.

A page check. Reads each box that shows an edge and holds something: a
border on all four sides, a background that differs from the page's, a
background image or a shadow. Takes its smallest set padding (top, right,
bottom or left, as computed). Under 7 px fails; 7 up to 8 px is near; 8 or
more passes. 8 to 11 is not named: the line calls 12 to 16 "better", not the
limit.
Text fields, selects and buttons count as boxes with an edge, so a field or
button left at the browser's own small padding (1 to 6 px) is named. Leaves
out: parts that are drawn, not padded (img, svg, video, canvas, iframe, hr,
checkbox, radio, range, color, progress, meter), empty boxes, inline
elements, html and body, a box with only one or two border sides (a divider
or an underline is not a box), and hidden boxes.
"""
from __future__ import annotations

import layoutlib
from scanlib import house_result
from uiux_core import Finding, judge

LINE = "J10"
HOUSE = house_result(LINE)
LIMIT = "8 px of padding at least"
MIN_PAD = 8
NEAR_BY = 1
MAX_FINDINGS = 30

READ = r"""() => {
  const L = window.__lay;
  const DRAWN = ['IMG', 'SVG', 'VIDEO', 'CANVAS', 'IFRAME', 'HR', 'PICTURE', 'OBJECT', 'EMBED', 'METER', 'PROGRESS',
                 'HTML', 'BODY', 'SCRIPT', 'STYLE', 'TEMPLATE', 'NOSCRIPT'];
  const clear = L.clear;
  // Local list, not L.DRAWN: text fields, selects and buttons are boxes here, not skipped.
  const pageBg = (() => {
    for (const e of [document.body, document.documentElement]) {
      const c = getComputedStyle(e).backgroundColor;
      if (!clear(c)) return c;
    }
    return 'rgb(255, 255, 255)';
  })();
  const out = [];
  for (const el of document.querySelectorAll('body *')) {
    const tag = el.tagName.toUpperCase();
    if (DRAWN.includes(tag) || el.closest('svg') || !L.shown(el)) continue;
    if (tag === 'INPUT' && /^(checkbox|radio|range|color|hidden|image|file)$/.test(el.type)) continue;
    const s = getComputedStyle(el);
    if (s.display === 'inline' || s.display === 'contents' || s.display === 'none') continue;
    const r = el.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) continue;
    const sides = ['Top', 'Right', 'Bottom', 'Left'];
    const border = sides.every(k => parseFloat(s['border' + k + 'Width']) > 0 && s['border' + k + 'Style'] !== 'none'
      && !clear(s['border' + k + 'Color']));
    const edge = border || (!clear(s.backgroundColor) && s.backgroundColor !== pageBg)
      || s.backgroundImage !== 'none' || s.boxShadow !== 'none';
    if (!edge) continue;
    const holds = ['INPUT', 'TEXTAREA', 'SELECT'].includes(tag)
      || [...el.childNodes].some(k => (k.nodeType === 3 && k.textContent.trim()) || (k.nodeType === 1 && L.shown(k)));
    if (!holds) continue;
    const pads = sides.map(k => parseFloat(s['padding' + k]) || 0);
    const least = Math.min(...pads);
    out.push({name: L.name(el), least, side: sides[pads.indexOf(least)].toLowerCase()});
  }
  return out;
}"""


def measure(page, run):
    layoutlib.load(page)
    n = 0
    for b in page.evaluate(READ):
        result = judge(b["least"], MIN_PAD, NEAR_BY)
        if result != "pass" and n < MAX_FINDINGS:
            n += 1
            yield Finding(LINE, result, {"page": run.label, "element": b["name"]},
                          f"padding {b['side']} {layoutlib.num(b['least'])} px", LIMIT)
