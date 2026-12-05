"""Line N2: radius follows size, on one scale: small 4, medium 8, large 16.
A chip and a dialog never share a corner.

The scale is the project's "radius" scale from its design file, or 4, 8 and
16 when it has none; 0 and a full round (a pill or a circle) are always
allowed. The scan reads each border-radius in px in the CSS: a value off
the scale is named, and so is a chip rule (chip, tag, badge, pill) with
the same corner as a dialog rule (dialog, modal, sheet). The probe reads
the drawn corners on the page: a part off the scale, and a chip and a dialog
that share a corner.
"""
from __future__ import annotations

import re

from probelib import looks
from scanlib import STYLE_FILES, blank_comments, css_rules, house_result, line_of
from uiux_core import FAIL, Finding, NoScale, number, scale

LINE = "N2"
HOUSE = house_result(LINE)
FILES = STYLE_FILES
LINE_SCALE = [4, 8, 16]
FULL = 999          # a radius this big or more is a full round
EVEN = 0.5
MOST = 8
_CHIP = re.compile(r"chip|(?<![\w-])tag(?![\w-])|badge|pill", re.I)
_DIALOG = re.compile(r"dialog|modal|sheet", re.I)
_PX = re.compile(r"^(\d*\.?\d+)px$")


def steps() -> tuple[list[float], str]:
    """The radius scale and where it came from."""
    try:
        return sorted(scale("radius")), "the project's radius scale"
    except NoScale:
        return LINE_SCALE, "the scale 4, 8, 16"


def on_scale(r: float, sc: list[float]) -> bool:
    return r <= EVEN or r >= FULL or any(abs(r - s) <= EVEN for s in sc)


def _radii(value: str) -> list[float] | None:
    """The px radii in a border-radius value; None when any part is not plain px or 0."""
    out = []
    for part in value.replace("/", " ").split():
        if part == "0":
            out.append(0.0)
            continue
        m = _PX.match(part)
        if not m:
            return None
        out.append(float(m.group(1)))
    return out or None


def scan_file(path: str, text: str):
    sc, named = steps()
    text = blank_comments(path, text)
    chips, dialogs = [], []
    for rule in css_rules(path, text):
        if rule.is_at:
            continue
        for prop, value, pos in rule.decls():
            if prop != "border-radius":
                continue
            radii = _radii(value)
            if radii is None:
                continue
            off = [r for r in radii if not on_scale(r, sc)]
            if off:
                yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, pos)},
                              f"{rule.selector.strip()[:60]}: border-radius {value}", f"on {named}, or 0, or round")
            if _CHIP.search(rule.selector):
                chips.append((rule.selector.strip(), max(radii)))
            elif _DIALOG.search(rule.selector):
                dialogs.append((rule.selector.strip(), max(radii), pos))
    for d_sel, d_r, pos in dialogs:
        same = next((c for c in chips if abs(c[1] - d_r) <= EVEN and 0 < d_r < FULL), None)
        if same:
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, pos)},
                          f"{d_sel[:40]} and {same[0][:40]} share a {number(d_r)} px corner", "a chip and a dialog differ")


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
    sc, named = steps()
    looks(page)
    got = page.evaluate(CORNERS)
    off = [p for p in got["parts"] if not on_scale(p["r"], sc)]
    for p in off[:MOST]:
        yield Finding(LINE, FAIL, {"page": run.label, "element": p["name"]},
                      f"{number(p['r'])} px corner", f"on {named}, or 0, or round")
    for d in got["dialogs"][:MOST]:
        same = next((c for c in got["chips"] if not c["full"] and not d["full"] and abs(c["r"] - d["r"]) <= EVEN), None)
        if same:
            yield Finding(LINE, FAIL, {"page": run.label, "element": d["name"]},
                          f"shares a {number(d['r'])} px corner with {same['name']}", "a chip and a dialog differ")
