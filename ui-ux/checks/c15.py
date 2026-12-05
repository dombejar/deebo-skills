"""Line C15: The label sits above its field, and closer to it than fields sit to each other.

A page check. Reads each visible label that points to a field: a label with a
for, or a label around a field. Checkboxes and radios are left out, their words
sit beside them. The label's text is measured by its drawn lines (a range over
its text), not by its box. The label must sit above: the bottom of its text at
or above the top of the field. A label to the left of its field is named
"label beside its field"; one below is named "label below its field". Then
the gap from the label's text to its field must be smaller than the gap from
this label-and-field pair to the one before or after it in the same form
(pairs side by side in a row are not compared). A label gap equal to the field
gap, or less than 1 px under it, is near. Left out: visually hidden labels (a box 1 px or smaller, or
absolute with a clip), fields with no label (a
placeholder is not a label), a form with only one pair, and hidden labels.
Ticket 191's J4 measures the same gap.
"""
from __future__ import annotations

from scanlib import house_result
from uiux_core import FAIL, NEAR, PASS, Finding, judge, number

LINE = "C15"
HOUSE = house_result(LINE)
MAX_FINDINGS = 30
TOL_PX = 1   # a label's text may dip 1 px into the field's top: rounding

PAIRS = r"""() => {
  const skip = new Set(['hidden', 'checkbox', 'radio', 'submit', 'button', 'reset', 'image']);
  const nameOf = (el) => {
    let n = el.tagName.toLowerCase();
    if (el.id) n += '#' + el.id;
    else if (el.getAttribute('name')) n += '[name=' + el.getAttribute('name') + ']';
    else if (el.classList.length) n += '.' + [...el.classList].slice(0, 2).join('.');
    return n;
  };
  const shown = (el) => {
    for (let e = el; e && e.nodeType === 1; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (cs.display === 'none' || cs.visibility === 'hidden') return false;
    }
    return true;
  };
  const forms = [...document.querySelectorAll('form, [role=form]')];
  const out = [];
  document.querySelectorAll('label').forEach((label) => {
    const field = label.control;
    if (!field || !['INPUT', 'SELECT', 'TEXTAREA'].includes(field.tagName)) return;
    if (field.tagName === 'INPUT' && skip.has((field.type || 'text').toLowerCase())) return;
    if (!shown(label) || !shown(field)) return;
    // A visually hidden label (read by a screen reader only) has no place to judge.
    const lr = label.getBoundingClientRect(), lcs = getComputedStyle(label);
    if (lr.width <= 1 || lr.height <= 1) return;
    if (lcs.position === 'absolute' && ((lcs.clip !== 'auto' && lcs.clip !== '') || lcs.clipPath !== 'none')) return;
    const fr = field.getBoundingClientRect();
    if (fr.width <= 1 || fr.height <= 1) return;
    let top = Infinity, bottom = -Infinity, left = Infinity, right = -Infinity;
    const walker = document.createTreeWalker(label, NodeFilter.SHOW_TEXT);
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      if (!n.nodeValue.trim() || field.contains(n)) continue;
      const range = document.createRange();
      range.selectNodeContents(n);
      for (const r of range.getClientRects()) {
        if (r.width < 1 || r.height < 1) continue;
        top = Math.min(top, r.top); bottom = Math.max(bottom, r.bottom);
        left = Math.min(left, r.left); right = Math.max(right, r.right);
      }
    }
    if (bottom === -Infinity) return;
    const form = field.closest('form, [role=form]');
    out.push({name: nameOf(field), form: form ? forms.indexOf(form) : -1,
              lt: top + scrollY, lb: bottom + scrollY, ll: left, lr: right,
              ft: fr.top + scrollY, fb: fr.bottom + scrollY, fl: fr.left, fr: fr.right});
  });
  return out;
}"""


def _overlap(a_top, a_bot, b_top, b_bot):
    return min(a_bot, b_bot) - max(a_top, b_top)


def measure(page, run):
    by_form = {}
    for p in page.evaluate(PAIRS):
        by_form.setdefault(p["form"], []).append(p)
    count = 0
    for group in by_form.values():
        group.sort(key=lambda p: (min(p["lt"], p["ft"]), p["fl"]))
        for i, p in enumerate(group):
            if count >= MAX_FINDINGS:
                return
            element = {"page": run.label, "element": p["name"]}
            if p["lb"] > p["ft"] + TOL_PX:
                if p["lt"] >= p["fb"] - TOL_PX:
                    value = "label below its field"
                else:
                    value = "label beside its field"
                count += 1
                yield Finding(LINE, FAIL, element, value, "label above its field")
                continue
            gap = max(0.0, p["ft"] - p["lb"])
            others = []
            if i > 0:
                q = group[i - 1]
                if _overlap(q["ft"], q["fb"], p["lt"], p["fb"]) <= 0:
                    others.append(p["lt"] - q["fb"])
            if i + 1 < len(group):
                q = group[i + 1]
                if _overlap(q["lt"], q["fb"], p["lt"], p["fb"]) <= 0:
                    others.append(q["lt"] - p["fb"])
            others = [g for g in others if g >= 0]
            if not others:
                continue
            between = min(others)
            result = judge(gap, between - TOL_PX, TOL_PX, higher_is_better=False)
            if result == PASS:
                continue
            count += 1
            yield Finding(LINE, FAIL if result == "fail" else NEAR, element,
                          f"label {number(gap)} px from its field, fields {number(between)} px apart",
                          "label gap under the gap between fields")
