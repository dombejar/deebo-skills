"""Line E2: the click test holds a request, so the loading and failed states can be pictured.

The probe opens the page again while it holds every request the page's scripts
make (fetch and XHR). When there is one, something must show that the page is
loading: a busy part, a progress bar, a spinner or skeleton, a status, or words
such as "Loading". Then it opens the page again and makes those requests fail:
something must show that they failed (an alert, an error part, or words such as
"could not" or "try again"). Only a sign the page did not show at rest counts:
a strip, a help line or a status that is always there is no state. A page that
makes no such request is not judged.
Writes are blocked throughout, and the held requests are let go at the end.
"""
from __future__ import annotations

from probelib import block_writes
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "E2"
HOUSE = house_result(LINE)
LIMIT = "a loading state while a request is held, and a failed state when it fails"
WAIT_MS = 800
SCRIPTED = ("fetch", "xhr")

SIGNS = r"""(kind) => {
  const shown = (el) => { const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const word = kind === 'loading'
    ? /(^|[\s_-])(load|loading|loader|spinner|spin|skeleton|progress|busy|shimmer)([\s_-]|$)/i
    : /(^|[\s_-])(error|errors|fail|failed|failure|problem|alert)([\s_-]|$)/i;
  const out = [];
  const label = (el) => el.tagName.toLowerCase() + '#' + (el.id || '') + '.' + (typeof el.className === 'string' ? el.className : '')
                        + ':' + (el.innerText || '').trim().slice(0, 60);
  const says = kind === 'loading'
    ? /\b(loading|please wait|fetching|one moment)\b|…\s*$/i
    : /\b(error|failed|could ?n[o’']t|try again|went wrong|unable to|no connection|offline)\b/i;
  const parts = kind === 'loading' ? '[aria-busy=true], [role=progressbar], progress, [role=status]' : '[role=alert]';
  for (const el of document.querySelectorAll(parts))
    if (shown(el) && ((el.innerText || '').trim() || el.matches('[aria-busy=true], [role=progressbar], progress'))) out.push(label(el));
  for (const el of document.querySelectorAll('body *')) {
    const name = (typeof el.className === 'string' ? el.className : '') + ' ' + (el.id || '');
    if (word.test(name) && shown(el)) out.push(label(el));
  }
  for (const line of (document.body ? document.body.innerText : '').split('\n'))
    if (says.test(line)) out.push('words:' + line.trim().slice(0, 60));
  return out;
}"""


def _open(page, run, handle):
    page.route("**/*", handle)
    try:
        page.reload(wait_until="domcontentloaded")
        page.wait_for_timeout(WAIT_MS)
    except Exception:
        pass


def _new(page, kind, before) -> bool:
    """Whether the page now shows a sign of this kind that it did not show at rest.
    A page that opened itself again while it was read cannot be read: it is not judged."""
    try:
        return bool(set(page.evaluate(SIGNS, kind)) - before)
    except Exception:
        return True


def measure(page, run):
    block_writes(page)
    at_rest = {kind: set(page.evaluate(SIGNS, kind)) for kind in ("loading", "failed")}
    held = []

    def hold(route):
        if route.request.resource_type in SCRIPTED:
            held.append(route)   # left waiting: the page stays in its loading state
        else:
            route.fallback()     # on to block_writes

    try:
        _open(page, run, hold)
        loading = _new(page, "loading", at_rest["loading"]) if held else True
    finally:
        for route in held:  # let go of the held requests first: an unroute would send them on
            try:
                route.abort()
            except Exception:
                pass
        page.unroute("**/*", hold)
    if not held:
        return  # no request to hold: nothing to picture
    part = {"page": run.label, "element": "fetch " + held[0].request.url.split("?")[0].rsplit("/", 1)[-1][:40]}
    if not loading:
        yield Finding(LINE, FAIL, part, "nothing shows that it is loading while a request is held", LIMIT)

    def fail(route):
        if route.request.resource_type in SCRIPTED:
            route.abort("failed")
        else:
            route.fallback()

    try:
        _open(page, run, fail)
        failed = _new(page, "failed", at_rest["failed"])
    finally:
        page.unroute("**/*", fail)
    if not failed:
        yield Finding(LINE, FAIL, part, "nothing shows that the request failed", LIMIT)
