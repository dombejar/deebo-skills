"""Line J18: Menu items have generous space between them. One example: twice the height of the text.

A page check. Reads each menu: the items of a [role=menu], a [role=tablist],
or a nav (its links), found as [role=menuitem], nav li > a, nav a,
[role=menu] > * and [role=tablist] > [role=tab], grouped by the list, menu
or nav that holds them. Takes the space from one item's text to the next
item's text (down for a stack, across for a row), measured between the
visible text boxes, not the item's own padding or background (line J12; see
layoutlib), and sets it against the text's font size. The line's example is
twice the text; that is a good number, not the limit. This check fails a
menu whose smallest space is under 1 times the font size, and calls it near
from 1 up to 1.5 times. At 1.5 times or more it passes. Each menu gives one
finding, for its tightest pair.
Leaves out: menus with one visible item, items with no text (icon-only), and
hidden items. A nav that holds a logo link beside the menu links counts that
logo as an item.
"""
from __future__ import annotations

import layoutlib
from scanlib import house_result
from uiux_core import NEAR, PASS, Finding, judge

LINE = "J18"
HOUSE = house_result(LINE)
LIMIT = "space between items at least 1 times the text size (2 times is better)"
FAIL_UNDER = 1.0
NEAR_UNDER = 1.5
MAX_FINDINGS = 30

READ = r"""() => {
  const L = window.__lay;
  const sel = '[role=menuitem], nav li > a, nav a, [role=menu] > *, [role=tablist] > [role=tab]';
  const words = el => {
    let box = null;
    const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let n = walk.nextNode(); n; n = walk.nextNode()) {
      if (n.parentElement && L.shown(n.parentElement)) box = L.join(box, L.textBox(n));
    }
    return box;
  };
  const groups = new Map();
  for (const el of document.querySelectorAll(sel)) {
    if (!L.shown(el)) continue;
    const box = words(el);
    if (!box) continue;
    const host = el.closest('[role=menu], [role=tablist], ul, ol, nav') || el.parentElement;
    if (!groups.has(host)) groups.set(host, []);
    groups.get(host).push({el, box});
  }
  const out = [];
  for (const items of groups.values()) {
    if (items.length < 2) continue;
    let best = null;
    for (let i = 1; i < items.length; i++) {
      const a = items[i - 1], b = items[i];
      const stacked = b.box.t >= a.box.b - 0.5;
      const g = stacked ? b.box.t - a.box.b : b.box.l - a.box.r;
      if (g < -0.5) continue;
      const size = parseFloat(getComputedStyle(a.el).fontSize);
      const ratio = Math.max(0, g) / size;
      if (best === null || ratio < best.ratio) best = {a: L.name(a.el), b: L.name(b.el), gap: Math.max(0, g), size, ratio};
    }
    if (best) out.push(best);
  }
  return out;
}"""


def measure(page, run):
    layoutlib.load(page)
    n = 0
    for m in page.evaluate(READ):
        # Under 1x fails (the near band of judge is 0 wide); 1x up to 1.5x is near.
        result = judge(m["ratio"], FAIL_UNDER, 0)
        if result == PASS:
            result = judge(m["ratio"], NEAR_UNDER, NEAR_UNDER)
            result = NEAR if result != PASS else PASS
        if result != PASS and n < MAX_FINDINGS:
            n += 1
            yield Finding(LINE, result, {"page": run.label, "element": f"{m['a']} and {m['b']}"},
                          f"{layoutlib.num(m['gap'])} px between items, text {layoutlib.num(m['size'])} px", LIMIT)
