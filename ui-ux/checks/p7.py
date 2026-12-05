"""Line P7: no alert when the app starts. No alert that only informs.

Opens the page again with an ear on the browser's own alert, confirm and
prompt boxes, then looks for a modal alert on the page itself
(role="alertdialog", an open modal <dialog>, or aria-modal="true") once the
page settles. Either is named. The alert's words are never copied, since they
may hold real data. An alert that only informs, later on, needs a tap the
probe does not guess, so it is not checked here.
"""
from __future__ import annotations

from probe_kit import settle
from probelib import KEY_NAME
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "P7"
HOUSE = house_result(LINE)
LIMIT = "no alert when the app starts"
VALUE = "an alert shows when the app starts"

MODAL = r"""() => {
""" + KEY_NAME + r"""
  const q = '[role=alertdialog], dialog[open], [aria-modal=true]';
  return [...document.querySelectorAll(q)]
    .filter(el => uiuxShown(el) && (el.tagName !== 'DIALOG' || el.matches(':modal') || el.getAttribute('role') === 'alertdialog'))
    .map(el => uiuxKeyName(el).split(' "')[0]);
}"""


def measure(page, run):
    boxes = []

    def heard(dialog):
        boxes.append(dialog.type)
        try:
            dialog.dismiss()
        except Exception:
            pass

    page.on("dialog", heard)
    page.reload(wait_until="load")
    settle(page)
    for kind in dict.fromkeys(boxes):
        if kind in ("alert", "confirm", "prompt"):
            yield Finding(LINE, FAIL, {"page": run.label, "element": f"window.{kind}"}, VALUE, LIMIT)
    for name in dict.fromkeys(page.evaluate(MODAL)):
        yield Finding(LINE, FAIL, {"page": run.label, "element": name}, VALUE, LIMIT)
