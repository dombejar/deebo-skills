"""Line J4: Things in one group sit closer than the groups do.

A page check. Reads each form field that has a label (a <label for>, or a
label around the field): the gap from the label's text to its own field,
and the gaps from that label-and-field group to the groups before and after
it. A label that sits as far from its field as the groups sit apart, or
farther, is named. Gaps are measured from one visible edge to the next
(line J12; see layoutlib). The groups before and after are taken in page
order, within the same form. Leaves out: groups other than form fields (a
heading and its text, cards in a list), checkboxes and radios (their words
sit beside them by design), fields with no label, and labels set only with
aria-label or placeholder.
"""
from __future__ import annotations

import layoutlib
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "J4"
HOUSE = house_result(LINE)
LIMIT = "a label closer to its field than the fields sit apart"

READ = r"""() => {
  const L = window.__lay;
  const out = [];
  for (const label of document.querySelectorAll('label')) {
    const field = label.control;
    if (!field || !L.shown(label) || !L.shown(field)) continue;
    // A checkbox or radio sits beside its words by design: not a label over a field.
    if (field.tagName === 'INPUT' && /^(checkbox|radio)$/i.test(field.type)) continue;
    const fb = L.vbox(field);
    // The label's own text: its text and parts, not the field inside it.
    let lb = null;
    for (const k of label.childNodes) {
      if (k === field || (k.nodeType === 1 && k.contains(field))) continue;
      if (k.nodeType === 3) lb = L.join(lb, L.textBox(k));
      else if (k.nodeType === 1) lb = L.join(lb, L.vbox(k));
    }
    if (!fb || !lb) continue;
    const box = field.form || field.closest('form, fieldset') || document.body;
    if (!window.__j4forms) window.__j4forms = new Map();
    if (!window.__j4forms.has(box)) window.__j4forms.set(box, window.__j4forms.size);
    out.push({label: L.name(label), field: L.name(field), lb, fb, form: window.__j4forms.get(box)});
  }
  return out;
}"""


def measure(page, run):
    layoutlib.load(page)
    groups = page.evaluate(READ)
    boxes = [layoutlib.gap(g["lb"], g["fb"]) for g in groups]
    whole = [{"l": min(g["lb"]["l"], g["fb"]["l"]), "t": min(g["lb"]["t"], g["fb"]["t"]),
              "r": max(g["lb"]["r"], g["fb"]["r"]), "b": max(g["lb"]["b"], g["fb"]["b"])} for g in groups]
    for i, g in enumerate(groups):
        apart = [layoutlib.gap(whole[i], whole[j]) for j in (i - 1, i + 1)
                 if 0 <= j < len(groups) and groups[j]["form"] == g["form"]]
        if not apart:
            continue
        inner, outer = boxes[i], min(apart)
        if inner >= outer:
            yield Finding(LINE, FAIL, {"page": run.label, "element": f"{g['label']} and {g['field']}"},
                          f"label {layoutlib.num(inner)} px from its field, fields {layoutlib.num(outer)} px apart",
                          LIMIT)
