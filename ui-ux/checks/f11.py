"""Line F11: calls that do not need each other start together.

Reads the page's own calls (fetch and XHR) after it settles and finds the
longest run of calls where each starts within 50 ms of the last one's end.
Two in a row may be needed (sign in, then ask); three or more fail.
"""
from __future__ import annotations

from probe_kit import settle
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "F11"
HOUSE = house_result(LINE)  # warn: the line's text gives no number
MOST_IN_A_ROW = 2
GAP_MS = 50

CHAIN = r"""(gap) => {
  const e = performance.getEntriesByType('resource')
    .filter(r => r.initiatorType === 'fetch' || r.initiatorType === 'xmlhttprequest')
    .sort((a, b) => a.startTime - b.startTime);
  const best = e.map(() => 1), prev = e.map(() => -1);
  for (let j = 0; j < e.length; j++) for (let i = 0; i < j; i++) {
    const wait = e[j].startTime - e[i].responseEnd;
    if (wait >= 0 && wait <= gap && best[i] + 1 > best[j]) { best[j] = best[i] + 1; prev[j] = i; }
  }
  let end = -1;
  best.forEach((b, j) => { if (end < 0 || b > best[end]) end = j; });
  const names = [];
  for (let j = end; j >= 0; j = prev[j]) {
    const u = new URL(e[j].name);
    names.unshift(u.pathname.split('/').pop() || u.pathname);
  }
  return names;
}"""


def measure(page, run):
    settle(page)
    names = page.evaluate(CHAIN, GAP_MS)
    if len(names) > MOST_IN_A_ROW:
        shown = ", ".join(names[:5]) + (", ..." if len(names) > 5 else "")
        yield Finding(LINE, FAIL, {"page": run.label, "element": "calls on load"},
                      f"{len(names)} calls in a row: {shown}", f"at most {MOST_IN_A_ROW} in a row")
