"""Line C18: On a failed submit, a summary at the top takes the focus. Each error sits at its field and says what to do.

A page check. Sends each form (up to 3 a page) with its fields as they are
when the page opens, which for most forms is empty, and reads what the page
does. When the send fails, it names:
- the browser's own check (a required field and no novalidate): the browser
  shows a passing bubble at the first field, with no summary and no error
  text at the fields;
- no summary at the top: the focus did not go to a part above the form's
  first field that is not itself a field or a button;
- each field marked wrong (aria-invalid, or :invalid) with no error text at
  it: the part it names with aria-errormessage, or a part marked as an error
  (role alert, or a class or id that says error or invalid) that it names
  with aria-describedby, that holds it, or that comes right after it;
- an error text that does not say what to do: one word, or only "invalid",
  "error", "required", "wrong" or "not valid".
A send counts as failed when a field is marked wrong after it, or the
browser's own check stopped it. A form that goes through, or shows nothing,
is left out.

It asks ticket 189's guard before each send: a button whose words say send,
submit, pay or order, or a form with an action, is not tapped, and is "not
measured: risky control"; a project lists a safe one in safe_to_tap. Requests
that would change something are stopped (probelib.block_writes).
"""
from __future__ import annotations

import re
import time

import probelib
from probe_kit import risky_finding
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "C18"
HOUSE = house_result(LINE)
MAX_FORMS = 3
LIMIT = "a summary at the top takes the focus; each error at its field says what to do"
VAGUE = re.compile(r"^(invalid|error|required|wrong|not valid|invalid (input|value|entry))[.!]?$", re.I)

# Marks each form that has a send button: the form as data-uiux-form, its button as data-uiux-send.
FORMS = r"""(max) => {
  const out = [];
  for (const form of document.querySelectorAll('form')) {
    if (out.length >= max) break;
    const r = form.getBoundingClientRect();
    if (r.width <= 1 || r.height <= 1) continue;
    const send = [...form.querySelectorAll('button, input[type=submit]')].find(b =>
      (b.tagName === 'INPUT' || (b.getAttribute('type') || 'submit').toLowerCase() === 'submit') && !b.disabled
      && b.getBoundingClientRect().width > 1);
    if (!send) continue;
    const k = String(out.length);
    form.setAttribute('data-uiux-form', k);
    send.setAttribute('data-uiux-send', k);
    let name = 'form';
    if (form.id) name += '#' + form.id;
    else if (form.getAttribute('name')) name += '[name=' + form.getAttribute('name') + ']';
    out.push({key: k, name});
  }
  return out;
}"""

# Stops the browser's own bubble from showing, and notes that it would have.
CATCH = r"""(k) => {
  const form = document.querySelector('[data-uiux-form="' + k + '"]');
  window.__uiuxNative = false;
  form.addEventListener('invalid', () => { window.__uiuxNative = true; }, true);
}"""

