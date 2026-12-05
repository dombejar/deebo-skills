"""Line L8: hover is one step along the ramp. Pressed is two.

For each button with a fill, reads its fill's brightness at rest, under the
pointer, and while pressed. It slides off before letting go, so nothing is
clicked. When hover changes the fill, pressed must go further the same way.
"""
from __future__ import annotations

from probelib import looks, rest_point
from scanlib import house_result
from uiux_core import FAIL, NOT_MEASURED, Finding

LINE = "L8"
HOUSE = house_result(LINE)
MOST = 8
STEP = 0.005  # a change in brightness smaller than this is no change

BUTTONS = r"""(most) => {
  const L = __looks, out = [];
  document.querySelectorAll('[data-uiux-l8]').forEach(e => e.removeAttribute('data-uiux-l8'));
  for (const el of document.querySelectorAll('button, [role=button], input[type=submit], input[type=button]')) {
    if (out.length >= most) break;
    if (el.disabled || !L.shown(el)) continue;
    const fill = L.rgba(getComputedStyle(el).backgroundColor);
    if (fill[3] < 0.5) continue;
    el.setAttribute('data-uiux-l8', String(out.length));
    out.push(L.name(el));
  }
  return out;
}"""
FILL = """(el) => { const L = __looks; const c = L.bg(el); return c ? L.light(c) : null; }"""


def measure(page, run):
    looks(page)
    names = page.evaluate(BUTTONS, MOST)
    away = rest_point(page)
    if away is None:
        yield Finding(LINE, NOT_MEASURED, {"page": run.label}, note="no spot on the page to rest the pointer away from the buttons")
        return
    for i, name in enumerate(names):
        el = page.query_selector(f'[data-uiux-l8="{i}"]')
        if el is None:
            continue
        try:
            page.mouse.move(*away)
            page.wait_for_timeout(250)
            rest = el.evaluate(FILL)
            el.hover(timeout=2000)
            page.wait_for_timeout(250)
            hover = el.evaluate(FILL)
            page.mouse.down()
            page.wait_for_timeout(250)
            pressed = el.evaluate(FILL)
            page.mouse.move(*away)  # slide off before letting go: no click
            page.mouse.up()
        except Exception:
            continue
        if None in (rest, hover, pressed) or abs(hover - rest) < STEP:
            continue
        dh, dp = hover - rest, pressed - rest
        if dh * dp > 0 and abs(dp) > abs(dh) + STEP:
            continue
        yield Finding(LINE, FAIL, {"page": run.label, "element": name},
                      f"brightness rest {rest * 100:.0f}%, hover {hover * 100:.0f}%, pressed {pressed * 100:.0f}%",
                      "pressed one step past hover, the same way")
