"""Line L5: one color means one thing.

Finds the colors that say "error" (role=alert, aria-invalid, or a class or id
with error, danger or invalid) and the colors that say "act" (links and
filled buttons that are not errors). A saturated color used for both is named.
"""
from __future__ import annotations

from probelib import looks
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "L5"
HOUSE = house_result(LINE)

MEANINGS = r"""() => {
  const L = __looks;
  const bad = /(^|[\s_-])(error|danger|invalid|destructive)($|[\s_-])/i;
  const isErr = el => el.closest('[role=alert], [aria-invalid="true"]') ||
    [el, el.parentElement].some(e => e && bad.test((e.className && e.className.baseVal === undefined ? e.className : '') + ' ' + e.id));
  const err = new Map(), act = new Map();
  const keep = (map, c, el) => {
    if (c[3] < 0.5) return;
    const [h, s, l] = L.hsl(c);
    if (s < 0.35 || l < 0.15 || l > 0.85) return;
    const hex = L.hex(c);
    if (!map.has(hex)) map.set(hex, L.name(el));
  };
  let n = 0;
  for (const el of document.querySelectorAll('body *')) {
    if (++n > 1500) break;
    if (!L.shown(el)) continue;
    const cs = getComputedStyle(el);
    if (isErr(el)) {
      keep(err, L.rgba(cs.color), el); keep(err, L.rgba(cs.backgroundColor), el);
      const b = L.border(el); if (b) keep(err, b, el);
    } else if (el.matches('a[href]')) keep(act, L.rgba(cs.color), el);
    else if (el.matches('button, [role=button], input[type=submit], input[type=button]')) keep(act, L.rgba(cs.backgroundColor), el);
  }
  return [...err.entries()].filter(([hex]) => act.has(hex)).map(([hex, where]) => ({hex, err: where, act: act.get(hex)}));
}"""


def measure(page, run):
    looks(page)
    for m in page.evaluate(MEANINGS)[:5]:
        yield Finding(LINE, FAIL, {"page": run.label, "element": m["act"]},
                      f"{m['hex']} also marks an error, at {m['err']}", "one color, one meaning")
