"""Line S5: a long column title wraps to two lines, then cuts. The full title shows on hover.

For each column title (th, or role="columnheader"): a title that is cut (its
words overflow a box that hides them) must carry its full words on hover (a
title or aria-label attribute, or a hover note), and must not cut on its first
line. A title that is not cut must not run past two lines.
"""
from __future__ import annotations

from probelib import KEY_NAME
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "S5"
HOUSE = house_result(LINE)
LIMIT = "wraps to two lines, then cuts, with the full title on hover"

TITLES = r"""() => {
""" + KEY_NAME + r"""
  const out = [];
  for (const th of document.querySelectorAll('th, [role=columnheader]')) {
    if (!uiuxShown(th) || !(th.innerText || '').trim()) continue;
    const boxes = [th, ...th.querySelectorAll('*')];
    const cut = boxes.some(b => {
      const cs = getComputedStyle(b);
      const hides = cs.overflow !== 'visible' || cs.overflowX !== 'visible' || cs.overflowY !== 'visible';
      return hides && (b.scrollWidth > b.clientWidth + 1 || b.scrollHeight > b.clientHeight + 1);
    });
    const tops = new Set();
    const walk = document.createTreeWalker(th, NodeFilter.SHOW_TEXT);
    for (let n = walk.nextNode(); n; n = walk.nextNode()) {
      if (!n.textContent.trim()) continue;
      const range = document.createRange();
      range.selectNodeContents(n);
      for (const r of range.getClientRects()) if (r.width > 0) tops.add(Math.round(r.top));
    }
    const lh = parseFloat(getComputedStyle(th).lineHeight) || parseFloat(getComputedStyle(th).fontSize) * 1.2;
    const text = boxes.find(b => b.scrollHeight > b.clientHeight + 1) || th;
    const shown = Math.max(1, Math.round(Math.min(text.clientHeight, th.clientHeight) / lh));
    const full = boxes.some(b => b.getAttribute('title') || b.getAttribute('aria-label') || b.getAttribute('aria-describedby'));
    out.push({name: uiuxKeyName(th), cut, lines: tops.size, shown, full});
  }
  return out;
}"""


def measure(page, run):
    for t in page.evaluate(TITLES):
        part = {"page": run.label, "element": t["name"]}
        if t["cut"] and not t["full"]:
            yield Finding(LINE, FAIL, part, "a cut column title with no full title on hover", LIMIT)
        if t["cut"] and t["shown"] < 2:
            yield Finding(LINE, FAIL, part, "the title cuts on its first line", LIMIT)
        if not t["cut"] and t["lines"] > 2:
            yield Finding(LINE, FAIL, part, f"the title runs to {t['lines']} lines", LIMIT)
