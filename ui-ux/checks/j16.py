"""Line J16: A wide layout uses 12 columns and has a top width.

A page check, on the desk size (1440 px wide). One read.
Top width: the content box is main, or with no main, the widest block that
holds the page's text. The text blocks are the p, li, dd, blockquote,
figcaption and div blocks with 20 characters or more of words of their own.
The page has a top width when the content box is no wider than 90% of the
window, or when its text blocks are no wider than 90% of the window (a
narrow column inside a wide box). When both run past 90%, the content runs
edge to edge and the page is named, with its width.
Columns: the 12 columns are not read. A page cannot show 12 columns: CSS has
no such thing unless the page writes a grid of 12, and a 7-column calendar or
a 5-column grid is ordinary. So no column count is judged.
Leaves out: pages with no text blocks, hidden boxes.
"""
from __future__ import annotations

import layoutlib
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "J16"
HOUSE = house_result(LINE)
TOP = 0.9

READ = r"""() => {
  const L = window.__lay;
  const win = document.documentElement.clientWidth;
  const out = {win, content: null, text: 0};
  const BLOCK = /^(P|LI|DD|BLOCKQUOTE|FIGCAPTION|DIV)$/;
  for (const el of document.querySelectorAll('body *')) {
    if (!BLOCK.test(el.tagName) || !L.shown(el)) continue;
    if (L.ownText(el).length < 20) continue;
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
  delete out.biggest;
  return out;
}"""


def measure(page, run):
    layoutlib.load(page)
    got = page.evaluate(READ)
    win, content = got["win"], got["content"]
    if content and got["text"] > 0 and content["width"] > TOP * win and got["text"] > TOP * win:
        yield Finding(LINE, FAIL, {"page": run.label, "element": content["name"]},
                      f"content {layoutlib.num(content['width'])} px wide in a {layoutlib.num(win)} px window",
                      "a top width: content no wider than 90% of the window")
