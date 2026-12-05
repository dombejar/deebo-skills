"""Line B3: The bottom bar stays in view on every screen, except under a sheet.

A page check, at phone size. Finds the bottom bar by where it sits at load:
a box whose bottom edge is within 2 px of the bottom of the window, at least
80% of the window's width, at most 120 px tall, holding 2 or more links or
buttons. Then scrolls the page halfway and to the end and reads the box
again. The bar is named ("the bottom bar leaves view on scroll") when it is
hidden or no longer sits at the bottom edge, so a bar that slides away or
scrolls up with the page is named even if a piece of it still shows. It
leaves out a page too short to scroll, a page with no bar at load, a bar
covered by an open dialog or sheet, and a page that scrolls inside a box
instead of the window. A bar the page rebuilds on scroll is found again by its box.
"""
from __future__ import annotations

from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "B3"
HOUSE = house_result(LINE)

BAR = r"""async () => {
  const vh = innerHeight, vw = innerWidth;
  const vis = (el) => { const cs = getComputedStyle(el); const r = el.getBoundingClientRect();
    return cs.display !== 'none' && cs.visibility !== 'hidden' && r.width > 1 && r.height > 1; };
  const parts = (el) => [...el.querySelectorAll('a[href], button, [role=link], [role=button]')].filter(vis);
  const wait = (ms) => new Promise(r => setTimeout(r, ms));
  const html = document.documentElement;
  const room = Math.max(html.scrollHeight, document.body.scrollHeight) - vh;
  window.scrollTo({top: 0, behavior: 'instant'});
  await wait(100);
  if (room <= 2) return {room, bars: []};
  const findBars = () => {
    const cands = [];
    for (const el of document.body.querySelectorAll('*')) {
      if (!vis(el)) continue;
      const r = el.getBoundingClientRect();
      if (Math.abs(r.bottom - vh) > 2 || r.width < 0.8 * vw || r.height > 120) continue;
      if (parts(el).length < 2) continue;
      cands.push(el);
    }
    // The outermost box of a nest is the bar.
    return cands.filter(el => !cands.some(o => o !== el && o.contains(el)));
  };
  const bars = findBars();
  const out = [];
  for (const el of bars) {
    const r = el.getBoundingClientRect();
    const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    if (top && !el.contains(top) && !top.contains(el) && top.closest('[role=dialog], [role=alertdialog], [aria-modal=true], dialog')) continue;
    let n = el.tagName.toLowerCase();
    if (el.id) n += '#' + el.id; else if (el.classList.length) n += '.' + [...el.classList].slice(0, 2).join('.');
    el.setAttribute('data-uiux-bar', String(out.length));
    out.push({name: n, key: out.length});
  }
  const gone = [];
  for (const [label, y] of [['halfway', room / 2], ['the end', room]]) {
    window.scrollTo({top: y, behavior: 'instant'});
    await wait(250);
    for (const b of out) {
      if (gone.includes(b.key)) continue;
      let el = document.querySelector('[data-uiux-bar="' + b.key + '"]');
      if (!el || !el.isConnected) {            // rebuilt by the page: find the bar again by its box
        el = findBars()[0] || null;
        if (el) el.setAttribute('data-uiux-bar', String(b.key));
      }
      if (!el) { gone.push(b.key); continue; }
      const r = el.getBoundingClientRect();
      if (!vis(el) || Math.abs(r.bottom - vh) > 2) gone.push(b.key);
      else el.setAttribute('data-uiux-bar', String(b.key));
    }
  }
  window.scrollTo({top: 0, behavior: 'instant'});
  return {room, bars: out.filter(b => gone.includes(b.key)).map(b => b.name)};
}"""


def measure(page, run):
    got = page.evaluate(BAR)
    for name in got["bars"][:30]:
        yield Finding(LINE, FAIL, {"page": run.label, "element": name},
                      "the bottom bar leaves view on scroll", "stays in view")
