"""Line A7: One sheet at a time. A sheet never opens a second sheet over itself.

A page check, at phone size. Taps each part a person taps (as the H4 and I3
checks do: buttons, summary, and parts that open something; links and submit
buttons are left out), those that say they open something (aria-haspopup,
aria-controls, aria-expanded, summary) first. When a tap opens a sheet, it
taps each part inside that sheet in turn: buttons, parts that open
something, rows with a click handler, menu items, options, and links to a
part of the same page. A tap inside a sheet that opens a new sheet while the first
still shows is named, with both sheets and the part tapped.

A sheet: a shown box that covers at least half the screen's width and a fifth
of its height, and is a dialog (dialog open, role dialog or alertdialog,
aria-modal) or is placed with position fixed. A box with no words and no
controls of its own, as a backdrop, is not a sheet. Boxes that already show
when the page opens (a fixed header, a bottom bar, a cookie banner) are left
out. The first sheet counts as still showing only while it shows words or
controls of its own outside the new one, so a sheet whose content is replaced
in place is not named.

It asks ticket 189's guard before each tap: a part that sends, pays or
deletes is not tapped, and is "not measured: risky control". Requests that
would change something are stopped (probelib.block_writes). It reads the
first 40 parts of a page and taps at most 12, 6 inside each sheet, and
stops after 40 seconds. A sheet opened only by a row with a click handler,
outside any sheet, is missed.
"""
from __future__ import annotations

import time

import probelib
from probe_kit import risky_finding
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "A7"
HOUSE = house_result(LINE)
LIMIT = "one sheet at a time"
MAX_INSIDE = 6
SCAN_PARTS = 40   # parts read on a page, before the openers are put first

# Marks each sheet now showing with data-uiux-sheet=<tag> and returns their names.
# tag "base" marks the boxes showing at load; they are never counted.
SHEETS = r"""(tag) => {
  const vw = innerWidth, vh = innerHeight;
  const shown = (el) => {
    for (let e = el; e && e.nodeType === 1; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) === 0) return false;
    }
    const r = el.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && r.bottom > 0 && r.top < vh && r.right > 0 && r.left < vw;
  };
  const CONTROL = 'button, a[href], input, select, textarea, [role=button], summary';
  const dialog = (el) => el.matches('dialog[open], [role=dialog], [role=alertdialog], [aria-modal=true]');
  const name = (el) => {
    let n = el.tagName.toLowerCase();
    if (el.id) return n + '#' + el.id;
    const cls = [...el.classList].slice(0, 2);
    return cls.length ? n + '.' + cls.join('.') : n;
  };
  const out = [];
  for (const el of document.querySelectorAll('body *')) {
    if (el.hasAttribute('data-uiux-base')) continue;
    const cs = getComputedStyle(el);
    if (!dialog(el) && cs.position !== 'fixed') continue;
    if (!shown(el)) continue;
    const r = el.getBoundingClientRect();
    if (Math.min(r.right, vw) - Math.max(r.left, 0) < vw * 0.5 || Math.min(r.bottom, vh) - Math.max(r.top, 0) < vh * 0.2) continue;
    if (!(el.innerText || '').trim() && !el.querySelector(CONTROL)) continue;   // a backdrop
    if (tag === 'base') { el.setAttribute('data-uiux-base', ''); continue; }
    if (!el.hasAttribute('data-uiux-sheet')) el.setAttribute('data-uiux-sheet', tag);
    out.push({name: name(el), tag: el.getAttribute('data-uiux-sheet')});
  }
  return out;
}"""

# Does a sheet marked `first` still show words or controls of its own, outside
# every sheet marked `second`?
STILL = r"""([first, second]) => {
  const news = [...document.querySelectorAll('[data-uiux-sheet="' + second + '"]')];
  const outside = (n) => !news.some(s => s.contains(n));
  const shown = (el) => {
    for (let e = el; e && e.nodeType === 1; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) === 0) return false;
    }
    const r = el.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && r.bottom > 0 && r.top < innerHeight;
  };
  for (const sheet of document.querySelectorAll('[data-uiux-sheet="' + first + '"]')) {
    if (news.some(s => s.contains(sheet))) continue;
    const walk = document.createTreeWalker(sheet, NodeFilter.SHOW_TEXT);
    for (let t = walk.nextNode(); t; t = walk.nextNode())
      if (t.textContent.trim() && outside(t) && shown(t.parentElement)) return true;
    for (const c of sheet.querySelectorAll('button, a[href], input, select, textarea, [role=button]'))
      if (outside(c) && shown(c)) return true;
  }
  return false;
}"""

