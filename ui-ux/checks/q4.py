"""Line Q4: in a grid, the arrow keys move one cell and stop at the edge. Enter or F2 edits. Escape goes back.

For each role="grid", the focus goes to its first cell that takes focus (a
cell itself, never a button or link inside one). A grid that keeps the focus
on itself and moves aria-activedescendant is "not measured".
ArrowRight must move it to the next cell of the same row.
Pressed once more than the row has cells, ArrowRight must stop on the last
cell. Then Enter (or F2) on a cell: when that moves the focus into a field in
the cell, Escape must bring it back to the cell. A grid where neither key
opens a field is read-only, and that part is not judged.
"""
from __future__ import annotations

from probelib import KEY_NAME, block_writes
from scanlib import house_result
from uiux_core import FAIL, NOT_MEASURED, Finding

LINE = "Q4"
HOUSE = house_result(LINE)
LIMIT = "arrows move one cell and stop at the edge; Escape goes back"

GRIDS = r"""() => {
""" + KEY_NAME + r"""
  return [...document.querySelectorAll('[role=grid]')].filter(uiuxShown).map((g, i) => {
    g.setAttribute('data-uiux-g', String(i + 1));
    return {key: String(i + 1), name: uiuxKeyName(g).split(' "')[0]};
  });
}"""

AT = r"""(key) => {
  const g = document.querySelector('[data-uiux-g="' + key + '"]');
  const a = document.activeElement;
  const cell = a && a.closest('[role=gridcell], [role=columnheader], [role=rowheader], td, th');
  if (!cell || !g.contains(cell)) return {cell: null, field: false};
  const row = cell.closest('[role=row], tr');
  const cells = [...row.querySelectorAll('[role=gridcell], [role=columnheader], [role=rowheader], td, th')];
  const rows = [...g.querySelectorAll('[role=row], tr')];
  return {cell: rows.indexOf(row) + ':' + cells.indexOf(cell), width: cells.length,
          field: a !== cell && a.matches('input, textarea, select, [contenteditable=""], [contenteditable=true]')};
}"""

START = r"""(key) => {
  const g = document.querySelector('[data-uiux-g="' + key + '"]');
  const c = g.querySelector('[role=gridcell][tabindex], td[tabindex], th[tabindex], [role=columnheader][tabindex], [role=rowheader][tabindex]');
  if (c) { c.focus(); return 'cell'; }
  if (g.hasAttribute('aria-activedescendant') || g.hasAttribute('tabindex')) return 'grid';
  return '';
}"""


def measure(page, run):
    block_writes(page)  # a key may act, as Enter or F2 on a cell: stop every write
    for g in page.evaluate(GRIDS):
        part = {"page": run.label, "element": g["name"]}
        start = page.evaluate(START, g["key"])
        if start == "grid":
            yield Finding(LINE, NOT_MEASURED, part,
                          note="the grid keeps the focus itself (aria-activedescendant); its keys are not read")
            continue
        if not start:
            yield Finding(LINE, FAIL, part, "no cell in the grid takes focus", LIMIT)
            continue
        at = page.evaluate(AT, g["key"])
        if at["cell"] is None:
            continue
        row, col = map(int, at["cell"].split(":"))
        page.keyboard.press("ArrowRight")
        moved = page.evaluate(AT, g["key"])
        if at["width"] > 1 and moved["cell"] != f"{row}:{col + 1}":
            yield Finding(LINE, FAIL, part, "ArrowRight does not move one cell", LIMIT)
            continue
        for _ in range(at["width"] + 1):
            page.keyboard.press("ArrowRight")
        edge = page.evaluate(AT, g["key"])
        if edge["cell"] != f"{row}:{at['width'] - 1}":
            yield Finding(LINE, FAIL, part, "ArrowRight does not stop at the edge", LIMIT)
            continue
        for key in ("Enter", "F2"):
            page.keyboard.press(key)
            if page.evaluate(AT, g["key"])["field"]:
                page.keyboard.press("Escape")
                back = page.evaluate(AT, g["key"])
                if back["field"] or back["cell"] is None:
                    yield Finding(LINE, FAIL, part, "Escape does not go back to the cell", LIMIT)
                break
