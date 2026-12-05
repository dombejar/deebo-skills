"""Line J16: A wide layout uses 12 columns and has a top width.

A page check, on the desk size (1440 px wide). Two reads.
Top width: the content box is main, or with no main, the widest block that
holds the page's text. The text blocks are the p, li, dd, blockquote,
figcaption and div blocks with 20 characters or more of words of their own.
The page has a top width when the content box is no wider than 90% of the
window, or when its text blocks are no wider than 90% of the window (a
narrow column inside a wide box). When both run past 90%, the content runs
edge to edge and the page is named, with its width.
Columns: a 12-column layout cannot be read from a page, since CSS has no
such thing as a grid of 12 unless the page writes one. So the check reads
each CSS grid with an explicit column count (a fixed number of tracks, from
repeat(n, ...) or a list) and takes its count. Counts of 12, 6, 4, 3, 2 and
1 are taken as fitting a 12-column grid; any other count (5, 7, 8, 9, 10, 11
or more than 12) is named. Layouts made with flex or floats, or with a grid
whose tracks are made by auto-fill or auto-fit, are left out: their column
count cannot be told. A grid in a style sheet the page cannot read is left out.
Leaves out: pages with no text blocks, hidden boxes.
"""
from __future__ import annotations

import layoutlib
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "J16"
HOUSE = house_result(LINE)
TOP = 0.9
FITS = {12, 6, 4, 3, 2, 1}
MAX_FINDINGS = 30

READ = r"""() => {
  const L = window.__lay;
  const win = document.documentElement.clientWidth;
  const out = {win, content: null, text: 0, grids: []};
  const BLOCK = /^(P|LI|DD|BLOCKQUOTE|FIGCAPTION|DIV)$/;
  for (const el of document.querySelectorAll('body *')) {
    if (!BLOCK.test(el.tagName) || !L.shown(el)) continue;
    let own = '';
    for (const k of el.childNodes) if (k.nodeType === 3) own += k.textContent;
    if (own.replace(/\s+/g, ' ').trim().length < 20) continue;
    const s = getComputedStyle(el);
    if (s.display === 'inline') continue;
    const r = el.getBoundingClientRect();
    out.text = Math.max(out.text, r.width);
    if (!out.biggest || r.width > out.biggest.width) out.biggest = {el, width: r.width};
  }
  const main = [...document.querySelectorAll('main')].find(m => L.shown(m));
  if (main) out.content = {name: L.name(main), width: main.getBoundingClientRect().width};
  else if (out.biggest) {
    let top = out.biggest.el;
    while (top.parentElement && top.parentElement !== document.body) top = top.parentElement;
    out.content = {name: L.name(top), width: top.getBoundingClientRect().width};
  }
  const auto = el => {
    try {
      for (const sheet of document.styleSheets) for (const rule of sheet.cssRules) {
        const g = rule.style && rule.style.gridTemplateColumns;
        if (g && rule.selectorText && el.matches(rule.selectorText) && /auto-fill|auto-fit/.test(g)) return true;
      }
      return /auto-fill|auto-fit/.test(el.style.gridTemplateColumns || '');
    } catch (e) { return true; }
  };
  for (const el of document.querySelectorAll('body *')) {
    if (!L.shown(el)) continue;
    const s = getComputedStyle(el);
    if (!s.display.includes('grid') || s.gridTemplateColumns === 'none') continue;
    if (auto(el)) continue;
    out.grids.push({name: L.name(el), count: s.gridTemplateColumns.split(/\s+/).filter(Boolean).length});
  }
  delete out.biggest;
  return out;
}"""


def measure(page, run):
    layoutlib.load(page)
    got = page.evaluate(READ)
    n = 0
    win, content = got["win"], got["content"]
    if content and got["text"] > 0 and content["width"] > TOP * win and got["text"] > TOP * win:
        n += 1
        yield Finding(LINE, FAIL, {"page": run.label, "element": content["name"]},
                      f"content {layoutlib.num(content['width'])} px wide in a {layoutlib.num(win)} px window",
                      "a top width: content no wider than 90% of the window")
    for g in got["grids"]:
        if g["count"] not in FITS and n < MAX_FINDINGS:
            n += 1
            yield Finding(LINE, FAIL, {"page": run.label, "element": g["name"]},
                          f"{g['count']} columns", "12 columns, or 6, 4, 3, 2 or 1")
