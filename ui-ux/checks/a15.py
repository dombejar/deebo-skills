"""Line A15: No dead ends. Every screen has a way on.

A page check. Looks for a way on: a visible link with an href, a button, a
form control (input, select, textarea) a person can act on, or a part with
role=link or role=button. A part counts when it has a box, is not display
none or visibility hidden, is not disabled, and is not placed off the page
(left of it or above it). The page is named when it has none ("no link or
button on the screen"), or when every one it has is hidden. It leaves out
parts that only a click handler or tabindex makes act like a button, scrolled
containers that clip a part, and a way on that sits inside an iframe. Open shadow roots are read, closed ones
are not.
"""
from __future__ import annotations

from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "A15"
HOUSE = house_result(LINE)

WAYS = r"""() => {
  const q = 'a[href], button, input:not([type=hidden]), select, textarea, summary, [role=link], [role=button]';
  const all = [];
  const walk = (root) => {            // light DOM and open shadow roots, recursively
    all.push(...root.querySelectorAll(q));
    for (const h of root.querySelectorAll('*')) if (h.shadowRoot) walk(h.shadowRoot);
  };
  walk(document);
  const usable = all.filter(el => {
    if (el.disabled || el.getAttribute('aria-disabled') === 'true') return false;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') return false;
    const r = el.getBoundingClientRect();
    if (r.width <= 1 || r.height <= 1) return false;
    if (r.right + scrollX <= 0 || r.bottom + scrollY <= 0) return false;        // off the page
    for (let n = el; n; n = n.parentElement || (n.getRootNode() && n.getRootNode().host)) {
      if (n.matches && n.matches('[hidden], [aria-hidden=true], [inert]')) return false;
    }
    return true;
  });
  return {all: all.length, usable: usable.length};
}"""


def measure(page, run):
    got = page.evaluate(WAYS)
    if got["usable"]:
        return
    value = "no link or button on the screen" if not got["all"] else "no link or button on the screen: every one is hidden"
    yield Finding(LINE, FAIL, {"page": run.label, "element": "page"}, value, "a link or button a person can act on")
