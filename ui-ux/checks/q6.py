"""Line Q6: in a tab set, the arrows move between tabs. Tab leaves the set.

For each role="tablist" with two tabs or more: the focus goes to its chosen
tab (aria-selected="true", or the first). ArrowRight (ArrowDown in a set with
aria-orientation="vertical") must move the focus to another tab of the set. Then Tab must leave the set, not land on another tab.
"""
from __future__ import annotations

from probelib import KEY_NAME, block_writes
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "Q6"
HOUSE = house_result(LINE)
LIMIT = "the arrows move between tabs; Tab leaves the set"

SETS = r"""() => {
""" + KEY_NAME + r"""
  return [...document.querySelectorAll('[role=tablist]')].filter(uiuxShown).map((t, i) => {
    t.setAttribute('data-uiux-t', String(i + 1));
    return {key: String(i + 1), name: uiuxKeyName(t).split(' "')[0], tabs: t.querySelectorAll('[role=tab]').length,
            down: t.getAttribute('aria-orientation') === 'vertical'};
  }).filter(t => t.tabs > 1);
}"""

ON = r"""(key) => {
  const set = document.querySelector('[data-uiux-t="' + key + '"]');
  const tabs = [...set.querySelectorAll('[role=tab]')];
  return tabs.indexOf(document.activeElement);
}"""

START = r"""(key) => {
  const set = document.querySelector('[data-uiux-t="' + key + '"]');
  const t = set.querySelector('[role=tab][aria-selected=true]') || set.querySelector('[role=tab]');
  t.focus();
}"""


def measure(page, run):
    block_writes(page)  # a key may act, as Enter or F2 on a cell: stop every write
    for s in page.evaluate(SETS):
        part = {"page": run.label, "element": s["name"]}
        page.evaluate(START, s["key"])
        first = page.evaluate(ON, s["key"])
        page.keyboard.press("ArrowDown" if s["down"] else "ArrowRight")
        moved = page.evaluate(ON, s["key"])
        if moved < 0 or moved == first:
            yield Finding(LINE, FAIL, part, "the arrows do not move between tabs", LIMIT)
            page.evaluate(START, s["key"])
        page.keyboard.press("Tab")
        if page.evaluate(ON, s["key"]) >= 0:
            yield Finding(LINE, FAIL, part, "Tab moves to the next tab, not out of the set", LIMIT)
