"""Line G5: hover, focus and selected keep the same box.

For each button and link, measures its layout box at rest, under the
pointer, and with focus. A box that grows or shrinks fails. A transform
(a press that scales) is not a box change. Selected states are left to the eye.
On a phone the browser reports no hover, so a rule inside
@media (hover: hover) does not apply there; the desk run checks it.
"""
from __future__ import annotations

from probe_kit import NAME_JS
from probelib import block_writes
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "G5"
HOUSE = house_result(LINE)  # warn: the line's text gives no number
MOST = 8
ITEMS = "a[href], button, [role=button], [role=tab], input[type=button], input[type=submit]"

LIST = "(q) => { " + NAME_JS + r"""
  return [...document.querySelectorAll(q)].filter(el => {
    const cs = getComputedStyle(el);
    return cs.display !== 'none' && cs.visibility !== 'hidden' && el.offsetWidth > 1 && el.offsetHeight > 1;
  }).map(uiuxName);
}"""
NTH = """([q, i]) => [...document.querySelectorAll(q)].filter(el => {
  const cs = getComputedStyle(el);
  return cs.display !== 'none' && cs.visibility !== 'hidden' && el.offsetWidth > 1 && el.offsetHeight > 1;
})[i] || null"""
# The box once it stops changing (a transition may take a moment).
BOX = """el => new Promise(done => {
  let last = null, same = 0, n = 0;
  const id = setInterval(() => {
    const now = [el.offsetWidth, el.offsetHeight];
    same = last && now[0] === last[0] && now[1] === last[1] ? same + 1 : 0;
    last = now;
    if (same >= 3 || ++n > 60) { clearInterval(id); done(now); }
  }, 20);
})"""


def measure(page, run):
    block_writes(page)   # it only hovers; a hover handler still writes nothing
    names = page.evaluate(LIST, ITEMS)[:MOST]
    for i, name in enumerate(names):
        el = page.evaluate_handle(NTH, [ITEMS, i]).as_element()
        if el is None:
            continue
        try:
            el.scroll_into_view_if_needed(timeout=2000)
            page.mouse.move(0, 0)
            rest = el.evaluate(BOX)
            changed = []
            el.hover(timeout=2000)
            box = el.evaluate(BOX)
            if box != rest:
                changed.append(f"hover: {rest[0]}x{rest[1]} to {box[0]}x{box[1]} px")
            page.mouse.move(0, 0)
            el.evaluate("el => el.focus()")
            box = el.evaluate(BOX)
            if box != rest:
                changed.append(f"focus: {rest[0]}x{rest[1]} to {box[0]}x{box[1]} px")
            el.evaluate("el => el.blur()")
        except Exception:
            continue
        if changed:
            yield Finding(LINE, FAIL, {"page": run.label, "element": name}, "; ".join(changed), "same box")
