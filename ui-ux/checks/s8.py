"""Line S8: rows are 24, 32, 40, 48 or 64 high.

Reads the height of each body row of each table (tbody rows, or role="row"
outside a header). Each table is named once, with its first row of another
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
      .filter(r => !r.closest('thead') && !r.querySelector(':scope > th:only-child') && uiuxShown(r));
    out.push({name: uiuxKeyName(t).split(' "')[0], heights: rows.map(r => r.getBoundingClientRect().height)});
  }
  return out;
}"""


def measure(page, run):
    for table in page.evaluate(ROWS):
        odd = [h for h in table["heights"] if not any(abs(h - ok) <= 0.5 for ok in HEIGHTS)]
        if odd:
            yield Finding(LINE, FAIL, {"page": run.label, "element": table["name"]},
                          f"a row {number(round(odd[0], 1))} px high", LIMIT)
