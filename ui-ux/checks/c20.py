"""Line C20: Controls in one row have one height.

A page check. Reads each visible control: button, a part with role button,
input (not hidden, checkbox, radio or range), select, and a link whose class
holds btn or button. Two controls are in one row when they sit side by side in
the same parent row (the first parent that holds two or more controls), their
top-to-bottom spans overlap by at least half of the shorter one, and neither
holds the other. A row whose controls differ in height by more than 1 px is
named, with its tallest and its shortest. Left out: plain links in text, icons,
a control inside another control, controls in different parent rows (a header
button and a form button), and controls that overlap side to side (a button
laid over its field).
"""
from __future__ import annotations

from scanlib import house_result
from uiux_core import FAIL, Finding, number

LINE = "C20"
HOUSE = house_result(LINE)
LIMIT_PX = 1
MAX_FINDINGS = 30

CONTROLS = r"""() => {
  const skip = new Set(['hidden', 'checkbox', 'radio', 'range']);
  const all = [];
  for (const el of document.querySelectorAll('button, [role=button], input, select, a[class]')) {
    if (el.tagName === 'INPUT' && skip.has((el.type || 'text').toLowerCase())) continue;
    if (el.tagName === 'A' && !/btn|button/i.test(el.getAttribute('class') || '')) continue;
    let hidden = false;
    for (let e = el; e && e.nodeType === 1; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (cs.display === 'none' || cs.visibility === 'hidden') { hidden = true; break; }
    }
    if (hidden) continue;
    const r = el.getBoundingClientRect();
    if (r.width <= 1 || r.height <= 1) continue;
    all.push({el, r});
  }
  const set = new Set(all.map(c => c.el));
  const kept = all.filter(c => {
    for (let p = c.el.parentElement; p; p = p.parentElement) if (set.has(p)) return false;
    return true;
  });
  const keptSet = new Set(kept.map(c => c.el));
  const holds = (p) => [...p.querySelectorAll('*')].filter(e => keptSet.has(e)).length;
  const ids = new Map();
  const rowOf = (el) => {
    let p = el.parentElement;
    while (p && p !== document.body && holds(p) < 2) p = p.parentElement;
    if (!ids.has(p)) ids.set(p, ids.size);
    return ids.get(p);
  };
  return kept.map(c => {
    const el = c.el;
    let name = el.tagName.toLowerCase();
    if (el.id) name += '#' + el.id;
    else if (el.getAttribute('name')) name += '[name=' + el.getAttribute('name') + ']';
    else if (el.classList.length) name += '.' + [...el.classList].slice(0, 2).join('.');
    const typed = el.tagName === 'INPUT' && !/^(submit|button|reset)$/.test(el.type || '');
    const text = (el.getAttribute('aria-label') || el.innerText || el.value || '').trim().replace(/\s+/g, ' ').slice(0, 20);
    if (text && el.tagName !== 'SELECT' && !typed) name += ' "' + text + '"';
    return {name, row: rowOf(el), t: c.r.top + scrollY, b: c.r.bottom + scrollY, l: c.r.left, r: c.r.right, h: c.r.height};
  });
}"""


def measure(page, run):
    rows = {}
    for c in page.evaluate(CONTROLS):
        rows.setdefault(c["row"], []).append(c)
    count = 0
    for members in rows.values():
        parent = list(range(len(members)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        for i, a in enumerate(members):
            for j in range(i + 1, len(members)):
                b = members[j]
                side = a["l"] >= b["r"] - 0.5 or b["l"] >= a["r"] - 0.5
                overlap = min(a["b"], b["b"]) - max(a["t"], b["t"])
                if side and overlap >= min(a["h"], b["h"]) / 2:
                    parent[find(i)] = find(j)
        sets = {}
        for i, c in enumerate(members):
            sets.setdefault(find(i), []).append(c)
        for row in sets.values():
            if len(row) < 2:
                continue
            tall = max(row, key=lambda c: c["h"])
            short = min(row, key=lambda c: c["h"])
            if tall["h"] - short["h"] <= LIMIT_PX or count >= MAX_FINDINGS:
                continue
            count += 1
            yield Finding(LINE, FAIL, {"page": run.label, "element": tall["name"]},
                          f"heights {number(tall['h'])} and {number(short['h'])} px: {tall['name']} and {short['name']}",
                          "one height in a row, within 1 px")
