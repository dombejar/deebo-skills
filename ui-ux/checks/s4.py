"""Line S4: each row has a checkbox, and Select all is there. Picking a row shows the batch bar at the top.

For each table where some body row holds a checkbox (a table you pick rows
in): every body row must hold one, and the header must hold Select all (a
checkbox). Then the first row's checkbox is ticked: a bar with buttons must
show above the first row. That single-row actions turn off while it shows is
left to the eye.
"""
from __future__ import annotations

from probe_kit import risk_of, risky_finding, settle
from probelib import KEY_NAME
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "S4"
HOUSE = house_result(LINE)
LIMIT = "a checkbox on each row, Select all, and a batch bar at the top"

TABLES = r"""() => {
""" + KEY_NAME + r"""
  const BOX = 'input[type=checkbox], [role=checkbox]';
  for (const el of document.querySelectorAll('button, [role=button], [role=toolbar]'))
    if (uiuxShown(el)) el.setAttribute('data-uiux-was', '1');
  return [...document.querySelectorAll('table, [role=grid], [role=table]')].filter(uiuxShown).map((t, i) => {
    t.setAttribute('data-uiux-s', String(i + 1));
    const thRow = [...t.querySelectorAll('tr')].find(r => r.children.length && [...r.children].every(c => c.tagName === 'TH'));
    const head = t.querySelector('thead, [role=rowgroup]:first-child:has([role=columnheader])') || thRow;
    const rows = [...t.querySelectorAll('tbody > tr, [role=rowgroup] > [role=row]')].filter(r => !(head && (head === r || head.contains(r))));
    const ticks = rows.filter(r => r.querySelector(BOX)).length;
    return {key: String(i + 1), name: uiuxKeyName(t).split(' "')[0], rows: rows.length, ticks,
            all: !!(head && head.querySelector(BOX))};
  }).filter(t => t.ticks > 0);
}"""

TICK = r"""(key) => {
  const t = document.querySelector('[data-uiux-s="' + key + '"]');
  const row = [...t.querySelectorAll('tbody > tr, [role=rowgroup] > [role=row]')]
    .find(r => r.querySelector('input[type=checkbox], [role=checkbox]') && !r.querySelector('th, [role=columnheader]'));
  if (!row) return null;
  const box = row.querySelector('input[type=checkbox], [role=checkbox]');
  box.setAttribute('data-uiux-tick', '1');
  return row.getBoundingClientRect().top;
}"""

BAR = r"""(top) => {
""" + KEY_NAME + r"""
  return [...document.querySelectorAll('button, [role=button], [role=toolbar]')]
    .filter(el => !el.hasAttribute('data-uiux-was') && uiuxShown(el) && el.getBoundingClientRect().bottom <= top + 1).length;
}"""


def measure(page, run):
    page.route("**/*", lambda route: route.abort() if route.request.method != "GET" else route.continue_())
    for t in page.evaluate(TABLES):
        part = {"page": run.label, "element": t["name"]}
        if t["ticks"] < t["rows"]:
            yield Finding(LINE, FAIL, part, f"{t['rows'] - t['ticks']} of {t['rows']} rows have no checkbox", LIMIT)
        if not t["all"]:
            yield Finding(LINE, FAIL, part, "no Select all in the header", LIMIT)
        top = page.evaluate(TICK, t["key"])
        if top is None:  # every ticked row is a header row
            continue
        box = risk_of(page, '[data-uiux-tick="1"]')
        if box and box["risky"]:  # a row checkbox that says Delete is never ticked
            yield risky_finding(LINE, run, box)
            continue
        try:
            page.click('[data-uiux-tick="1"]', timeout=3000)
        except Exception:  # a checkbox drawn another way, or covered: the bar is not read
            page.evaluate("() => document.querySelector('[data-uiux-tick]').removeAttribute('data-uiux-tick')")
            continue
        settle(page)
        if not page.evaluate(BAR, top):
            yield Finding(LINE, FAIL, part, "picking a row shows no batch bar at the top", LIMIT)
        try:
            page.click('[data-uiux-tick="1"]', timeout=3000)
        except Exception:
            pass
        page.evaluate("() => document.querySelector('[data-uiux-tick]').removeAttribute('data-uiux-tick')")
        settle(page)
