"""Line Q3: in a dialog, Tab stays inside, Escape closes it, and focus returns to what opened it.
It opens with the focus on its first field.

Taps each button that is safe to tap (probe_kit's risky-control guard), each on
a fresh copy of the page. When a dialog shows that was not there before
(<dialog>, role="dialog" or "alertdialog", or aria-modal="true"), it checks:
the focus moved into it; Tab, pressed more times than it has parts, never
lands on a part outside it; Escape hides it; and the focus is back on the
button that opened it. The focus and Tab rules hold for a modal dialog
(an open modal <dialog>, aria-modal="true" or role="alertdialog"); a popover
that is not modal is judged on Escape and the focus going back only. Each
dialog is judged once. A dialog already open when the page loads is not
judged here.
"""
from __future__ import annotations

import time

from probe_kit import controls, fresh, risky_finding, settle, tap
from probelib import BUDGET_S, KEY_NAME, MAX_PARTS, block_writes
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "Q3"
HOUSE = house_result(LINE)
LIMIT = "Tab stays inside, Escape closes it, focus goes back"

DIALOGS = r"""() => {
""" + KEY_NAME + r"""
  const q = 'dialog, [role=dialog], [role=alertdialog], [aria-modal=true]';
  const all = [...document.querySelectorAll(q)];
  return all.filter(uiuxShown).map(el => {
    if (!el.hasAttribute('data-uiux-d')) el.setAttribute('data-uiux-d', String(document.querySelectorAll('[data-uiux-d]').length + 1));
    const name = uiuxKeyName(el).split(' "')[0];
    // which dialog it is: its name and its place among the dialogs, so two like dialogs stay apart after a reload
    return {key: el.getAttribute('data-uiux-d'), name, which: name + ' @' + all.indexOf(el),
            modal: el.matches('dialog:modal, [aria-modal=true], [role=alertdialog]')};
  });
}"""

WHERE = r"""(name) => {
  const box = document.querySelector('[data-uiux-d="' + name + '"]');
  const a = document.activeElement;
  const parts = box ? box.querySelectorAll('a[href], button, input, select, textarea, [tabindex]:not([tabindex="-1"])').length : 0;
  const onPage = a && a !== document.body && a !== document.documentElement;
  return {inside: !!(box && a && box.contains(a)), outside: !!(onPage && box && !box.contains(a)), parts,
          shown: !!box && box.isConnected && (() => { for (let up = box; up && up.nodeType === 1; up = up.parentElement) {
            const s = getComputedStyle(up); if (s.display === 'none' || s.visibility === 'hidden') return false; }
            const r = box.getBoundingClientRect(); return r.width > 0 && r.height > 0; })()};
}"""

IS_OPENER = r"""(i) => {
  const q = 'button, [role=button], input[type=button], input[type=submit]';
  const els = [...document.querySelectorAll(q)].filter(el => {
    const cs = getComputedStyle(el), r = el.getBoundingClientRect();
    return !el.disabled && cs.display !== 'none' && cs.visibility !== 'hidden' && r.width > 1 && r.height > 1;
  });
  return document.activeElement === els[i];
}"""


def _first_inside(page, name):
    page.evaluate("""(name) => { const box = document.querySelector('[data-uiux-d="' + name + '"]');
      const f = box && box.querySelector('a[href], button, input, select, textarea, [tabindex]:not([tabindex="-1"])');
      if (f) f.focus(); }""", name)


def _judge(page, run, i, opener, d):
    name = d["key"]
    part = {"page": run.label, "element": d["name"]}
    w = page.evaluate(WHERE, name)
    if d["modal"]:  # a popover that is not modal may let the focus go on
        if not w["inside"]:
            yield Finding(LINE, FAIL, part, "focus did not move into the dialog", LIMIT)
            _first_inside(page, name)
        for _ in range(w["parts"] + 2):
            page.keyboard.press("Tab")
            if page.evaluate(WHERE, name)["outside"]:
                yield Finding(LINE, FAIL, part, "Tab left the dialog", LIMIT)
                break
    _first_inside(page, name)
    page.keyboard.press("Escape")
    settle(page)
    if page.evaluate(WHERE, name)["shown"]:
        yield Finding(LINE, FAIL, part, "Escape did not close it", LIMIT)
    elif not page.evaluate(IS_OPENER, i):
        short = opener.split(' "')[0]
        yield Finding(LINE, FAIL, part, f"focus did not go back to {short}", LIMIT)


def measure(page, run):
    block_writes(page)  # a tap that opens a dialog may also write: stop every write
    settle(page)
    before = {d["which"] for d in page.evaluate(DIALOGS)}
    judged, start = set(), time.monotonic()
    for i, c in enumerate(controls(page)[:MAX_PARTS]):
        if time.monotonic() - start > BUDGET_S:
            break
        if c["risky"]:
            yield risky_finding(LINE, run, c)
            continue
        if i:
            fresh(page, run)
        if not tap(page, run, i):
            continue
        settle(page)
        opened = [d for d in page.evaluate(DIALOGS) if d["which"] not in before and d["which"] not in judged]
        if not opened:
            continue
        judged.add(opened[0]["which"])
        yield from _judge(page, run, i, c["name"], opened[0])
