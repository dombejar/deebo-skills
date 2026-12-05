"""Line S1: the header row stays in view when the table scrolls. So does the first column of a wide table.

For each table with a header row that is taller than the box it scrolls in
(its own box, or the page), the box is scrolled past the header and two
rows. The header row is named when it is no longer on screen. A wide table
is then scrolled sideways past its first column, and the first column is
named when it is gone. The scroll is put back after each table.
"""
from __future__ import annotations

from probelib import KEY_NAME
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "S1"
HOUSE = house_result(LINE)
LIMIT = "the header row and a wide table's first column stay in view"

TABLES = r"""() => {
""" + KEY_NAME + r"""
  const root = document.scrollingElement || document.documentElement;
  const boxOf = (t, axis) => {
    for (let up = t.parentElement; up && up !== document.body && up !== document.documentElement; up = up.parentElement) {
      const cs = getComputedStyle(up), o = axis === 'y' ? cs.overflowY : cs.overflowX;
      const more = axis === 'y' ? up.scrollHeight > up.clientHeight + 1 : up.scrollWidth > up.clientWidth + 1;
      if ((o === 'auto' || o === 'scroll') && more) return up;
    }
    const more = axis === 'y' ? root.scrollHeight > innerHeight + 1 : root.scrollWidth > root.clientWidth + 1;
    return more ? root : null;
  };
  const view = (box) => box === root ? {top: 0, left: 0, bottom: innerHeight, right: root.clientWidth}
                                     : box.getBoundingClientRect();
  const seen = (cell, box) => {
    const r = cell.getBoundingClientRect(), v = view(box);
    const x = Math.min(Math.max(r.left + r.width / 2, v.left + 1), v.right - 1);
    const y = Math.min(Math.max(r.top + r.height / 2, v.top + 1), v.bottom - 1);
    if (r.bottom <= v.top + 1 || r.top >= v.bottom - 1 || r.right <= v.left + 1 || r.left >= v.right - 1) return false;
    const hit = document.elementFromPoint(x, y);
    return !!hit && (hit === cell || cell.contains(hit));
  };
  const out = [];
  const pageTop = root.scrollTop, pageLeft = root.scrollLeft;
  for (const t of document.querySelectorAll('table, [role=table], [role=grid]')) {
    const head = t.querySelector('thead tr, tr:has(> th), [role=row]:has(> [role=columnheader])');
    const cell = head && head.querySelector('th, td, [role=columnheader]');
    const rows = [...t.querySelectorAll('tbody tr, [role=rowgroup] > [role=row]')].filter(r => r !== head);
    if (!cell || rows.length < 3) continue;
    const name = uiuxKeyName(t).split(' "')[0];
    const y = boxOf(t, 'y');
    if (y) {
      if (y !== root) y.scrollIntoView({block: 'start', inline: 'nearest'});  // a box below the fold comes into view first
      const keep = y.scrollTop, v = view(y), hr = head.getBoundingClientRect(), r2 = rows[1].getBoundingClientRect();
      const tr = t.getBoundingClientRect();
      if (tr.height > v.bottom - v.top) {
        y.scrollTop = keep + (r2.bottom - v.top) + 4;
        if (!seen(cell, y)) out.push({name, what: 'the header row scrolls out of view'});
        y.scrollTop = keep;
      }
    }
    const x = boxOf(t, 'x');
    const first = rows[0].querySelector('td, th, [role=cell], [role=gridcell], [role=rowheader]');
    if (x && first) {
      const keep = x.scrollLeft, keepY = x.scrollTop, fr = first.getBoundingClientRect(), v = view(x);
      first.scrollIntoView({block: 'nearest', inline: 'nearest'});
      x.scrollLeft = keep + (fr.right - v.left) + 4;
      if (!seen(first, x)) out.push({name, what: 'the first column scrolls out of view'});
      x.scrollLeft = keep; x.scrollTop = keepY;
    }
    root.scrollTop = pageTop; root.scrollLeft = pageLeft;
  }
  return out;
}"""


def measure(page, run):
    for f in page.evaluate(TABLES):
        yield Finding(LINE, FAIL, {"page": run.label, "element": f["name"]}, f["what"], LIMIT)
