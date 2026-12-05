"""Line H2: Targets on a phone sit 8 apart.

A page check, at phone size. Reads every visible part a person can tap (the
same parts as H1) and the gap between each pair of them: the space between
their boxes, side to side, top to bottom, or corner to corner. A part inside
another is left out, and so is a link inside running text: its block holds
words beside the parts. A row of links with only spaces or bars between them
is read. A part moved off to the side, as a closed drawer, is left out.
"""
from __future__ import annotations

import math

from scanlib import house_result
from uiux_core import PASS, Finding, judge, number

LINE = "H2"
HOUSE = house_result(LINE)
LIMIT_PX = 8
NEAR = 1   # up to 1 px short is near: rounding

BOXES = r"""() => {
  const q = 'a[href], button, input:not([type=hidden]), select, textarea, summary, '
    + '[role=button], [role=link], [role=checkbox], [role=radio], [role=switch], '
    + '[role=tab], [role=menuitem], [onclick], [tabindex]:not([tabindex="-1"])';
  const out = [];
  for (const el of document.querySelectorAll(q)) {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    const r = el.getBoundingClientRect();
    if (r.width <= 1 || r.height <= 1) continue;
    if (r.right <= 0 || r.left >= document.documentElement.clientWidth) continue;  // off to the side, as a closed drawer
    // A link in running text: its block holds words beside its parts, not only a row of parts.
    const parent = el.parentElement;
    if (cs.display === 'inline' && parent) {
      let words = parent.innerText || '';
      for (const k of parent.querySelectorAll(q)) words = words.replace(k.innerText || '', '');
      if (words.replace(/[\s|·•,/-]/g, '').length > 0) continue;
    }
    let name = el.tagName.toLowerCase();
    if (el.id) name += '#' + el.id;
    else if (el.classList.length) name += '.' + [...el.classList].slice(0, 2).join('.');
    const text = (el.getAttribute('aria-label') || el.innerText || el.value || '').trim().replace(/\s+/g, ' ').slice(0, 20);
    out.push({name: name + (text ? ' "' + text + '"' : ''), l: r.left + scrollX, t: r.top + scrollY,
              r: r.right + scrollX, b: r.bottom + scrollY, el: out.length});
    el.setAttribute('data-uiux-box', String(out.length - 1));
  }
  // A part inside another part, at any depth, is left out of the pair.
  const inside = [];
  for (const el of document.querySelectorAll('[data-uiux-box]')) {
    let up = el.parentElement && el.parentElement.closest('[data-uiux-box]');
    while (up) {
      inside.push([+el.getAttribute('data-uiux-box'), +up.getAttribute('data-uiux-box')]);
      up = up.parentElement && up.parentElement.closest('[data-uiux-box]');
    }
  }
  return {boxes: out, inside};
}"""


def _gap(a, b) -> float:
    dx = max(0.0, b["l"] - a["r"], a["l"] - b["r"])
    dy = max(0.0, b["t"] - a["b"], a["t"] - b["b"])
    return math.hypot(dx, dy)


def measure(page, run):
    got = page.evaluate(BOXES)
    boxes = got["boxes"]
    nested = {tuple(sorted(p)) for p in got["inside"]}
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            if tuple(sorted((a["el"], b["el"]))) in nested:
                continue
            gap = _gap(a, b)
            if gap > 3 * LIMIT_PX:
                continue
            result = judge(gap, LIMIT_PX, NEAR)
            if result == PASS:
                continue
            yield Finding(LINE, result, {"page": run.label, "element": f"{a['name']} and {b['name']}"},
                          f"{number(gap)} px apart", f"{LIMIT_PX} px")
