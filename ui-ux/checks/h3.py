"""Line H3: Input text is 16 or more on a phone, or the iPhone zooms.

A page check, at phone size. Reads the text size of each visible field a
person types in: text-like inputs, textareas, selects and editable parts.
Checkboxes, radios, buttons, ranges, colors and files hold no typed text, so
they are left out.
"""
from __future__ import annotations

from scanlib import house_result
from uiux_core import PASS, Finding, judge, number

LINE = "H3"
HOUSE = house_result(LINE)
LIMIT_PX = 16

FIELDS = r"""() => {
  const skip = new Set(['hidden', 'checkbox', 'radio', 'button', 'submit', 'reset', 'image', 'range', 'color', 'file']);
  const out = [];
  for (const el of document.querySelectorAll('input, textarea, select, [contenteditable=""], [contenteditable=true]')) {
    if (el.tagName === 'INPUT' && skip.has((el.type || 'text').toLowerCase())) continue;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    const r = el.getBoundingClientRect();
    if (r.width <= 1 || r.height <= 1) continue;
    let name = el.tagName.toLowerCase();
    if (el.id) name += '#' + el.id;
    else if (el.name) name += '[name=' + el.name + ']';
    else if (el.classList.length) name += '.' + [...el.classList].slice(0, 2).join('.');
    out.push({name, size: parseFloat(cs.fontSize)});
  }
  return out;
}"""


def measure(page, run):
    for f in page.evaluate(FIELDS):
        result = judge(f["size"], LIMIT_PX, 0)
        if result != PASS:
            yield Finding(LINE, result, {"page": run.label, "element": f["name"]},
                          f"{number(f['size'])} px text", f"{LIMIT_PX} px")
