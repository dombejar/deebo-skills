"""Line J17: A line of reading text is 45 to 75 characters.

A page check. Reads each block of reading text (layoutlib texts() with
reading true: running text of 80 characters or more, not a heading or a
button) that runs to 2 or more lines. Takes the width of its longest line
and the average width of one character in its own font (the canvas width of
its text divided by its length, plus any letter space). Characters per line
is the one divided by the other. Outside 45 to 75 is named: a fail, or near
within 3 characters of either end (42 to 45, 75 to 78).
On a 375 px phone, 16 px text in a 343 px column gives about 40 to 47
characters, so a phone page can fall short here. That is a real finding on
that line: it is reported, not hidden.
Leaves out: text of under 80 characters, text of one line, headings,
buttons, and text that is hidden. Words in inline parts (a link or a bold
word inside a paragraph) are not counted in the average, only the words set
straight in the block.
"""
from __future__ import annotations

import layoutlib
from scanlib import house_result
from uiux_core import FAIL, Finding, judge

LINE = "J17"
HOUSE = house_result(LINE)
LOW, HIGH, NEAR_BY = 45, 75, 3
LIMIT = "45 to 75 characters a line"
MAX_FINDINGS = 30

READ = r"""() => {
  const L = window.__lay;
  const found = new Map();
  for (const t of L.texts()) {
    if (t.reading && t.lines >= 2) found.set(t.element + '|' + t.text, t);
  }
  const canvas = document.createElement('canvas').getContext('2d');
  const out = [];
  for (const el of document.querySelectorAll('body *')) {
    let own = '';
    for (const k of el.childNodes) if (k.nodeType === 3) own += k.textContent;
    own = own.replace(/\s+/g, ' ').trim();
    if (!own) continue;
    const t = found.get(L.name(el) + '|' + own.slice(0, 200));
    if (!t) continue;
    const s = getComputedStyle(el);
    canvas.font = s.fontStyle + ' ' + s.fontWeight + ' ' + s.fontSize + ' ' + s.fontFamily;
    const avg = canvas.measureText(own).width / own.length + t.letter_px;
    out.push({name: t.element, width: t.box.r - t.box.l, avg, cpl: (t.box.r - t.box.l) / avg});
  }
  return out;
}"""


def measure(page, run):
    layoutlib.load(page)
    n = 0
    for t in page.evaluate(READ):
        result = judge(t["cpl"], LOW, NEAR_BY) if t["cpl"] < LOW else judge(t["cpl"], HIGH, NEAR_BY, False)
        if result != "pass" and n < MAX_FINDINGS:
            n += 1
            yield Finding(LINE, result, {"page": run.label, "element": t["name"]},
                          f"{round(t['cpl'])} characters a line", LIMIT)
