"""Line Q9: Enter submits the field in focus. In a large text box, Ctrl or Cmd with Enter submits.

For each form with a one-line field and a button: Enter in the field must
submit the form. For each form with a large text box (textarea): Ctrl+Enter
in it must submit. A submit, or a click on one of the form's buttons, counts.
The probe stops the submit before it leaves the page, and blocks any request
the page sends while it presses keys, so nothing is sent. A form whose own
button looks risky (Send, Pay, Delete) is not pressed: it is "not measured",
as is a form that needs values before the browser lets it submit.
"""
from __future__ import annotations

from probe_kit import risk_of, risky_finding, settle
from probelib import KEY_NAME
from scanlib import house_result
from uiux_core import FAIL, NOT_MEASURED, Finding

LINE = "Q9"
HOUSE = house_result(LINE)
LIMIT = "Enter submits the field; Ctrl+Enter submits a large text box"

FORMS = r"""() => {
""" + KEY_NAME + r"""
  if (!window.__uiuxSent) {
    window.__uiuxSent = [];
    addEventListener('submit', e => { e.preventDefault(); window.__uiuxSent.push('submit'); }, true);
    addEventListener('click', e => { if (e.target.closest && e.target.closest('form button, form input[type=submit]'))
      window.__uiuxSent.push('click'); }, true);
  }
  const one = 'input:not([type]), input[type=text], input[type=search], input[type=email], input[type=tel], input[type=url], input[type=number], input[type=password]';
  return [...document.querySelectorAll('form')].filter(uiuxShown).map((f, i) => {
    f.setAttribute('data-uiux-form', String(i + 1));
    const field = [...f.querySelectorAll(one)].find(uiuxShown), text = [...f.querySelectorAll('textarea')].find(uiuxShown);
    if (field) field.setAttribute('data-uiux-one', String(i + 1));
    if (text) text.setAttribute('data-uiux-big', String(i + 1));
    const btn = f.querySelector('button:not([type=button]):not([type=reset]), input[type=submit]');
    if (btn) btn.setAttribute('data-uiux-q9b', String(i + 1));
    return {key: String(i + 1), name: uiuxKeyName(f).split(' "')[0], one: !!field, big: !!text, button: !!btn,
            ready: f.noValidate || f.checkValidity(),
            buttons: f.querySelectorAll('button, input[type=submit]').length};
  });
}"""


def _sent(page, field: str, keys: str) -> bool:
    page.evaluate("() => { window.__uiuxSent.length = 0; }")
    page.focus(field)
    page.keyboard.press(keys)
    settle(page)
    return bool(page.evaluate("() => window.__uiuxSent.length"))


def measure(page, run):
    page.route("**/*", lambda route: route.abort() if route.request.method != "GET" else route.continue_())
    for f in page.evaluate(FORMS):
        part = {"page": run.label, "element": f["name"]}
        if not ((f["one"] or f["big"]) and f["buttons"]):
            continue
        if f["button"]:  # Enter presses the form's own button: never one that sends, pays or deletes
            btn = risk_of(page, f'[data-uiux-q9b="{f["key"]}"]')
            if btn and btn["risky"]:
                yield risky_finding(LINE, run, btn)
                continue
        if not f["ready"]:  # the browser holds back a submit while a field is empty or wrong
            yield Finding(LINE, NOT_MEASURED, part, note="the form needs values before Enter can submit it")
            continue
        if f["one"] and f["buttons"] and not _sent(page, f'[data-uiux-one="{f["key"]}"]', "Enter"):
            yield Finding(LINE, FAIL, part, "Enter in the field does not submit the form", LIMIT)
        if f["big"] and f["buttons"] and not _sent(page, f'[data-uiux-big="{f["key"]}"]', "Control+Enter"):
            yield Finding(LINE, FAIL, part, "Ctrl+Enter in the text box does not submit", LIMIT)