READ = r"""(k) => {
  const form = document.querySelector('[data-uiux-form="' + k + '"]');
  if (!form) return null;
  const shown = (e) => {
    for (let u = e; u && u.nodeType === 1; u = u.parentElement) {
      const cs = getComputedStyle(u);
      if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) === 0) return false;
    }
    const r = e.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  };
  const name = (el) => {
    let n = el.tagName.toLowerCase();
    if (el.id) return n + '#' + el.id;
    if (el.getAttribute('name')) return n + '[name=' + el.getAttribute('name') + ']';
    const cls = [...el.classList].slice(0, 2);
    return cls.length ? n + '.' + cls.join('.') : n;
  };
  const fields = [...form.querySelectorAll('input, select, textarea')].filter(f =>
    !['hidden', 'submit', 'button', 'reset', 'image'].includes((f.type || '').toLowerCase()) && shown(f));
  const first = fields[0];
  const top = first ? first.getBoundingClientRect().top : form.getBoundingClientRect().top;
  // A part marked as an error: role alert, or a class or id that says error or invalid.
  const isError = (e) => e.matches('[role=alert]') || /error|invalid/i.test((e.getAttribute('class') || '') + ' ' + e.id);
  const MARKED = '[role=alert], [class*=error i], [class*=invalid i], [id*=error i], [id*=invalid i]';
  const errorText = (el) => {
    const texts = [];
    const add = (e, named) => {
      if (!e || e === el || e.contains(el) || !shown(e) || (!named && !isError(e))) return;
      const t = (e.innerText || '').trim().replace(/\s+/g, ' ');
      if (t && !texts.includes(t.slice(0, 60))) texts.push(t.slice(0, 60));
    };
    // aria-errormessage names the error; a part named by aria-describedby may be a
    // lasting hint, so it counts only when it is marked as an error.
    for (const id of (el.getAttribute('aria-errormessage') || '').split(/\s+/)) if (id) add(document.getElementById(id), true);
    for (const id of (el.getAttribute('aria-describedby') || '').split(/\s+/)) if (id) add(document.getElementById(id), false);
    // Near the field: the box that holds it and its label (up to 2 parents, not the
    // form), and the parts right after that box that hold no field.
    let box = el.parentElement;
    for (let i = 0; i < 2 && box && box !== form && box.parentElement !== form; i++) {
      if (box.querySelectorAll('input, select, textarea').length > 1) break;
      box = box.parentElement;
    }
    const anchor = (!box || box === form) ? el : box;
    if (anchor !== el) for (const e of anchor.querySelectorAll(MARKED)) add(e, false);
    let next = anchor.nextElementSibling;
    for (let i = 0; i < 2 && next && !next.matches('input, select, textarea') && !next.querySelector('input, select, textarea'); i++) {
      add(next, false);
      for (const e of next.querySelectorAll(MARKED)) add(e, false);
      next = next.nextElementSibling;
    }
    return texts;
  };
  const wrong = fields.filter(f => f.getAttribute('aria-invalid') === 'true' || f.matches(':invalid'));
  const a = document.activeElement;
  let focus = null;
  if (a && a !== document.body && a !== document.documentElement) {
    const r = a.getBoundingClientRect();
    const control = a.matches('input, select, textarea, button, [role=button]');
    focus = {name: name(a), control, above: r.bottom <= top + 1, words: !!(a.innerText || '').trim()};
  }
  return {wrong: wrong.map(f => ({name: name(f), texts: errorText(f), marked: f.getAttribute('aria-invalid') === 'true'})),
          focus, native: !!window.__uiuxNative};
}"""


def _findings(run, form: dict, got: dict):
    where = {"page": run.label, "element": form["name"]}
    if got["native"] and not any(w["marked"] for w in got["wrong"]):
        yield Finding(LINE, FAIL, where, "the browser's own check: no summary, and no error text at the fields", LIMIT)
        return
    f = got["focus"]
    if f is None:
        yield Finding(LINE, FAIL, where, "no summary at the top took the focus: the focus left the page's parts", LIMIT)
    elif f["control"] or not f["words"]:
        yield Finding(LINE, FAIL, where, f"no summary at the top took the focus: it is on {f['name']}", LIMIT)
    elif not f["above"]:
        yield Finding(LINE, FAIL, where, f"the summary {f['name']} took the focus but is not at the top", LIMIT)
    for w in got["wrong"]:
        part = {"page": run.label, "element": w["name"]}
        if not w["texts"]:
            yield Finding(LINE, FAIL, part, "no error text at the field", LIMIT)
        elif all(VAGUE.match(t) or len(t.split()) < 2 for t in w["texts"]):
            yield Finding(LINE, FAIL, part, f'the error does not say what to do: "{w["texts"][0]}"', LIMIT)


def measure(page, run):
    probelib.block_writes(page)
    home = page.url
    began = time.monotonic()
    forms = page.evaluate(FORMS, MAX_FORMS)
    for form in forms:
        if time.monotonic() - began > probelib.BUDGET_S:
            return
        if form["key"] != "0":
            page.goto(home, wait_until="load")
            probelib.settle(page)
            page.evaluate(FORMS, MAX_FORMS)
        send = page.locator(f'[data-uiux-send="{form["key"]}"]').first
        if send.count() == 0:
            continue
        name, why = probelib.guard(send)
        if why:
            yield risky_finding(LINE, run, {"name": name, "risky": why})
            continue
        page.evaluate(CATCH, form["key"])
        if not probelib.touch(send, run):
            continue
        page.wait_for_timeout(300)
        if page.url.split("#")[0] != home.split("#")[0]:
            continue   # the form went through
        got = page.evaluate(READ, form["key"])
        if got is None or not (got["native"] or any(w["marked"] for w in got["wrong"])):
            continue   # the send did not fail, or showed nothing
        yield from _findings(run, form, got)
