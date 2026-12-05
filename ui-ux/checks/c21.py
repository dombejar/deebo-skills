"""Line C21: A button's side padding is twice its top padding.

A page check. Reads each button: a button, a role=button, an input of type
button, submit or reset, and a link whose class holds "btn" or "button".
Takes its computed padding: left and right as the side, top as the top. The
ratio side / top should be 2. A button passes when each side is within 0.5 px
of twice the top padding. It is near when the ratio is within 0.25 of 2
(1.75 to 2.25). Beyond that it fails. The side farthest from 2 is named.
Leaves out: buttons with no text (icon-only, named only by aria-label or
title), because their padding is set to make a square; buttons with 0 top
padding, because no ratio can be read from 0; hidden buttons. A button the
page leaves at the browser's default padding (1 px top, 6 px sides) fails,
as it is a ratio of 6.
"""
from __future__ import annotations

import layoutlib
from scanlib import house_result
from uiux_core import FAIL, NEAR, Finding

LINE = "C21"
HOUSE = house_result(LINE)
LIMIT = "side padding twice the top padding"
SLACK = 0.5
NEAR_RATIO = 0.25
MAX_FINDINGS = 30

READ = r"""() => {
  const L = window.__lay;
  const out = [];
  const sel = 'button, [role=button], input[type=button], input[type=submit], input[type=reset], '
    + 'a[class*=btn], a[class*=button]';
  for (const el of document.querySelectorAll(sel)) {
    if (!L.shown(el)) continue;
    const r = el.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) continue;
    const text = ((el.tagName === 'INPUT' ? el.value : el.textContent) || '').trim();
    if (!text) continue;
    const s = getComputedStyle(el);
    const p = k => parseFloat(s['padding' + k]) || 0;
    out.push({name: L.name(el), top: p('Top'), left: p('Left'), right: p('Right')});
  }
  return out;
}"""


def measure(page, run):
    layoutlib.load(page)
    n = 0
    for b in page.evaluate(READ):
        if b["top"] <= 0:
            continue
        worst = max((b["left"], b["right"]), key=lambda v: abs(v - 2 * b["top"]))
        off = abs(worst - 2 * b["top"])
        if off <= SLACK:
            continue
        ratio = worst / b["top"]
        result = NEAR if abs(ratio - 2) <= NEAR_RATIO else FAIL
        if n < MAX_FINDINGS:
            n += 1
            yield Finding(LINE, result, {"page": run.label, "element": b["name"]},
                          f"side {layoutlib.num(worst)} px, top {layoutlib.num(b['top'])} px", LIMIT)
