"""Line S8: rows are 24, 32, 40, 48 or 64 high.

Reads the height of each body row of each table (tbody rows, or role="row"
outside a header). A row of one cell across the table, such as "no rows
yet", is left out. Each table is named once, with its first row of another
height. A denser control dropping 4 in height, and alerts never made denser,
need a reading of intent, so they are left to the eye.
"""
from __future__ import annotations

from probelib import KEY_NAME
from scanlib import house_result
from uiux_core import FAIL, Finding, number

LINE = "S8"
HOUSE = house_result(LINE)
HEIGHTS = (24, 32, 40, 48, 64)
LIMIT = "24, 32, 40, 48 or 64 px"

ROWS = r"""() => {
""" + KEY_NAME + r"""
  const out = [];
  for (const t of document.querySelectorAll('table, [role=table], [role=grid]')) {
    const rows = [...t.querySelectorAll('tbody > tr, [role=rowgroup] > [role=row]')]
      .filter(r => !r.closest('thead') && !r.querySelector(':scope > th:only-child') && uiuxShown(r)
              && ![...r.children].every(c => c.tagName === 'TH' || c.getAttribute('role') === 'columnheader'));
    const width = Math.max(0, ...rows.map(r => r.children.length));
    const real = rows.filter(r => !(r.children.length === 1 && (width > 1 || r.children[0].colSpan > 1)));
    out.push({name: uiuxKeyName(t).split(' "')[0], heights: real.map(r => r.getBoundingClientRect().height)});
  }
  return out;
}"""


def measure(page, run):
    for table in page.evaluate(ROWS):
        odd = [h for h in table["heights"] if not any(abs(h - ok) <= 0.5 for ok in HEIGHTS)]
        if odd:
            yield Finding(LINE, FAIL, {"page": run.label, "element": table["name"]},
                          f"a row {number(round(odd[0], 1))} px high", LIMIT)
