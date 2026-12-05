"""Line Q8: every control has a name. Native elements first. Headings in
order. Errors are announced.

The scan half only. Faults: a button or link with no name (no words, no
aria-label, aria-labelledby or title, no image with alt text, no svg title);
a field with no label; a div, span or li that takes a click with no role;
and a heading that skips a level.

The probe half: errors are announced. For each form, the probe submits it
empty (stopping the submit before it leaves the page, and blocking any
request but a GET the page sends). A form whose submit button looks risky
(probe_kit's guard) is not submitted, and is "not measured: risky control". The browser's own check on required
fields is announced. An error the page shows itself must sit in a live region
(role="alert" or "status", or aria-live), or be named by a field's
aria-describedby or aria-errormessage. A name written as an expression ({...}) in the text
counts as a name, since the scan cannot read it; one inside a tag does not.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, blank_comments, elements, labels, line_of, name_of, tags
from probelib import KEY_NAME
from uiux_core import FAIL, WARN, Finding

LINE = "Q8"
# The house rule: sure C, and no number in its words, so a broken Q8 warns.
HOUSE = WARN
NAMED = "every control has a name"
NATIVE = "native elements first"
ORDER = "headings in order"
FILES = MARKUP_FILES

NOT_FIELDS = {"hidden", "submit", "button", "reset", "image"}
CLICK = re.compile(r"(?<![\w-])(?:onclick|onClick|@click(?:\.\w+)*|v-on:click(?:\.\w+)*|on:click(?:\|\w+)*)\s*=")
ALT = re.compile(r"""<img\b[^>]*\balt\s*=\s*(["'])\s*[^"'\s]""", re.I)
SVG_TITLE = re.compile(r"<title>\s*\S", re.I)


def _named(el) -> bool:
    t = el.tag
    if name_of(el) or t.has("aria-labelledby", "ariaLabelledby", "aria-labelledBy"):
        return True
    # A {...} in the text (not in a tag such as <Icon size={16}/>) is a name the scan cannot read.
    return "{" in re.sub(r"<[^>]*>", " ", el.inner) or bool(ALT.search(el.inner) or SVG_TITLE.search(el.inner))


def scan_file(path: str, text: str):
    text = blank_comments(path, text)

    def at(pos, value, limit):
        return Finding(LINE, FAIL, {"file": path, "line": line_of(text, pos)}, value, limit)

    for el in elements(text, ["button", "a"]):
        if el.tag.name == "a" and not el.tag.has("href", ":href"):
            continue
        if "{..." not in el.tag.attrs and not _named(el):
            kind = "button" if el.tag.name == "button" else "link"
            yield at(el.tag.start, f"{kind} with no name", NAMED)
    labs = labels(text)
    for t in tags(text, ["input", "select", "textarea"]):
        if t.name == "input" and (t.attr("type") or "").lower() in NOT_FIELDS:
            continue
        if "{..." in t.attrs or t.has("aria-label", "ariaLabel", "aria-labelledby", "ariaLabelledby", "title"):
            continue
        if labs.of(t) is None:
            yield at(t.start, f'{t.name} "{t.attr("name") or t.attr("id") or "?"}" with no label', NAMED)
    for t in tags(text, ["div", "span", "li", "td", "img"]):
        if CLICK.search(t.attrs) and not t.has("role"):
            yield at(t.start, f"a {t.name} with a click: use a button", NATIVE)
    last = None
    for t in tags(text, ["h1", "h2", "h3", "h4", "h5", "h6"]):
        level = int(t.name[1])
        if last is not None and level > last + 1:
            yield at(t.start, f"h{level} after h{last}", ORDER)
        last = level


ANNOUNCED = "errors are announced"

ERRORS = r"""(mark) => {
""" + KEY_NAME + r"""
  if (!window.__uiuxQ8) {
    window.__uiuxQ8 = true;
    addEventListener('submit', e => e.preventDefault(), true);
  }
  const q = '[class*=error], [class*=invalid], [id*=error], [role=alert]';
  const said = new Set();
  for (const f of document.querySelectorAll('[aria-describedby], [aria-errormessage]'))
    for (const id of ((f.getAttribute('aria-describedby') || '') + ' ' + (f.getAttribute('aria-errormessage') || '')).split(/\s+/))
      if (id) said.add(id);
  const live = (el) => el.closest('[role=alert], [role=status], [aria-live]:not([aria-live=off])');
  const out = [];
  for (const el of document.querySelectorAll(q)) {
    if (!uiuxShown(el) || !(el.innerText || '').trim()) continue;
    if (mark) { el.setAttribute('data-uiux-q8', '1'); continue; }
    if (el.hasAttribute('data-uiux-q8')) continue;
    let named = false;
    for (let up = el; up && up.nodeType === 1; up = up.parentElement) if (up.id && said.has(up.id)) named = true;
    out.push({name: uiuxKeyName(el).split(' "')[0], told: !!live(el) || named});
  }
  return out;
}"""

BUTTON = r"""(i) => {
  const f = document.querySelectorAll('form')[i];
  const b = f && f.querySelector('button:not([type=button]):not([type=reset]), input[type=submit]');
  if (!b) return false;
  b.setAttribute('data-uiux-q8b', String(i));
  return true;
}"""

SUBMIT = r"""(i) => {
  const f = document.querySelectorAll('form')[i];
  if (!f) return 'gone';
  if (!f.noValidate && !f.checkValidity()) return 'browser';
  const b = f.querySelector('[data-uiux-q8b]');
  if (b) b.click(); else f.requestSubmit();
  return 'page';
}"""


def measure(page, run):
    from probe_kit import fresh, risk_of, risky_finding, settle

    page.route("**/*", lambda route: route.abort() if route.request.method != "GET" else route.continue_())
    forms = page.evaluate("() => document.querySelectorAll('form').length")
    for i in range(forms):
        if i:
            fresh(page, run)
        page.evaluate(ERRORS, True)
        if page.evaluate(BUTTON, i):
            control = risk_of(page, f'[data-uiux-q8b="{i}"]')
            if control and control["risky"]:
                yield risky_finding(LINE, run, control)
                continue
        try:
            if page.evaluate(SUBMIT, i) != "page":
                continue
            settle(page)
            errors = page.evaluate(ERRORS, False)
        except Exception:  # the page left: nothing more to read on this form
            continue
        for e in errors:
            if not e["told"]:
                yield Finding(LINE, FAIL, {"page": run.label, "element": e["name"]},
                              "an error shows but is not announced", ANNOUNCED)
