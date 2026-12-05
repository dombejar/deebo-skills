"""Line B8: A wide window has two panes, a narrow one has one. The change is at 840 wide.

A page check, at desk size. Counts the panes at 1440, 839 and 840 wide (900
tall). A pane is a block box at least 200 px wide and 40% of the window tall;
panes are boxes of one parent that sit side by side (their heights overlap).
The most side-by-side boxes found anywhere on the page is the count. It names
two or more panes at 839 ("2 panes at 839 wide"), and fewer than two at 840
when the page shows two or more at 1440 ("1 pane at 840 wide; 2 at 1440"). A
page with one pane at every width is not a two-pane page and passes. It
leaves out boxes in a dialog and boxes off the screen. A pair of
tall boxes that differ only in an unrelated class could still count. The
window is put back to 1440 x 900 after.
"""
from __future__ import annotations

from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "B8"
HOUSE = house_result(LINE)
HEIGHT = 900
BACK = {"width": 1440, "height": 900}

PANES = r"""() => {
  const vh = innerHeight, vw = innerWidth;
  const big = (el) => {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.display === 'inline' || cs.visibility === 'hidden') return false;
    if (el.closest('dialog, [role=dialog], [aria-modal=true], [hidden]')) return false;
    const r = el.getBoundingClientRect();
    if (r.width < 200 || r.height < 0.4 * vh) return false;
    return r.right > 0 && r.left < vw;
  };
  let best = 0;
  for (const parent of document.querySelectorAll('body, body *')) {
    let els = [...parent.children].filter(big);
    const mark = (k) => k.matches('main, aside, nav, [role=main], [role=complementary], [role=navigation], [role=region]');
    const sig = (k) => k.tagName + '.' + k.className;
    if (els.length > 3) els = els.filter(mark);
    // Boxes that share tag and class are repeated cards, never panes, unless they are landmarks.
    els = els.filter(k => mark(k) || els.filter(o => sig(o) === sig(k)).length === 1);
    const kids = els.map(k => k.getBoundingClientRect());
    if (kids.length < 2) continue;
    // The most boxes that sit in one row: each beside the others, heights overlapping.
    for (const a of kids) {
      const row = kids.filter(b => Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1
        && (b === a || b.right <= a.left + 1 || b.left >= a.right - 1));
      // keep only boxes that do not overlap each other sideways
      let n = 0, edge = -Infinity;
      for (const b of row.sort((x, y) => x.left - y.left)) { if (b.left >= edge - 1) { n++; edge = b.right; } }
      best = Math.max(best, n);
    }
  }
  return best;
}"""


def _panes(page, width: int) -> int:
    page.set_viewport_size({"width": width, "height": HEIGHT})
    page.wait_for_timeout(250)
    return page.evaluate(PANES)


def _word(n: int) -> str:
    return f"{n} pane" + ("" if n == 1 else "s")


def measure(page, run):
    try:
        wide = _panes(page, 1440)
        narrow = _panes(page, 839)
        edge = _panes(page, 840)
    finally:
        page.set_viewport_size(BACK)
    where = {"page": run.label, "element": "page panes"}
    if narrow >= 2:
        yield Finding(LINE, FAIL, where, f"{_word(narrow)} at 839 wide", "1 pane below 840 wide")
    if wide >= 2 and edge < 2:
        yield Finding(LINE, FAIL, where, f"{_word(edge)} at 840 wide; {wide} at 1440", "2 panes from 840 wide")
