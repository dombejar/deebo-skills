"""Line J1: Every gap and every padding is on one scale. The smallest step is 4, and most gaps are on 8.

Two halves. The scale is the project's "space" scale, from the design file
the project file names; with none, the line is not measured.

The scan half (ticket 186), scan_project: reads each margin, padding and gap
the project types, through CSS variables to their definitions, and finds a
length in px or rem (rem at 16) that is not a step of the scale. A comment on
the same line that notes an exception leaves that value out, as J2 says.
Zero, auto, %, em, viewport units and math such as calc() are left out.

The page half (ticket 191), measure: reads two things on each page:
- the padding of each box that shows an edge (a border, a background, a
  shadow, or a part the browser draws, such as a button): each side's
  padding as set, when it is more than 0;
- the gap between each two parts that sit next to each other in one box:
  between stacked parts, from one visible edge to the next (line J12; see
  layoutlib); between parts side by side, as grid columns, from one part's
  box to the next, so uneven text in the columns does not move the gap.
A value counts as on the scale when it is within 0.5 px of a step. A gap
or padding larger than the scale's largest step, and a 0, are left out.
The line's "the smallest step is 4, and most gaps are on 8" is the design
file's business: the check reads the scale the file gives and does not judge
the scale itself.
Parts that overlap, inline parts, parts placed with position absolute or
fixed, parts inside a block of running text, parts a box spreads apart
(justify-content space-between and the like, or an auto margin: see layoutlib
spread), and two inline-level parts with a space between them in the markup
(the browser's word space) are left out.
"""
from __future__ import annotations

import layoutlib
from scanlib import house_result, off_scale, value_sites
from uiux_core import FAIL, Finding, number, scale

LINE = "J1"
HOUSE = house_result(LINE)
KINDS = ("space",)
SLACK = 0.5
MAX_FINDINGS = 30

READ = r"""() => {
  const L = window.__lay;
  const out = {pads: [], gaps: []};
  for (const el of document.querySelectorAll('body *')) {
    if (['SCRIPT', 'STYLE', 'TEMPLATE', 'NOSCRIPT'].includes(el.tagName)) continue;
    if (!L.shown(el)) continue;
    const r = el.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) continue;
    if (L.hasEdge(el) && !['IMG', 'SVG', 'HR', 'VIDEO', 'CANVAS', 'IFRAME'].includes(el.tagName.toUpperCase())) {
      const s = getComputedStyle(el);
      const sides = ['Top', 'Right', 'Bottom', 'Left'].map(k => parseFloat(s['padding' + k]) || 0);
      out.pads.push({name: L.name(el), sides});
    }
    // The parts next to each other in this box, in order. A block of running
    // text (a box with words of its own) and inline or placed parts are left out.
    if (L.ownText(el) || L.spread(el)) continue;
    const kids = [...el.children].filter(k => {
      const s = getComputedStyle(k);
      return s.display !== 'inline' && s.position !== 'absolute' && s.position !== 'fixed';
    }).map(k => [k, L.vbox(k)]).filter(([k, b]) => b);
    for (let i = 0; i + 1 < kids.length; i++) {
      const [a, ab] = kids[i], [b, bb] = kids[i + 1];
      // Two inline-level parts with a space between them in the markup sit
      // a word space apart: the browser's space, not a gap anyone set.
      const inlineLevel = k => getComputedStyle(k).display.startsWith('inline');
      let spaced = false;
      for (let n = a.nextSibling; n && n !== b; n = n.nextSibling) if (n.nodeType === 3) spaced = true;
      if (spaced && inlineLevel(a) && inlineLevel(b)) continue;
      // Side by side, as columns: the gap runs from one column's box to the
      // next, not from the end of its longest text line (uneven text would
      // give an uneven gap). Stacked: from one visible edge to the next.
      const ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
      const down = bb.t - ab.b;
      let g = null;
      if (rb.left >= ra.right - 0.5 && rb.top < ra.bottom - 0.5) g = rb.left - ra.right;
      else if (down >= -0.5 && bb.t >= ab.t) g = down;
      if (g !== null) out.gaps.push({a: L.name(a), b: L.name(b), gap: Math.max(0, g)});
    }
  }
  return out;
}"""


def scan_project(files):
    steps = scale("space")
    limit = "on the space scale: " + ", ".join(number(s) for s in steps)
    for site in value_sites(files):
        if site.kind in KINDS and not site.noted:
            off = off_scale(site, steps)
            if off:
                yield Finding(LINE, FAIL, {"file": site.path, "line": site.line}, site.shown, limit)


def _off(value: float, steps: list[float]) -> bool:
    return value > SLACK and value <= max(steps) + SLACK and all(abs(value - s) > SLACK for s in steps)


def measure(page, run):
    steps = scale("space")
    limit = "on the space scale: " + ", ".join(layoutlib.num(s) for s in steps)
    layoutlib.load(page)
    got = page.evaluate(READ)
    seen, n = set(), 0
    for p in got["pads"]:
        for side, v in zip(("top", "right", "bottom", "left"), p["sides"]):
            if _off(v, steps) and (p["name"], v) not in seen and n < MAX_FINDINGS:
                seen.add((p["name"], v))
                n += 1
                yield Finding(LINE, FAIL, {"page": run.label, "element": p["name"]},
                              f"padding {side} {layoutlib.num(v)} px", limit)
    for g in got["gaps"]:
        key = (g["a"], g["b"])
        if _off(g["gap"], steps) and key not in seen and n < MAX_FINDINGS:
            seen.add(key)
            n += 1
            yield Finding(LINE, FAIL, {"page": run.label, "element": f"{g['a']} and {g['b']}"},
                          f"{layoutlib.num(g['gap'])} px apart", limit)
