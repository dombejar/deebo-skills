"""Line J17: A line of reading text is 45 to 75 characters.

A page check. Reads each block of reading text (layoutlib texts() with
reading true: running text of 80 characters or more, not a heading or a
button) that runs to 2 or more lines. Takes the width of its longest line
and the average width of one character in its own font (the canvas width of
its text divided by its length, plus any letter space). Characters per line
is the one divided by the other. Outside 45 to 75 is named: a fail, or near
within 3 characters of either end (42 to 45, 75 to 78).
On a phone, a text that runs the full width the screen gives it (its box is
90% or more of the viewport width) is not named for being under 45: 16 px text
cannot hold 45 characters on a 375 px phone, and line K1 needs 16 px. Over 75
is still named on a phone, a narrower column under 45 is named, and desk is
judged as set out above.
Leaves out: text of under 80 characters, text of one line, headings,
buttons, text that is hidden, text set in a vertical writing mode, and text
in a card that sits beside another card (a grid or a row of cards: a short
blurb, not a column of reading text). Words in inline parts (a link or a bold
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
  // Text in a card that sits beside another card (a grid or a row of cards)
  // is a short blurb, not a column of reading text.
  const inRow = el => {
    let up = el;
    for (let depth = 0; up && up.parentElement && depth < 5; depth++, up = up.parentElement) {
      const a = L.vbox(up);
      if (!a) continue;
      for (const k of up.parentElement.children) {
        if (k === up) continue;
        const b = L.vbox(k);
        if (b && a.t < b.b - 0.5 && b.t < a.b - 0.5 && (b.l >= a.r - 0.5 || a.l >= b.r - 0.5)) return true;
      }
    }
    return false;
  };
  const out = [];
  for (const el of document.querySelectorAll('body *')) {
    const own = L.ownText(el);
    if (!own) continue;
    const t = found.get(L.name(el) + '|' + own.slice(0, 200));
    if (!t) continue;
    const s = getComputedStyle(el);
    if (!s.writingMode.startsWith('horizontal') || inRow(el)) continue;
    const full = el.getBoundingClientRect().width >= 0.9 * document.documentElement.clientWidth;
    canvas.font = s.fontStyle + ' ' + s.fontWeight + ' ' + s.fontSize + ' ' + s.fontFamily;
    const avg = canvas.measureText(own).width / own.length + t.letter_px;
    out.push({name: t.element, width: t.box.r - t.box.l, avg, full, cpl: (t.box.r - t.box.l) / avg});
  }
  return out;
}"""


def measure(page, run):
    layoutlib.load(page)
    n = 0
    phone = run.app == "phone"
    for t in page.evaluate(READ):
        if phone and t["full"] and t["cpl"] < LOW:
            continue
        result = judge(t["cpl"], LOW, NEAR_BY) if t["cpl"] < LOW else judge(t["cpl"], HIGH, NEAR_BY, False)
        if result != "pass" and n < MAX_FINDINGS:
            n += 1
            yield Finding(LINE, result, {"page": run.label, "element": t["name"]},
                          f"{round(t['cpl'])} characters a line", LIMIT)
