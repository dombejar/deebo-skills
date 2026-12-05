"""Line P9: a notice can be closed, and its news can be found again. A short one shows for 4 to 10 s, one at a time.

Taps each button that is safe to tap (probe_kit's guard), each on a fresh copy
of the page, and looks for a notice that was not there before: role="status",
"alert" or "log", aria-live, or a toast, snackbar or notice class, with words.
The first notice found is judged: it must hold a close button; it must not go
in under 4 s; and the same tap again must not show a second notice beside it.
Whether its news can be found again needs a reading of the app, so it is left
to the eye.
"""
from __future__ import annotations

import time

from probe_kit import controls, fresh, risky_finding, settle, tap
from probelib import BUDGET_S, KEY_NAME, MAX_PARTS
from scanlib import house_result
from uiux_core import FAIL, Finding, number

LINE = "P9"
HOUSE = house_result(LINE)
LIMIT = "a close button, 4 to 10 s, one at a time"
SHORTEST_S = 4

NOTICES = r"""(mark) => {
""" + KEY_NAME + r"""
  const q = '[role=status], [role=alert], [role=log], [aria-live], [class*=toast], [class*=snackbar], [class*=notice]';
  const out = [];
  for (const el of document.querySelectorAll(q)) {
    if (!uiuxShown(el) || !(el.innerText || '').trim()) continue;
    if (el.parentElement && el.parentElement.closest(q) && out.includes(el.parentElement.closest(q))) continue;
    if (mark) el.setAttribute('data-uiux-old', '1');
    out.push(el);
  }
  return out.filter(el => !el.hasAttribute('data-uiux-old')).map(el => ({
    name: uiuxKeyName(el).split(' "')[0], close: !!el.querySelector('button, [role=button]')}));
}"""


def _gone_after(page, name, most_s):
    start = time.monotonic()
    while time.monotonic() - start < most_s:
        if not any(n["name"] == name for n in page.evaluate(NOTICES, False)):
            return time.monotonic() - start
        page.wait_for_timeout(100)
    return None


def measure(page, run):
    start = time.monotonic()
    for i, c in enumerate(controls(page)[:MAX_PARTS]):
        if time.monotonic() - start > BUDGET_S:
            break
        if c["risky"]:
            yield risky_finding(LINE, run, c)
            continue
        if i:
            fresh(page, run)
        page.evaluate(NOTICES, True)
        if not tap(page, run, i):
            continue
        page.wait_for_timeout(300)
        found = page.evaluate(NOTICES, False)
        if not found:
            continue
        n = found[0]
        part = {"page": run.label, "element": n["name"]}
        if not n["close"]:
            yield Finding(LINE, FAIL, part, "the notice has no close button", LIMIT)
        tap(page, run, i)
        page.wait_for_timeout(300)
        if len(page.evaluate(NOTICES, False)) > 1:
            yield Finding(LINE, FAIL, part, "a second notice shows beside the first", LIMIT)
        fresh(page, run)
        page.evaluate(NOTICES, True)
        tap(page, run, i)
        page.wait_for_timeout(100)
        gone = _gone_after(page, n["name"], SHORTEST_S)
        if gone is not None:
            yield Finding(LINE, FAIL, part, f"the notice goes after {number(round(gone + 0.1, 1))} s", LIMIT)
        return
