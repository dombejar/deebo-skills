"""Line L11: what the person must notice has high contrast. Structure has as
little as it can.

The main actions are the filled buttons; the loudest of them sets the bar.
Structure is a divider (hr) or the border of a part that is not a control.
A line of structure louder than the loudest main action is named.
"""
from __future__ import annotations

from probelib import looks, ratio_text
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "L11"
HOUSE = house_result(LINE)
MOST = 6

LOUDNESS = r"""() => {
  const L = __looks;
  let act = null;
  for (const el of document.querySelectorAll('button, [role=button], input[type=submit], input[type=button]')) {
    if (el.disabled || !L.shown(el)) continue;
    const fill = L.bg(el), around = L.bg(el, false);
    if (!fill || !around || L.hex(fill) === L.hex(around)) continue;
    const r = L.contrast(fill, around);
    if (!act || r > act.ratio) act = {name: L.name(el), ratio: r};
  }
  if (!act) return {act: null, lines: []};
  const lines = [];
  let n = 0;
  for (const el of document.querySelectorAll('body *')) {
    if (++n > 1500) break;
    if (el.matches('button, input, select, textarea, a, [role=button]') || !L.shown(el)) continue;
    const around = L.bg(el, false);
    if (!around) continue;
    let c = L.border(el);
    if (el.tagName === 'HR' && !c) c = L.rgba(getComputedStyle(el).backgroundColor);
    if (!c || c[3] === 0) continue;
    c = [c[0], c[1], c[2], c[3] * L.opacity(el)];  // a faded rule is quieter
    const r = L.contrast(L.over(c, around), around);
    if (r > act.ratio) lines.push({name: L.name(el), ratio: r});
  }
  return {act, lines};
}"""


def measure(page, run):
    looks(page)
    got = page.evaluate(LOUDNESS)
    if not got["act"]:
        return
    for s in got["lines"][:MOST]:
        yield Finding(LINE, FAIL, {"page": run.label, "element": s["name"]},
                      f"line at {ratio_text(s['ratio'])}, louder than {got['act']['name']} at "
                      f"{ratio_text(got['act']['ratio'])}", "structure quieter than the main action")
