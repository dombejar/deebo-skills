"""Line D6: leave 30 to 40% more width for other languages.

The probe gives each short label 40% more text, one at a time, and puts it
back: a button, a tab, a menu item, a link in a nav, a form label and a column
title. The label fails when the longer text is cut, runs out of its box, pushes
the part past its own box, or makes the page scroll sideways, and the shorter
text did none of these. The probe changes text in the page only: it taps and
presses nothing, and writes are blocked.
"""
from __future__ import annotations

from probelib import KEY_NAME, block_writes
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "D6"
HOUSE = house_result(LINE)
MORE = 0.4
LIMIT = "room for 40% more text (other languages)"

GROW = r"""(more) => {
""" + KEY_NAME + r"""
  const q = 'button, [role=button], [role=tab], [role=menuitem], nav a, label, th, [role=columnheader]';
  const root = document.documentElement;
  const read = (el, node) => {
    const cs = getComputedStyle(el), r = el.getBoundingClientRect(), p = el.parentElement;
    const pr = p ? p.getBoundingClientRect() : null;
    const range = document.createRange();
    range.selectNodeContents(node);
    const tr = range.getBoundingClientRect();
    return {cut: (cs.overflowX !== 'visible' && el.scrollWidth > el.clientWidth + 1)
                 || (cs.overflowY !== 'visible' && el.scrollHeight > el.clientHeight + 1),
            runs: cs.overflowX === 'visible' && cs.display !== 'inline' && (tr.right > r.right + 1 || tr.left < r.left - 1),
            past: !!pr && getComputedStyle(p).display !== 'inline' && (r.right > pr.right + 1 || r.left < pr.left - 1),
            side: root.scrollWidth > root.clientWidth + 1};
  };
  const out = [];
  for (const el of document.querySelectorAll(q)) {
    if (out.length >= 8) break;
    if (!uiuxShown(el)) continue;
    const node = [...el.childNodes].find(n => n.nodeType === 3 && n.textContent.trim().length >= 2);
    if (!node) continue;
    const keep = node.textContent, t = keep.trim();
    const before = read(el, node);
    let after;
    try {
      node.textContent = keep + t.repeat(2).slice(0, Math.ceil(t.length * more));
      after = read(el, node);
    } finally {
      node.textContent = keep;
    }
    const what = (!before.cut && after.cut) ? 'the text is cut'
               : (!before.runs && after.runs) ? 'the text runs out of its box'
               : (!before.past && after.past) ? 'the part runs past its box'
               : (!before.side && after.side) ? 'the page scrolls sideways' : '';
    if (what) out.push({name: uiuxKeyName(el).split(' "')[0], what});
  }
  return out;
}"""


def measure(page, run):
    block_writes(page)
    for g in page.evaluate(GROW, MORE):
        yield Finding(LINE, FAIL, {"page": run.label, "element": g["name"]},
                      f"with 40% more text, {g['what']}", LIMIT)
