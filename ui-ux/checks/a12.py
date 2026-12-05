"""Line A12: Fewer choices. At most 4 choices in view at one step, and 4 items in a group.

A page check. Reads the choices a person picks one of: radio buttons (one
group by name, or role=radio inside a role=radiogroup), the visible role=option
items of an open listbox, and a segmented control (buttons that share one row
inside a role=group that carry aria-pressed, aria-checked, aria-selected or
role=radio, or buttons with aria-pressed that share a parent; a set with more than
one pressed is toggles, not one choice, and is left out). A group of more than 4 is named, such as "6 choices in one group".
The choices in view in the first screen (the window at load, no scrolling)
are also added up across groups: more than 4 in two or more groups is named
once, such as "7 choices in view" (one group alone is named by its own finding).
It leaves out tabs (role=tab is navigation, not a choice), a role=toolbar (its
buttons are commands), buttons with no pressed or selected state, buttons that
are only numbers (page numbers), groups inside a nav, the options of a
select (hidden until it is opened), checkboxes (each is its own yes or no),
closed menus and listboxes, and links in a nav. A radio hidden behind its
styled label is read by its label.
"""
from __future__ import annotations

from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "A12"
HOUSE = house_result(LINE)
LIMIT = 4

CHOICES = r"""() => {
  const vh = innerHeight;
  const shown = (el) => {
    const cs = getComputedStyle(el);
    return cs.display !== 'none' && cs.visibility !== 'hidden' && !el.closest('[hidden], [aria-hidden=true]');
  };
  const boxOf = (el) => {
    let r = el.getBoundingClientRect();
    if (r.width <= 1 || r.height <= 1) {            // a styled radio: read its label
      const lab = el.labels && el.labels[0];
      if (lab) r = lab.getBoundingClientRect();
    }
    return r;
  };
  const visible = (el) => { if (!shown(el)) return false; const r = boxOf(el); return r.width > 1 && r.height > 1; };
  const name = (el) => {
    let n = el.tagName.toLowerCase();
    if (el.id) n += '#' + el.id;
    else if (el.classList.length) n += '.' + [...el.classList].slice(0, 2).join('.');
    return n;
  };
  const inView = (el) => { const r = boxOf(el); return r.bottom > 0 && r.top < vh && r.right > 0 && r.left < innerWidth; };
  const groups = [];
  const add = (label, members) => {
    if (members.length < 2) return;
    groups.push({label, size: members.length, inView: members.filter(inView).length});
  };
  // Radio buttons, by name (and form), or role=radio in a radiogroup.
  const byName = new Map();
  for (const el of document.querySelectorAll('input[type=radio]')) {
    if (!visible(el)) continue;
    const key = (el.form ? [...document.forms].indexOf(el.form) : -1) + '|' + (el.name || ('#' + byName.size));
    if (!byName.has(key)) byName.set(key, []);
    byName.get(key).push(el);
  }
  for (const [key, els] of byName) add('radio group' + (els[0].name ? ' "' + els[0].name + '"' : ''), els);
  const used = new Set();
  for (const g of document.querySelectorAll('[role=radiogroup]')) {
    if (!shown(g)) continue;
    const els = [...g.querySelectorAll('[role=radio]')].filter(visible);
    els.forEach(e => used.add(e));
    add('radiogroup ' + name(g), els);
  }
  // Items of an open (visible) listbox.
  for (const g of document.querySelectorAll('[role=listbox]')) {
    if (!shown(g)) continue;
    const r = g.getBoundingClientRect();
    if (r.width <= 1 || r.height <= 1) continue;
    add('listbox ' + name(g), [...g.querySelectorAll('[role=option]')].filter(visible));
  }
  // A segmented control: buttons on one row in a group or toolbar, or aria-pressed buttons with one parent.
  const BTN = 'button, [role=button]';
  const rowOf = (els) => {
    const rows = [];
    for (const el of els) {
      const r = el.getBoundingClientRect(), mid = (r.top + r.bottom) / 2;
      const row = rows.find(x => Math.abs(x.mid - mid) < r.height / 2);
      if (row) row.els.push(el); else rows.push({mid, els: [el]});
    }
    rows.sort((a, b) => b.els.length - a.els.length);
    return rows.length ? rows[0].els : [];
  };
  const STATE = (e) => e.hasAttribute('aria-pressed') || e.hasAttribute('aria-checked')
    || e.hasAttribute('aria-selected') || e.getAttribute('role') === 'radio';
  const numeric = (e) => /^\s*\d+\s*$/.test(e.innerText || e.getAttribute('aria-label') || '');
  const seen = new Set();
  for (const g of document.querySelectorAll('[role=group]')) {
    if (!shown(g) || g.closest('nav, [role=navigation]')) continue;
    const els = rowOf([...g.querySelectorAll(BTN)].filter(e => visible(e) && !e.closest('[role=tab]') && STATE(e) && !numeric(e)));
    if (els.filter(e => e.getAttribute('aria-pressed') === 'true').length > 1) continue;   // toggles, not a choice set
    if (els.length < 2) continue;
    els.forEach(e => seen.add(e));
    add('segmented control ' + name(g), els);
  }
  const byParent = new Map();
  for (const el of document.querySelectorAll('[aria-pressed]')) {
    if (seen.has(el) || !el.matches(BTN) || !visible(el) || numeric(el) || el.closest('nav, [role=navigation]')) continue;
    const p = el.parentElement;
    if (!byParent.has(p)) byParent.set(p, []);
    byParent.get(p).push(el);
  }
  for (const [p, els] of byParent) {
    // Toggles a person may turn on together (more than one pressed) are not a choice set.
    if (els.filter(e => e.getAttribute('aria-pressed') === 'true').length > 1) continue;
    add('segmented control ' + name(p), rowOf(els));
  }
  return groups;
}"""


def measure(page, run):
    groups = page.evaluate(CHOICES)
    seen = 0
    in_view = 0
    for g in groups[:30]:
        in_view += g["inView"]
        seen += 1 if g["inView"] else 0
        if g["size"] > LIMIT:
            yield Finding(LINE, FAIL, {"page": run.label, "element": g["label"]},
                          f"{g['size']} choices in one group", f"{LIMIT} choices in a group")
    if in_view > LIMIT and seen >= 2:
        yield Finding(LINE, FAIL, {"page": run.label, "element": "the first screen"},
                      f"{in_view} choices in view", f"{LIMIT} choices in view")
