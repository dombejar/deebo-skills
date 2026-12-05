"""Line G1: layout shift stays under 0.1. Nothing moves after the answer shows.

Watches the page load from its first moment. Adds up the browser's own
layout-shift score, and names each control (a button, a link, a field)
that moved 4 px or more after it showed.
"""
from __future__ import annotations

from probe_kit import NAME_JS, NEAR_SHARE, watch
from uiux_core import FAIL, PASS, Finding, judge

LINE = "G1"
LIMIT = 0.1
MOVE_PX = 4   # a smaller move (a font swap, rounding) is not named
CONTROLS = "a[href], button, input:not([type=hidden]), select, textarea, [role=button], [role=link]"

MOVED = "(q) => { " + NAME_JS + r"""
  const W = window.__uiuxWatch;
  if (!W) return {score: 0, moved: []};
  const score = W.shifts.filter(s => !s.input).reduce((a, s) => a + s.value, 0);
  const by = new Map();
  for (const m of W.moves) {
    if (!m.el.matches(q)) continue;
    const d = by.get(m.el) || {name: uiuxName(m.el), dx: 0, dy: 0};
    d.dx += m.dx; d.dy += m.dy; by.set(m.el, d);
  }
  return {score, moved: [...by.values()]};
}"""


def way(dx: float, dy: float) -> str:
    if abs(dy) >= abs(dx):
        return f"{round(abs(dy))} px {'down' if dy > 0 else 'up'}"
    return f"{round(abs(dx))} px {'right' if dx > 0 else 'left'}"


def measure(page, run):
    watch(page)
    got = page.evaluate(MOVED, CONTROLS)
    score = got["score"]
    result = judge(score, LIMIT, LIMIT * NEAR_SHARE, higher_is_better=False)
    if result != PASS:
        yield Finding(LINE, result, {"page": run.label, "element": "whole page"},
                      f"layout shift {score:.2f}", f"under {LIMIT}")
    moved = [m for m in got["moved"] if max(abs(m["dx"]), abs(m["dy"])) >= MOVE_PX]
    for m in moved[:5]:
        yield Finding(LINE, FAIL, {"page": run.label, "element": m["name"]},
                      f"moved {way(m['dx'], m['dy'])} after it showed", "nothing moves")
