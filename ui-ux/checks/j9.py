"""Line J9: A phone has one side margin on every screen. Body text sits 16 from the screen edge, 12 on a narrow phone.

A page check, on the phone size. Reads each block of body text: a p, li, dd,
blockquote or figcaption with words of its own, or a block div with 40
characters or more of its own words. It takes the block's left and right
edges and their distance from the screen edge (the page's width). For a list
item the edge is the list's (its marker and indent are not a margin). The
limit is 16 px, or 12 px on a narrow phone (under 360 px wide); the probe's
phone is 375 px wide, so 16 px. A block more than 1 px off on either side is
named. Also names the page when its body text uses more than one side margin
("2 side margins: 16, 24 px"), each margin a distance rounded to 1 px.
Leaves out: text inside a box that shows an edge (a card, which has its own
padding), text inside a nav, headings, buttons, hidden text, text set inline,
and text in a box placed absolute or fixed. The numbers come from Imp's rule
list, read once and not confirmed, so this line warns.
"""
from __future__ import annotations

import layoutlib
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "J9"
HOUSE = house_result(LINE)
NARROW = 360
SLACK = 1
MAX_FINDINGS = 30

READ = r"""() => {
  const L = window.__lay;
  const width = document.documentElement.clientWidth;
  const out = {width, blocks: []};
  const BLOCK = /^(P|LI|DD|BLOCKQUOTE|FIGCAPTION|DIV)$/;
  for (const el of document.querySelectorAll('body *')) {
    if (!BLOCK.test(el.tagName) || !L.shown(el)) continue;
    let own = '';
    for (const k of el.childNodes) if (k.nodeType === 3) own += k.textContent;
    own = own.replace(/\s+/g, ' ').trim();
    if (!own || (el.tagName === 'DIV' && own.length < 40)) continue;
    const s = getComputedStyle(el);
    if (s.display === 'inline' || s.display === 'contents') continue;
    let skip = false;
    for (let up = el; up && up !== document.body; up = up.parentElement) {
      const us = getComputedStyle(up);
      if (up !== el && L.hasEdge(up)) skip = true;
      if (up.tagName === 'NAV' || us.position === 'absolute' || us.position === 'fixed') skip = true;
    }
    if (skip) continue;
    const host = el.tagName === 'LI' ? (el.closest('ul, ol') || el) : el;
    const r = host.getBoundingClientRect();
    out.blocks.push({name: L.name(el), left: r.left, right: width - r.right});
  }
  return out;
}"""


def measure(page, run):
    layoutlib.load(page)
    got = page.evaluate(READ)
    want = 12 if got["width"] < NARROW else 16
    limit = f"{want} px from the screen edge"
    n = 0
    seen = set()
    for b in got["blocks"]:
        seen.update({round(b["left"]), round(b["right"])})
        if (abs(b["left"] - want) > SLACK or abs(b["right"] - want) > SLACK) and n < MAX_FINDINGS:
            n += 1
            yield Finding(LINE, FAIL, {"page": run.label, "element": b["name"]},
                          f"left {layoutlib.num(b['left'])} px, right {layoutlib.num(b['right'])} px", limit)
    # Margins within 1 px of each other are one margin.
    margins = []
    for v in sorted(seen):
        if not margins or v - margins[-1] > SLACK:
            margins.append(v)
    if len(margins) > 1:
        yield Finding(LINE, FAIL, {"page": run.label, "element": "body text"},
                      f"{len(margins)} side margins: {', '.join(str(m) for m in margins)} px", "one side margin")
