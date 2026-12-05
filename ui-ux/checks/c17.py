"""Line C17: Check a field when the person is done with it. Never while they type.

A page check. Types the start of an answer into each text field (up to 8 a
page), a key at a time, and waits a moment with the field still in focus. A
field that shows an error while the person is still in it is named, with
what showed: the field set aria-invalid, an error text came up, or the
field's border or outline turned red. An error text is in a part marked as
an error (role alert, or a class or id that says error or invalid) that the
field names with aria-describedby or aria-errormessage, or that sits near
it. A live counter or a search status that changes as the person types is
not an error.

The start of an answer is "ab" for an email or a web address, "12" for a
phone number, "1" for a number and "a" for other text: each is too short to
be a full answer, so a field that checks as the person types shows its error.
Fields: input of type text, email, tel, url, number, password or search,
and textarea, shown and not read-only. Typing taps nothing, so it needs no
guard; requests that would change something are stopped all the same
(probelib.block_writes). A field that checks only after a pause longer than
the wait (WAIT_MS) is not seen.
"""
from __future__ import annotations

import probelib
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "C17"
HOUSE = house_result(LINE)
MAX_FIELDS = 8
WAIT_MS = 700    # past the usual pause a page waits before it checks
KEY_MS = 80      # time between keys, as a person types
LIMIT = "checked when the person leaves the field"
START = {"email": "ab", "url": "ab", "tel": "12", "number": "1"}

FIELDS = r"""(max) => {
  const types = ['text', 'email', 'tel', 'url', 'number', 'password', 'search'];
  const out = [];
  for (const el of document.querySelectorAll('input, textarea')) {
    if (out.length >= max) break;
    const type = el.tagName === 'TEXTAREA' ? 'textarea' : (el.getAttribute('type') || 'text').toLowerCase();
    if (el.tagName === 'INPUT' && !types.includes(type)) continue;
    if (el.disabled || el.readOnly) continue;
    const cs = getComputedStyle(el);
    const r = el.getBoundingClientRect();
    if (cs.display === 'none' || cs.visibility === 'hidden' || r.width <= 1 || r.height <= 1) continue;
    el.setAttribute('data-uiux-field', String(out.length));
    let name = el.tagName.toLowerCase();
    if (el.id) name += '#' + el.id;
    else if (el.name) name += '[name=' + el.name + ']';
    out.push({key: String(out.length), name, type});
  }
  return out;
}"""

# What the field shows now: aria-invalid, the error texts near it, and whether its edge is red.
LOOK = r"""(key) => {
  const el = document.querySelector('[data-uiux-field="' + key + '"]');
  if (!el) return null;
  const shown = (e) => {
    for (let u = e; u && u.nodeType === 1; u = u.parentElement) {
      const cs = getComputedStyle(u);
      if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) === 0) return false;
    }
    const r = e.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  };
  const texts = new Set();
  // Only a part marked as an error counts: role alert, or a class or id that says
  // error or invalid. A live counter ("1 / 200") or a search status is not an error.
  const isError = (e) => e.matches('[role=alert]') || /error|invalid/i.test((e.getAttribute('class') || '') + ' ' + e.id);
  const add = (e) => { if (e && e !== el && isError(e) && shown(e)) { const t = (e.innerText || '').trim().replace(/\s+/g, ' '); if (t) texts.add(t.slice(0, 60)); } };
  for (const attr of ['aria-describedby', 'aria-errormessage'])
    for (const id of (el.getAttribute(attr) || '').split(/\s+/)) if (id) add(document.getElementById(id));
  // Near the field: within the box that holds it and its label (up to 3 parents).
  let box = el.parentElement;
  for (let i = 0; i < 2 && box && box.parentElement && box.parentElement !== document.body; i++) {
    if (box.querySelectorAll('input, select, textarea').length > 1) break;
    box = box.parentElement;
  }
  if (box) for (const e of box.querySelectorAll('[role=alert], [class*=error i], [class*=invalid i], [id*=error i], [id*=invalid i]'))
    if (!e.contains(el)) add(e);
  const red = (c) => {
    const m = (c || '').match(/rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?/);
    if (!m || (m[4] !== undefined && parseFloat(m[4]) === 0)) return false;
    const [r, g, b] = [+m[1], +m[2], +m[3]];
    return r >= 150 && r - g >= 60 && r - b >= 60;
  };
  const cs = getComputedStyle(el);
  const edge = red(cs.borderTopColor) && parseFloat(cs.borderTopWidth) > 0
    || red(cs.borderBottomColor) && parseFloat(cs.borderBottomWidth) > 0
    || red(cs.outlineColor) && cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) > 0
    || red(cs.boxShadow);
  return {invalid: el.getAttribute('aria-invalid') === 'true', texts: [...texts], red: edge};
}"""


def _what(before: dict, after: dict) -> str:
    if after["invalid"] and not before["invalid"]:
        return "aria-invalid set"
    new = [t for t in after["texts"] if t not in before["texts"]]
    if new:
        return f'"{new[0]}"'
    if after["red"] and not before["red"]:
        return "its edge turned red"
    return ""


def measure(page, run):
    probelib.block_writes(page)
    for f in page.evaluate(FIELDS, MAX_FIELDS):
        loc = page.locator(f'[data-uiux-field="{f["key"]}"]').first
        try:
            loc.scroll_into_view_if_needed(timeout=2000)
            loc.focus(timeout=2000)
        except Exception:
            continue
        probelib.settle(page)
        before = page.evaluate(LOOK, f["key"])
        page.keyboard.type(START.get(f["type"], "a"), delay=KEY_MS)
        page.wait_for_timeout(WAIT_MS)
        after = page.evaluate(LOOK, f["key"])
        if before is None or after is None:
            continue
        what = _what(before, after)
        if what:
            yield Finding(LINE, FAIL, {"page": run.label, "element": f["name"]},
                          f"an error while typing: {what}", LIMIT)
