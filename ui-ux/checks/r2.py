"""Line R2: a raised dark surface is lighter, by a set table: 5% white at
level 1, up to 16% at level 24.

Opens the page as a device that asks for dark. Each raised surface (a part
with a shadow, or a dialog, menu or listbox, with a fill of its own) is
compared with the page: how much white over the page gives its fill. Under
5% or over 16% is named. Which level a surface stands at is not read, so a
surface inside the table is taken as right.
"""
from __future__ import annotations

from probelib import in_dark, looks
from scanlib import house_result
from uiux_core import FAIL, NOT_MEASURED, Finding

LINE = "R2"
HOUSE = house_result(LINE)
LOW, HIGH = 0.05, 0.16
EVEN = 0.01   # a point of white either way still counts
MOST = 8

SURFACES = r"""() => {
  const L = __looks, page = L.page(), out = [];
  let n = 0;
  for (const el of document.querySelectorAll('body *')) {
    if (++n > 2000 || out.length >= 40) break;
    const cs = getComputedStyle(el);
    const raised = cs.boxShadow !== 'none' || el.matches('dialog, [role=dialog], [role=alertdialog], [role=menu], [role=listbox]');
    if (!raised || L.rgba(cs.backgroundColor)[3] < 0.9 || !L.shown(el)) continue;
    const own = L.bg(el);
    if (!own) continue;
    // White over the page: own = page + a * (255 - page), read from the brightest channel.
    const k = [0, 1, 2].reduce((b, i) => (255 - page[i] > 255 - page[b] ? i : b), 0);
    const white = (own[k] - page[k]) / Math.max(1, 255 - page[k]);
    out.push({name: L.name(el), white, own: L.hex(own), page: L.hex(page)});
  }
  return out;
}"""


def measure(page, run):
    if not in_dark(page, run):
        yield Finding(LINE, NOT_MEASURED, {"page": run.label}, note="the page has no dark form")
        return
    found = 0
    looks(page)
    for s in page.evaluate(SURFACES):
        if LOW - EVEN <= s["white"] <= HIGH + EVEN:
            continue
        found += 1
        if found > MOST:
            return
        yield Finding(LINE, FAIL, {"page": run.label, "element": s["name"]},
                      f"{s['white'] * 100:.0f}% white over the page ({s['own']} on {s['page']})",
                      f"{LOW * 100:.0f}% to {HIGH * 100:.0f}% white")
