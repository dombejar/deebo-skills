"""Line B9: Back returns to the screen the person came from, at the same scroll place.

A page check. Follows up to 3 links that lead to another screen of the same
app (the lowest on the page first, so there is a scroll place to keep), then
goes back. Before each, it scrolls the link to the middle of the screen at
once (not smoothly), and reads the scroll place only once it stops moving. It
names a back that lands on another screen, or on the same screen more than
8 px from where the person was.

A link is followed when it is shown, goes to the same site, and opens in the
same tab: links to a part of the same page (#...), to another site, to a
download, a mail or a phone number are left out. A link that leaves the
page as it was (a script stops it) is left out too.

It asks ticket 189's guard before each link: a link that signs out, pays or
deletes is not followed, and is "not measured: risky control". Requests
that would change something are stopped (probelib.block_writes).
"""
from __future__ import annotations

import time

import probelib
from probe_kit import risky_finding
from scanlib import house_result
from uiux_core import FAIL, Finding, number

LINE = "B9"
HOUSE = house_result(LINE)
MAX_LINKS = 3
SLACK_PX = 8
LIMIT = f"the same screen, within {SLACK_PX} px of the same scroll place"
WAIT_MS = 400   # the browser puts the scroll place back after the page loads

# Marks the links to follow with data-uiux-link, lowest first.
LINKS = r"""(max) => {
  const out = [];
  for (const a of document.querySelectorAll('a[href]')) {
    const cs = getComputedStyle(a);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    const r = a.getBoundingClientRect();
    if (r.width <= 1 || r.height <= 1) continue;
    if (a.target && a.target !== '_self') continue;
    if (a.hasAttribute('download')) continue;
    let u;
    try { u = new URL(a.href, location.href); } catch (e) { continue; }
    if (u.protocol !== location.protocol || u.origin !== location.origin) continue;
    if (u.href.split('#')[0] === location.href.split('#')[0]) continue;   // the same screen
    out.push({a, y: r.top + scrollY});
  }
  out.sort((p, q) => q.y - p.y);
  return out.slice(0, max).map((p, i) => { p.a.setAttribute('data-uiux-link', String(i)); return String(i); });
}"""


STILL_JS = r"""async () => {
  // Waits until the scroll place stops moving (a smooth scroll, or the browser putting it back).
  let last = -1;
  for (let i = 0; i < 30; i++) {
    if (scrollY === last) return scrollY;
    last = scrollY;
    await new Promise(r => setTimeout(r, 100));
  }
  return scrollY;
}"""


def _fresh(page, home: str) -> None:
    page.goto(home, wait_until="load")
    probelib.settle(page)


def measure(page, run):
    probelib.block_writes(page)
    home = page.url
    began = time.monotonic()
    for i in page.evaluate(LINKS, MAX_LINKS):
        if time.monotonic() - began > probelib.BUDGET_S:
            return
        if i != "0":
            _fresh(page, home)
            page.evaluate(LINKS, MAX_LINKS)
        loc = page.locator(f'[data-uiux-link="{i}"]').first
        if loc.count() == 0:
            continue
        name, why = probelib.guard(loc)
        if why:
            yield risky_finding(LINE, run, {"name": name, "risky": why})
            continue
        loc.evaluate("(a) => a.scrollIntoView({block: 'center', behavior: 'instant'})")
        probelib.settle(page)
        where, was = page.url, page.evaluate(STILL_JS)
        if not probelib.touch(loc, run):
            continue
        try:
            page.wait_for_load_state("load")
        except Exception:
            pass
        if page.url.split("#")[0] == where.split("#")[0]:
            continue   # the link did not go anywhere
        went = page.url
        try:
            page.go_back(wait_until="load")
        except Exception:
            pass
        probelib.settle(page)
        page.wait_for_timeout(WAIT_MS)
        back, now = page.url, page.evaluate(STILL_JS)
        part = {"page": run.label, "element": name}
        if back.split("#")[0] != where.split("#")[0]:
            yield Finding(LINE, FAIL, part, f"back from {went} went to {back}", LIMIT)
        elif abs(now - was) > SLACK_PX:
            yield Finding(LINE, FAIL, part, f"back at scroll {number(now)} px, was {number(was)} px", LIMIT)