# Marks the parts a person taps inside the sheets tagged `tag`, as data-uiux-in.
INSIDE = r"""([tag, max]) => {
  const q = 'button, [role=button], input[type=button], summary, [aria-expanded], [aria-haspopup], '
    + '[aria-controls], [onclick], [role=menuitem], [role=option], a[href^="#"]';
  const out = [];
  for (const sheet of document.querySelectorAll('[data-uiux-sheet="' + tag + '"]')) {
    for (const el of sheet.querySelectorAll(q)) {
      if (out.length >= max) return out;
      if (el.disabled || el.hasAttribute('data-uiux-in')) continue;
      const r = el.getBoundingClientRect();
      const cs = getComputedStyle(el);
      if (r.width <= 1 || r.height <= 1 || cs.display === 'none' || cs.visibility === 'hidden') continue;
      const submits = (el.tagName === 'BUTTON' && el.form && (el.getAttribute('type') || 'submit') === 'submit');
      if (submits) continue;
      el.setAttribute('data-uiux-in', String(out.length));
      out.push(String(out.length));
    }
  }
  return out;
}"""


# The keys of the marked parts that say they open something, in page order.
OPENERS = r"""() => [...document.querySelectorAll('[data-uiux-n]')]
  .filter(el => el.matches('[aria-haspopup], [aria-controls], [aria-expanded], summary'))
  .map(el => el.getAttribute('data-uiux-n'))"""


def _fresh(page, home: str) -> list[dict]:
    """Opens the page again; returns the parts to tap, those that say they
    open something first, at most probelib.MAX_PARTS."""
    page.goto(home, wait_until="load")
    probelib.settle(page)
    page.evaluate(SHEETS, "base")
    found = probelib.parts(page, SCAN_PARTS)
    first = set(page.evaluate(OPENERS))
    found.sort(key=lambda p: p["key"] not in first)
    return found[:probelib.MAX_PARTS]


def _open(page, run, key: str) -> list[dict]:
    """Taps one part; returns the sheets it opened, marked "a"."""
    if not probelib.touch(probelib.locate(page, key), run):
        return []
    return page.evaluate(SHEETS, "a")


def measure(page, run):
    probelib.block_writes(page)
    home = page.url
    began = time.monotonic()
    found = _fresh(page, home)
    for p in found:
        if p["submits"]:
            continue
        if time.monotonic() - began > probelib.BUDGET_S:
            return
        name, why = probelib.guard(probelib.locate(page, p["key"]))
        if why:
            yield risky_finding(LINE, run, {"name": name, "risky": why})
            continue
        first = _open(page, run, p["key"])
        if not first:
            _fresh(page, home)
            continue
        inside = page.evaluate(INSIDE, ["a", MAX_INSIDE])
        under = first[0]["name"]
        again = False   # the last tap inside changed the screen: open the sheet again
        for i in inside:
            if time.monotonic() - began > probelib.BUDGET_S:
                return
            if again:
                _fresh(page, home)
                if not _open(page, run, p["key"]):
                    break
                page.evaluate(INSIDE, ["a", MAX_INSIDE])
            loc = page.locator(f'[data-uiux-in="{i}"]').first
            if loc.count() == 0:
                again = True
                continue
            inner, why = probelib.guard(loc)
            if why:
                yield risky_finding(LINE, run, {"name": inner, "risky": why})
                again = False
                continue
            if not probelib.touch(loc, run):
                again = True
                continue
            if page.url.split("#")[0] != home.split("#")[0]:
                again = True
                continue
            second = [s for s in page.evaluate(SHEETS, "b") if s["tag"] == "b"]
            still = page.evaluate(STILL, ["a", "b"])
            if second and still:
                yield Finding(LINE, FAIL, {"page": run.label, "element": f"{second[0]['name']} over {under}"},
                              f"a second sheet opened over a sheet, by tapping {inner} in {under}", LIMIT)
                break
            again = bool(second) or not still
        _fresh(page, home)
