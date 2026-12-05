"""Line Q5: in a search-and-pick field, Down moves into the list, Enter takes the pick, Escape closes.

For each role="combobox": with the focus on it, Down must open its list and
move into it (aria-activedescendant names an option, or an option takes the
focus). Enter must then take that option and close the list. Down again and
Escape must close it. A submit that Enter starts is stopped before it leaves
the page, and any request but a GET is blocked. In a form whose own button
looks risky (Send, Pay, Delete), Enter is never pressed: it is "not measured".
So it is for a field outside a form that looks risky itself, and for an option
that looks risky. Writes are blocked for the whole check.
"""
from __future__ import annotations

from probe_kit import risk_of, risky_finding, risky_within, settle
from probelib import KEY_NAME, block_writes
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "Q5"
HOUSE = house_result(LINE)
LIMIT = "Down moves into the list, Enter takes the pick, Escape closes"

BOXES = r"""() => {
""" + KEY_NAME + r"""
  return [...document.querySelectorAll('[role=combobox]')].filter(uiuxShown).map((c, i) => {
    c.setAttribute('data-uiux-c', String(i + 1));
    const form = c.closest('form');  // one key per form, so two fields in one form find the same buttons
    if (form && !form.hasAttribute('data-uiux-c5f'))
      form.setAttribute('data-uiux-c5f', String(document.querySelectorAll('[data-uiux-c5f]').length + 1));
    return {key: String(i + 1), name: uiuxKeyName(c).split(' "')[0], form: form ? form.getAttribute('data-uiux-c5f') : ''};
  });
}"""

STATE = r"""(key) => {
  const box = document.querySelector('[data-uiux-c="' + key + '"]');
  const input = box.matches('input') ? box : box.querySelector('input');
  const listId = box.getAttribute('aria-controls') || box.getAttribute('aria-owns') || (input && input.getAttribute('aria-controls'));
  const list = listId ? document.getElementById(listId) : null;
  const shown = (el) => { if (!el) return false; const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const ad = (input || box).getAttribute('aria-activedescendant') || box.getAttribute('aria-activedescendant');
  const opt = ad ? document.getElementById(ad) : null;
  const a = document.activeElement;
  const inList = !!(a && a.getAttribute('role') === 'option');
  for (const el of document.querySelectorAll('[data-uiux-opt]')) el.removeAttribute('data-uiux-opt');
  const active = (opt && opt.getAttribute('role') === 'option') ? opt : (inList ? a : null);
  if (active) active.setAttribute('data-uiux-opt', '1');
  return {open: box.getAttribute('aria-expanded') === 'true' || shown(list),
          picked: (opt && opt.getAttribute('role') === 'option') ? (opt.innerText || '').trim() : (inList ? (a.innerText || '').trim() : ''),
          value: input ? input.value.trim() : (box.innerText || '').trim()};
}"""


def measure(page, run):
    # Enter in a field may submit its form: stop the submit, and block every write.
    block_writes(page)
    page.evaluate("() => addEventListener('submit', e => e.preventDefault(), true)")
    for c in page.evaluate(BOXES):
        part = {"page": run.label, "element": c["name"]}
        # Enter may press a button of the field's form, or act on the field itself: never one that sends, pays or deletes
        risky = (risky_within(page, f'[data-uiux-c5f="{c["form"]}"]') if c["form"]
                 else risk_of(page, f'[data-uiux-c="{c["key"]}"]'))
        if risky and risky["risky"]:
            yield risky_finding(LINE, run, risky)
            continue
        page.focus(f'[data-uiux-c="{c["key"]}"]')
        page.keyboard.press("ArrowDown")
        settle(page)
        s = page.evaluate(STATE, c["key"])
        if not s["open"] or not s["picked"]:
            yield Finding(LINE, FAIL, part, "Down does not move into the list", LIMIT)
            continue
        option = risk_of(page, "[data-uiux-opt]")
        if option and option["risky"]:  # an option named Delete never gets Enter
            yield risky_finding(LINE, run, option)
            page.keyboard.press("Escape")
            continue
        page.keyboard.press("Enter")
        settle(page)
        after = page.evaluate(STATE, c["key"])
        took = after["value"] and (s["picked"] in after["value"] or after["value"] in s["picked"])
        if after["open"] or not took:
            yield Finding(LINE, FAIL, part, "Enter does not take the pick", LIMIT)
        page.focus(f'[data-uiux-c="{c["key"]}"]')
        page.keyboard.press("ArrowDown")
        settle(page)
        page.keyboard.press("Escape")
        settle(page)
        if page.evaluate(STATE, c["key"])["open"]:
            yield Finding(LINE, FAIL, part, "Escape does not close the list", LIMIT)
