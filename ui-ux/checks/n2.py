"""Line N2: radius follows size, on one scale: small 4, medium 8, large 16.
A chip and a dialog never share a corner.

The scan half (ticket 186) reads each border radius the project types,
through CSS variables to their definitions, and finds a length in px or rem
(rem at 16) that is not a step of the design file's radius scale. A pill or
a circle (999px or more, or a %) is left out, and so are zero and math such
as calc(). With no radius scale, the scan is not measured.

The probe half (ticket 192) reads the drawn corners on the page. A chip
(class chip, tag, badge or pill) and a dialog (a dialog role, or class
dialog, modal or sheet) that share a corner are named. With a radius scale
in the design file, a part whose corner is off it is named too; a circle or
a pill is left out.
"""
from __future__ import annotations

from probelib import looks
from scanlib import house_result, off_scale, value_sites
from uiux_core import FAIL, Finding, NoScale, number, scale

LINE = "N2"
HOUSE = house_result(LINE)
EVEN = 0.5
MOST = 8


def scan_project(files):
    steps = scale("radius")
    limit = "on the radius scale: " + ", ".join(number(s) for s in steps)
    for site in value_sites(files):
        if site.kind == "radius":
            off = off_scale(site, steps)
            if off:
                yield Finding(LINE, FAIL, {"file": site.path, "line": site.line}, site.shown, limit)


CORNERS = r"""() => {
  const L = __looks, parts = [], chips = [], dialogs = [];
  let n = 0;
  for (const el of document.querySelectorAll('body *')) {
    if (++n > 2000) break;
    if (!L.shown(el) || !L.boxed(el)) continue;
    const r = L.radii(el)[0], box = el.getBoundingClientRect();
    if (r <= 0.5) continue;
    const full = r >= Math.min(box.width, box.height) / 2 - 1;
    const words = (typeof el.className === 'string' ? el.className : '') + ' ' + el.id;
    const rec = {name: L.name(el), r, full};
    if (el.matches('dialog, [role=dialog], [role=alertdialog]') || /dialog|modal|sheet/i.test(words)) dialogs.push(rec);
    else if (/chip|(^|[\s_-])tag($|[\s_-])|badge|pill/i.test(words)) chips.push(rec);
    if (!full) parts.push(rec);
  }
  return {parts, chips, dialogs};
}"""


def measure(page, run):
    looks(page)
    got = page.evaluate(CORNERS)
    try:
        steps = scale("radius")
    except NoScale:
        steps = None   # the scan half says the scale is missing; the probe still reads chips and dialogs
    if steps:
        off = [p for p in got["parts"] if not any(abs(p["r"] - s) <= EVEN for s in steps)]
        for p in off[:MOST]:
            yield Finding(LINE, FAIL, {"page": run.label, "element": p["name"]},
                          f"{number(p['r'])} px corner", "on the radius scale: " + ", ".join(number(s) for s in steps))
    for d in got["dialogs"][:MOST]:
        same = next((c for c in got["chips"] if not c["full"] and not d["full"] and abs(c["r"] - d["r"]) <= EVEN), None)
        if same:
            yield Finding(LINE, FAIL, {"page": run.label, "element": d["name"]},
                          f"shares a {number(d['r'])} px corner with {same['name']}", "a chip and a dialog differ")
