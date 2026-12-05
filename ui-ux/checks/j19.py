"""Line J19: A dialog's text is at most 80% of its width. Two buttons sit in the right half, a quarter of the width each, the main one on the right.

A page check, on the desk size. Reads each open dialog: dialog[open],
[role=dialog] and [role=alertdialog] that show.
Text: each block of words inside it (a heading or a paragraph, not a button).
The width of its longest line is set against the dialog's width, as the line
says. Over 80% is named. This is the line read as written: a paragraph that
wraps across the whole inside of a dialog with little padding is named, since
the line asks for text narrower than its box (a max width on the text, or
padding of 10% a side).
Buttons: when the last row of the dialog holds exactly 2 buttons with words
on them, each must start in the right half of the dialog (up to 5% of the width
short of the middle is allowed: two buttons of a quarter each leave no room
for the gap between them), each must be 20 to 30% of the dialog's width, and
the main one must be the right one. The main
one is the button marked type=submit, the one whose class holds "primary", or, when only
one has a filled background, that one. Each fault is named.
Leaves out: hidden dialogs, text in an svg or a canvas (a chart label or a
logo is part of a picture), buttons with no words (a close icon), a last row
with 1 button or 3 or more, and the main-button check when the page gives no
way to tell which button is main.
"""
from __future__ import annotations

import layoutlib
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "J19"
HOUSE = house_result(LINE)
TEXT_MAX = 0.8
WIDTH_MIN, WIDTH_MAX = 0.20, 0.30
HALF_SLACK = 0.05
MAX_FINDINGS = 30

READ = r"""() => {
  const L = window.__lay;
  const clear = L.clear;
  const out = [];
  for (const d of document.querySelectorAll('dialog[open], [role=dialog], [role=alertdialog]')) {
    if (!L.shown(d)) continue;
    const r = d.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) continue;
    const info = {name: L.name(d), width: r.width, left: r.left + scrollX, texts: [], buttons: []};
    const walk = document.createTreeWalker(d, NodeFilter.SHOW_ELEMENT);
    for (let el = walk.nextNode(); el; el = walk.nextNode()) {
      if (!L.shown(el)) continue;
      const tag = el.tagName.toUpperCase();
      const isButton = tag === 'BUTTON' || el.getAttribute('role') === 'button'
        || (tag === 'INPUT' && /^(button|submit|reset)$/.test(el.type));
      if (isButton) {
        const text = ((tag === 'INPUT' ? el.value : el.textContent) || '').trim();
        const b = el.getBoundingClientRect();
        if (!text || b.width <= 0) continue;
        const es = getComputedStyle(el);
        info.buttons.push({name: L.name(el), l: b.left + scrollX, w: b.width, t: b.top + scrollY, h: b.height,
          submit: el.getAttribute('type') === 'submit', primary: /primary/i.test(el.getAttribute('class') || ''),
          filled: !clear(es.backgroundColor)});
        continue;
      }
      if (el.closest('button, [role=button]')) continue;
      if (el.closest('svg, canvas')) continue;   // a chart label or a logo drawn in a picture
      let box = null;
      for (const k of el.childNodes) if (k.nodeType === 3) box = L.join(box, L.textBox(k));
      if (box) info.texts.push({name: L.name(el), width: box.r - box.l});
    }
    out.push(info);
  }
  return out;
}"""


def _pct(v: float) -> str:
    return f"{round(v * 100)}%"


def measure(page, run):
    layoutlib.load(page)
    n = 0

    def find(element, value, limit):
        nonlocal n
        if n >= MAX_FINDINGS:
            return None
        n += 1
        return Finding(LINE, FAIL, {"page": run.label, "element": element}, value, limit)

    for d in page.evaluate(READ):
        if d["width"] <= 0:
            continue
        for t in d["texts"]:
            if t["width"] > TEXT_MAX * d["width"] + 0.5:
                f = find(f"{t['name']} in {d['name']}", f"text {_pct(t['width'] / d['width'])} of the dialog's width",
                         "text at most 80% of the dialog's width")
                if f:
                    yield f
        btns = d["buttons"]
        if not btns:
            continue
        low = max(btns, key=lambda b: b["t"] + b["h"])
        row = [b for b in btns if min(b["t"] + b["h"], low["t"] + low["h"]) - max(b["t"], low["t"])
               > min(b["h"], low["h"]) / 2]
        if len(row) != 2:
            continue
        row.sort(key=lambda b: b["l"])
        for b in row:
            where = f"{b['name']} in {d['name']}"
            if b["l"] < d["left"] + d["width"] * (0.5 - HALF_SLACK) - 0.5:
                f = find(where, f"starts at {_pct((b['l'] - d['left']) / d['width'])} across the dialog",
                         "buttons in the right half")
                if f:
                    yield f
            share = b["w"] / d["width"]
            if share < WIDTH_MIN - 0.005 or share > WIDTH_MAX + 0.005:
                f = find(where, f"{_pct(share)} of the dialog's width", "a button 20 to 30% of the dialog's width")
                if f:
                    yield f
        left, right = row
        main = None
        for b in row:
            if b["submit"] or b["primary"]:
                main = b
        if main is None and left["filled"] != right["filled"]:
            main = left if left["filled"] else right
        if main is left and not (right["submit"] or right["primary"]):
            f = find(f"{left['name']} in {d['name']}", "the main button is on the left", "the main button on the right")
            if f:
                yield f
