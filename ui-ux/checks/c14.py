"""Line C14: A form has one column. Only short fields that belong together share a row.

A page check. Reads each visible field in a form (a form tag, or a part with
role form): input (not hidden, checkbox, radio, submit or button), select and
textarea. Two fields share a row when their top-to-bottom spans overlap. A row
with two or more fields is named when any of them is long: a textarea, a text
field wider than half the form, an email, password, search or url field, or a
field whose label or name says address, street, email, message, comment or
description. Short fields that belong together (city, state, zip, postcode,
first and last name, month, year, cvc, date parts) may share a row, and are
not called wide for their width alone. A form
with three or more rows that each hold two or more fields is also named, as a
form laid out in two columns; a row of short fields that belong together
does not count toward it. Left out: fields outside a form, checkboxes and
radios, hidden fields, and buttons. A form with role search, or a form of
three fields or fewer whose only long field is a search field, is left out of
the row test: a search box beside its filter is ordinary.
"""
from __future__ import annotations

from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "C14"
HOUSE = house_result(LINE)
MAX_FINDINGS = 30

FORMS = r"""() => {
  const skip = new Set(['hidden', 'checkbox', 'radio', 'submit', 'button', 'reset', 'image']);
  const longWords = /address|street|email|e-mail|message|comment|description/i;
  const shortWords = /\b(city|town|state|province|zip|postcode|postal|first|last|given|family|month|year|day|date|expir|cvc|cvv|cvv2)/i;
  const longTypes = new Set(['email', 'password', 'search', 'url']);
  const nameOf = (el) => {
    let n = el.tagName.toLowerCase();
    if (el.id) n += '#' + el.id;
    else if (el.getAttribute('name')) n += '[name=' + el.getAttribute('name') + ']';
    else if (el.classList.length) n += '.' + [...el.classList].slice(0, 2).join('.');
    return n;
  };
  const words = (el) => {
    let t = (el.getAttribute('name') || '') + ' ' + el.id + ' ' + (el.getAttribute('aria-label') || '')
      + ' ' + (el.getAttribute('autocomplete') || '');
    if (el.labels) for (const l of el.labels) t += ' ' + l.textContent;
    return t;
  };
  const forms = [...document.querySelectorAll('form, [role=form]')];
  const out = [];
  for (const form of forms) {
    const fr = form.getBoundingClientRect();
    if (fr.width <= 1 || fr.height <= 1) continue;
    const fields = [];
    for (const el of form.querySelectorAll('input, select, textarea')) {
      if (el.tagName === 'INPUT' && skip.has((el.type || 'text').toLowerCase())) continue;
      if (el.closest('form, [role=form]') !== form) continue;
      const cs = getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden') continue;
      const r = el.getBoundingClientRect();
      if (r.width <= 1 || r.height <= 1) continue;
      const type = el.tagName === 'INPUT' ? (el.type || 'text').toLowerCase() : el.tagName.toLowerCase();
      const long = el.tagName === 'TEXTAREA' || longTypes.has(type)
        || (r.width > fr.width * 0.5 && !shortWords.test(words(el))) || longWords.test(words(el));
      fields.push({name: nameOf(el), t: r.top, b: r.bottom, l: r.left, long, type, short: shortWords.test(words(el))});
    }
    out.push({form: nameOf(form), fields, search: !!form.closest('[role=search]')});
  }
  return out;
}"""


def _rows(fields):
    """Group fields whose top-to-bottom spans overlap by more than a third of the shorter one."""
    parent = list(range(len(fields)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, a in enumerate(fields):
        for j in range(i + 1, len(fields)):
            b = fields[j]
            overlap = min(a["b"], b["b"]) - max(a["t"], b["t"])
            if overlap > min(a["b"] - a["t"], b["b"] - b["t"]) / 3:
                parent[find(i)] = find(j)
    rows = {}
    for i, f in enumerate(fields):
        rows.setdefault(find(i), []).append(f)
    return sorted((sorted(r, key=lambda f: f["l"]) for r in rows.values()), key=lambda r: min(f["t"] for f in r))


def _list(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def measure(page, run):
    count = 0
    for form in page.evaluate(FORMS):
        if form["search"]:
            continue   # a search form: a search box beside its filter is ordinary
        fields = form["fields"]
        # A form of 3 fields or fewer whose only long field is a search field.
        search_bar = len(fields) <= 3 and all(f["type"] == "search" for f in fields if f["long"])
        rows = [r for r in _rows(form["fields"]) if len(r) >= 2]
        for row in rows:
            if not any(f["long"] for f in row) or search_bar:
                continue
            if count >= MAX_FINDINGS:
                return
            count += 1
            yield Finding(LINE, FAIL, {"page": run.label, "element": row[0]["name"]},
                          f"{len(row)} fields in one row: {_list([f['name'] for f in row])}",
                          "one column, short fields only share a row")
        # Rows of short fields that belong together (first and last name, city
        # and zip, month and year) are one column's rows, not a second column.
        paired = [r for r in rows if not all(f["short"] for f in r)]
        if len(paired) >= 3 and count < MAX_FINDINGS:
            count += 1
            yield Finding(LINE, FAIL, {"page": run.label, "element": form["form"]},
                          f"{len(paired)} rows hold 2 or more fields: two columns",
                          "one column")
