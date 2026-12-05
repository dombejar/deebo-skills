"""Line L4: a control's edge and its focus ring are 3 to 1 against what is
beside them. A greyed-out control is exempt.

For each control, its edge is its border or its fill, whichever stands out
more from what is around it. A control with neither (a text button) is left
out. Then it gets focus, and a drawn outline is read against what is around
it. Native checkboxes, radios and sliders are left out: the browser draws them.
"""
from __future__ import annotations

from probelib import block_writes, looks, ratio_text
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "L4"
HOUSE = house_result(LINE)
NEED = 3.0
MOST = 12

EDGES = r"""() => {
  const L = __looks, out = [];
  for (const el of L.controls()) {
    if (out.length >= 24) break;
    if (el.disabled || el.getAttribute('aria-disabled') === 'true') continue;
    if (['checkbox', 'radio', 'range', 'color', 'file'].includes((el.type || '').toLowerCase())) continue;
    const around = L.bg(el, false);
    if (!around) continue;
    const fill = L.bg(el), b = L.border(el);
    const edges = [];
    if (fill && L.hex(fill) !== L.hex(around)) edges.push(['fill', fill]);
    if (b) edges.push(['border', L.over(b, around)]);
    if (!edges.length) continue;
    const best = edges.map(([k, c]) => [k, c, L.contrast(c, around)]).sort((x, y) => y[2] - x[2])[0];
    const rec = {name: L.name(el), edge: best[0], hex: L.hex(best[1]), around: L.hex(around), ratio: best[2], ring: null};
    const rest = getComputedStyle(el).boxShadow;
    el.focus({preventScroll: true});
    const drawn = document.activeElement === el ? L.ring(el, rest) : null;
    if (drawn) {
      const ring = L.over(drawn, around);
      rec.ring = {hex: L.hex(ring), ratio: L.contrast(ring, around)};
    }
    el.blur();
    out.push(rec);
  }
  return out;
}"""


def measure(page, run):
    block_writes(page)   # it focuses parts; a focus handler could save
    looks(page)
    found = 0
    for c in page.evaluate(EDGES):
        part = {"page": run.label, "element": c["name"]}
        if c["ratio"] < NEED and found < MOST:
            found += 1
            yield Finding(LINE, FAIL, part, f"{c['edge']} {ratio_text(c['ratio'])}, {c['hex']} beside {c['around']}",
                          f"{NEED:g} to 1")
        if c["ring"] and c["ring"]["ratio"] < NEED and found < MOST:
            found += 1
            yield Finding(LINE, FAIL, part, f"focus ring {ratio_text(c['ring']['ratio'])}, {c['ring']['hex']} beside "
                          f"{c['around']}", f"{NEED:g} to 1")
