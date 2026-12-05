"""Line J8: Page sections sit 32 or more apart. Parts of a form sit about 32 apart.

A page check, on the desk size. Reads two kinds of pair:
- Sections: two visible siblings that follow each other, stacked, where each
  is a section, article or main, or a div that is a direct child of main or
  body and holds 2 or more parts. A header, nav, footer or aside never
  counts: an app bar is not a page section. The gap is
  from one visible edge to the next (line J12; see layoutlib). Under 32 px
  fails; 31 up to 32 px is near.
- Form parts: two fieldsets that follow each other in one parent. "About 32"
  is read as 24 to 40 px: a gap outside that is named.
Leaves out: sections that sit side by side, and every pair in a box that sets
any of its parts side by side (a grid or a wrapped row of cards: its rows are
not stacked sections), pairs with a hidden part, divs that are not direct
children of main or body (cards, rows: no way to tell they are sections), form
parts other than fieldsets, and any pair that overlaps. The 12-column grid is
another line's.
"""
from __future__ import annotations

import layoutlib
from scanlib import house_result
from uiux_core import FAIL, Finding, judge

LINE = "J8"
HOUSE = house_result(LINE)
SECTION_MIN, NEAR_BY = 32, 1
FORM_LOW, FORM_HIGH = 24, 40
MAX_FINDINGS = 30

READ = r"""() => {
  const L = window.__lay;
  const KINDS = ['SECTION', 'ARTICLE', 'MAIN'];
  const placed = k => { const p = getComputedStyle(k).position; return p === 'absolute' || p === 'fixed'; };
  const isSection = el => {
    if (KINDS.includes(el.tagName)) return true;
    if (el.tagName !== 'DIV') return false;
    const up = el.parentElement;
    if (!up || !['MAIN', 'BODY'].includes(up.tagName)) return false;
    return [...el.children].filter(k => L.vbox(k)).length >= 2;
  };
  const out = [];
  const parents = new Set([document.body, ...document.querySelectorAll('body *')]);
  for (const p of parents) {
    if (!L.shown(p)) continue;
    const kids = [...p.children].filter(k => !placed(k) && L.vbox(k));
    // A box that sets any parts side by side (a grid of cards, a wrapped row)
    // lays out rows, not stacked sections: its rows are left out.
    const boxes = kids.map(k => L.vbox(k));
    const sideBySide = boxes.some((a, i) => boxes.some((b, j) => j > i && a.t < b.b - 0.5 && b.t < a.b - 0.5));
    if (sideBySide) continue;
    for (let i = 1; i < kids.length; i++) {
      const a = kids[i - 1], b = kids[i];
      const ab = L.vbox(a), bb = L.vbox(b);
      if (bb.t < ab.b - 0.5) continue;
      const gap = bb.t - ab.b;
      if (isSection(a) && isSection(b)) out.push({kind: 'section', a: L.name(a), b: L.name(b), gap});
      else if (a.tagName === 'FIELDSET' && b.tagName === 'FIELDSET') out.push({kind: 'form', a: L.name(a), b: L.name(b), gap});
    }
  }
  return out;
}"""


def measure(page, run):
    layoutlib.load(page)
    n = 0
    for g in page.evaluate(READ):
        if g["kind"] == "section":
            result = judge(g["gap"], SECTION_MIN, NEAR_BY)
            limit = "sections 32 px apart or more"
        else:
            result = FAIL if (g["gap"] < FORM_LOW or g["gap"] > FORM_HIGH) else "pass"
            limit = "form parts about 32 px apart (24 to 40 px)"
        if result != "pass" and n < MAX_FINDINGS:
            n += 1
            yield Finding(LINE, result, {"page": run.label, "element": f"{g['a']} and {g['b']}"},
                          f"{layoutlib.num(g['gap'])} px apart", limit)
