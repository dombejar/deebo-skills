"""Line M11: what sits on top has a named order: page parts, a popup, the dim
layer, a dialog, a notice, a hover note.

Finds each kind by its role: a popup (role menu or listbox), the dim
layer (a fixed part that covers the screen with a see-through fill and holds
no text), a dialog (role dialog or alertdialog), a notice (role status or
alert, aria-live) and a hover note (role tooltip). Page parts are other fixed
or sticky parts. Only parts that float (fixed, absolute or sticky) are
ranked: an alert in a form sits in the page's flow. Hidden parts count:
their stacking is set before they show.
Each kind's height is the z-index of its outermost stacked part; a native
<dialog> or [popover] opens on the top layer and is left out. A part that
sits below a kind named before it is named, with both heights; an even
height is left to the page's order.
"""
from __future__ import annotations

from probelib import looks
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "M11"
HOUSE = house_result(LINE)
ORDER = ["page part", "popup", "dim layer", "dialog", "notice", "hover note"]

LAYERS = r"""() => {
  const L = __looks;
  const kindOf = (el, cs) => {
    if (!['fixed', 'absolute', 'sticky'].includes(cs.position)) return '';  // in the page's flow: not a layer
    const role = (el.getAttribute('role') || '').toLowerCase();
    if (role === 'tooltip') return 'hover note';
    if (['status', 'alert'].includes(role) || ['polite', 'assertive'].includes(el.getAttribute('aria-live'))) return 'notice';
    if (['dialog', 'alertdialog'].includes(role) || el.getAttribute('aria-modal') === 'true') return 'dialog';
    if (['menu', 'listbox'].includes(role)) return 'popup';
    if (cs.position === 'fixed') {
      const r = el.getBoundingClientRect(), c = L.rgba(cs.backgroundColor);
      const covers = (cs.display === 'none') ? /backdrop|overlay|scrim|dim/i.test(el.className + ' ' + el.id)
        : r.width >= innerWidth - 1 && r.height >= innerHeight - 1;
      if (covers && c[3] > 0 && c[3] < 1 && !el.textContent.trim()) return 'dim layer';
    }
    if (['fixed', 'sticky'].includes(cs.position)) return 'page part';
    return '';
  };
  // The z-index of the outermost stacked part around it, and which part that is.
  const roots = [];
  const height = (el) => {
    let z = 0, root = el;
    for (let e = el; e && e !== document.body; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (cs.position !== 'static' && cs.zIndex !== 'auto') { z = parseInt(cs.zIndex) || 0; root = e; }
    }
    if (!roots.includes(root)) roots.push(root);
    return [z, roots.indexOf(root)];
  };
  const out = [];
  let n = 0;
  for (const el of document.querySelectorAll('body *')) {
    if (++n > 3000) break;
    if (el.tagName === 'DIALOG' || el.hasAttribute('popover')) continue;
    if (el.parentElement && el.parentElement.closest('[role], [aria-live]')) continue;  // the kind is set by its outer part
    const cs = getComputedStyle(el), kind = kindOf(el, cs);
    if (kind) { const [z, root] = height(el); out.push({kind, name: L.name(el), z, root}); }
  }
  return out;
}"""


def measure(page, run):
    looks(page)
    layers = page.evaluate(LAYERS)
    named = 0
    for lay in layers:
        rank = ORDER.index(lay["kind"])
        # Parts stacked inside one outer part sit in its order, not the page's.
        below = [o for o in layers if ORDER.index(o["kind"]) < rank and o["root"] != lay["root"]]
        over = max(below, key=lambda o: o["z"], default=None)
        if over is None or lay["z"] >= over["z"]:
            continue
        named += 1
        if named > 6:
            return
        yield Finding(LINE, FAIL, {"page": run.label, "element": lay["name"]},
                      f"{lay['kind']} at z-index {lay['z']}, under the {over['kind']} {over['name']} at {over['z']}",
                      " < ".join(ORDER))
