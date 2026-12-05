"""Line B7: A window from 600 to 839 wide can use a side rail, with 3 to 7 sections.

A page check, at desk size. Sets the window to 720 x 900 and looks for a side
rail: a box on the left or right edge (within 2 px), at most 120 px wide, at
least 60% of the window tall, holding 2 or more links or buttons stacked down
the rail. If one shows, its items (its links and buttons, not counting one
inside another) are counted: fewer than 3 or more than 7 is named, such as
"side rail with 9 sections". No rail is no finding: a window "can use" one.
When several boxes nest, the smallest that still meets the size is the rail.
It leaves out a rail wider than 120 px (a full sidebar), a rail slid off the
screen, and a drawer. The window is put back to 1440 x 900 after.
"""
from __future__ import annotations

from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "B7"
HOUSE = house_result(LINE)
WIDTH, HEIGHT = 720, 900
BACK = {"width": 1440, "height": 900}

RAIL = r"""() => {
  const vh = innerHeight, vw = innerWidth;
  const vis = (el) => { const cs = getComputedStyle(el); const r = el.getBoundingClientRect();
    return cs.display !== 'none' && cs.visibility !== 'hidden' && r.width > 1 && r.height > 1; };
  const Q = 'a[href], button, [role=link], [role=button]';
  const items = (el) => [...el.querySelectorAll(Q)].filter(vis).filter(x => !x.parentElement.closest(Q) || !el.contains(x.parentElement.closest(Q)));
  const cands = [];
  for (const el of document.body.querySelectorAll('*')) {
    if (!vis(el)) continue;
    const r = el.getBoundingClientRect();
    if (r.width > 120 || r.height < 0.6 * vh) continue;
    if (!(Math.abs(r.left) <= 2 || Math.abs(r.right - vw) <= 2)) continue;
    if (r.right <= 0 || r.left >= vw) continue;
    const its = items(el);
    const rows = new Set(its.map(x => Math.round(x.getBoundingClientRect().top / 4)));
    if (its.length < 2 || rows.size < 2) continue;
    cands.push({el, n: its.length});
  }
  const rails = cands.filter(c => !cands.some(o => o !== c && c.el.contains(o.el)));
  return rails.map(c => {
    let n = c.el.tagName.toLowerCase();
    if (c.el.id) n += '#' + c.el.id; else if (c.el.classList.length) n += '.' + [...c.el.classList].slice(0, 2).join('.');
    return {name: n, n: c.n};
  });
}"""


def measure(page, run):
    try:
        page.set_viewport_size({"width": WIDTH, "height": HEIGHT})
        page.wait_for_timeout(250)
        rails = page.evaluate(RAIL)
    finally:
        page.set_viewport_size(BACK)
    for r in rails[:30]:
        if r["n"] < 3 or r["n"] > 7:
            yield Finding(LINE, FAIL, {"page": run.label, "element": r["name"]},
                          f"side rail with {r['n']} sections", "3 to 7 sections")
