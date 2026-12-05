"""Line C10: A dropdown's label tells what is inside, and stays in view while it is open.

A page check. Reads each shown dropdown: a select, a part with role
combobox, and a button that opens a list (aria-haspopup listbox, menu or
true). Up to 8 a page. It names:
- a dropdown with no label that tells what is inside: no label at all, or
  only a word such as "Select", "Choose" or "Dropdown". A menu button
  labelled "Menu" or "More" opens commands, and is not named for its word. The label is
  its aria-labelledby or aria-label, its label element, or, for a button,
  its own words. A select's first option is not its label;
- for a dropdown the page draws itself (not a select, whose list the
  browser draws), a label that leaves the screen or is covered while the
  list is open. It taps the dropdown, then looks at the middle of the label:
  what shows there must be the label or the dropdown itself.

It asks ticket 189's guard before each tap, and stops requests that would
change something (probelib.block_writes).
"""
from __future__ import annotations

import re
import time

import probelib
from probe_kit import risky_finding
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "C10"
HOUSE = house_result(LINE)
MAX_DROPDOWNS = 8
LIMIT = "a label that tells what is inside, in view while the list is open"
# Words that say only "a dropdown is here". "Menu" and "More" are left out: a
# menu button opens commands, and its word tells that much.
EMPTY = re.compile(r"^(please )?(select|choose|pick)( (one|an? option|an? item))?$|^(dropdown|list)$", re.I)

DROPDOWNS = r"""(max) => {
  const q = 'select, [role=combobox], [aria-haspopup=listbox], [aria-haspopup=menu], [aria-haspopup=true]';
  const out = [];
  for (const el of document.querySelectorAll(q)) {
    if (out.length >= max) break;
    if (el.disabled) continue;
    const cs = getComputedStyle(el), r = el.getBoundingClientRect();
    if (cs.display === 'none' || cs.visibility === 'hidden' || r.width <= 1 || r.height <= 1) continue;
    // A combobox inside another dropdown part counts once.
    if (el.parentElement && el.parentElement.closest(q)) continue;
    const words = (e) => (e ? (e.innerText || e.textContent || '') : '').trim().replace(/\s+/g, ' ');
    let label = '', labelEl = null;
    const by = (el.getAttribute('aria-labelledby') || '').split(/\s+/).filter(Boolean).map(id => document.getElementById(id)).filter(Boolean);
    if (by.length) { label = by.map(words).join(' '); labelEl = by.find(e => !e.contains(el) && e !== el) || null; }
    if (!label && el.getAttribute('aria-label')) label = el.getAttribute('aria-label').trim();
    if (!label && el.labels && el.labels.length) { label = words(el.labels[0]); labelEl = el.labels[0].contains(el) ? null : el.labels[0]; }
    if (!label && el.tagName !== 'SELECT' && el.tagName !== 'INPUT') label = words(el);
    const k = String(out.length);
    el.setAttribute('data-uiux-drop', k);
    if (labelEl) labelEl.setAttribute('data-uiux-droplabel', k);
    let name = el.tagName.toLowerCase();
    if (el.id) name += '#' + el.id;
    else if (el.getAttribute('name')) name += '[name=' + el.getAttribute('name') + ']';
    else if (el.classList.length) name += '.' + [...el.classList].slice(0, 2).join('.');
    out.push({key: k, name, label: label.replace(/[\s.…:▾▼⌄-]+$/u, '').replace(/^[-\s]+/, ''),
              native: el.tagName === 'SELECT'});
  }
  return out;
}"""

# Is the label (or the dropdown, when it is its own label) still in view, and not covered?
SEEN = r"""(k) => {
  const drop = document.querySelector('[data-uiux-drop="' + k + '"]');
  const label = document.querySelector('[data-uiux-droplabel="' + k + '"]') || drop;
  if (!label) return 'gone';
  const cs = getComputedStyle(label);
  const r = label.getBoundingClientRect();
  if (cs.display === 'none' || cs.visibility === 'hidden' || r.width < 1 || r.height < 1) return 'hidden';
  const x = r.left + r.width / 2, y = r.top + r.height / 2;
  if (y < 0 || y > innerHeight || x < 0 || x > innerWidth) return 'out of view';
  const at = document.elementFromPoint(x, y);
  if (!at || label.contains(at) || at.contains(label) || (drop && (drop.contains(at)))) return '';
  const over = at.closest('[role=listbox], [role=menu], [role=dialog], ul, ol') || at;
  let n = over.tagName.toLowerCase();
  if (over.id) n += '#' + over.id;
  else if (over.getAttribute('role')) n += '[role=' + over.getAttribute('role') + ']';
  return 'covered by ' + n;
}"""


def measure(page, run):
    probelib.block_writes(page)
    home = page.url
    began = time.monotonic()
    drops = page.evaluate(DROPDOWNS, MAX_DROPDOWNS)
    for d in drops:
        part = {"page": run.label, "element": d["name"]}
        if not d["label"]:
            yield Finding(LINE, FAIL, part, "no label", LIMIT)
        elif EMPTY.match(d["label"]):
            yield Finding(LINE, FAIL, part, f'the label "{d["label"]}" does not tell what is inside', LIMIT)
    for d in drops:
        if d["native"]:
            continue
        if time.monotonic() - began > probelib.BUDGET_S:
            return
        loc = page.locator(f'[data-uiux-drop="{d["key"]}"]').first
        name, why = probelib.guard(loc)
        if why:
            yield risky_finding(LINE, run, {"name": name, "risky": why})
            continue
        if not probelib.touch(loc, run):
            continue
        if page.url.split("#")[0] == home.split("#")[0]:
            seen = page.evaluate(SEEN, d["key"])
            if seen:
                yield Finding(LINE, FAIL, {"page": run.label, "element": d["name"]},
                              f"its label is {seen} while the list is open", LIMIT)
        page.goto(home, wait_until="load")
        probelib.settle(page)
        page.evaluate(DROPDOWNS, MAX_DROPDOWNS)
