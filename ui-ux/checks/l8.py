"""Line L8: hover is one step along the ramp. Pressed is two.

For each button with a fill, reads its fill's brightness at rest, under the
pointer, and while pressed. It slides off before letting go, and blocks any
click while the press is held, so nothing is clicked. A risky button (one
whose words say delete, pay, send and the like, as probe_kit.py reads them)
is never pressed: a page may act on the press itself. It is "not measured:
risky control", unless the project file lists it in safe_to_tap. When hover
changes the fill, pressed must go further the same way.
"""
from __future__ import annotations

from probe_kit import RISKY_JS, risky_finding
from probelib import block_writes, looks, rest_point
from scanlib import house_result
from uiux_core import FAIL, NOT_MEASURED, Finding, safe_to_tap

LINE = "L8"
HOUSE = house_result(LINE)
MOST = 8
STEP = 0.005  # a change in brightness smaller than this is no change

# Each button with a fill, and why it is risky to press ("" when it is not).
BUTTONS = r"""(most) => {
  """ + RISKY_JS + r"""
  const L = __looks, out = [];
  document.querySelectorAll('[data-uiux-l8]').forEach(e => e.removeAttribute('data-uiux-l8'));
  for (const el of document.querySelectorAll('button, [role=button], input[type=submit], input[type=button]')) {
    if (out.length >= most) break;
    if (el.disabled || !L.shown(el)) continue;
    const fill = L.rgba(getComputedStyle(el).backgroundColor);
    if (fill[3] < 0.5) continue;
    el.setAttribute('data-uiux-l8', String(out.length));
    out.push({name: L.name(el), risky: uiuxRisky(el)});
  }
  return out;
}"""
# While a press is held, no click reaches the page.
HOLD = """(on) => {
  if (!window.__uiuxHold) {
    window.addEventListener('click', (e) => {
      if (window.__uiuxHold.on) { e.stopImmediatePropagation(); e.preventDefault(); }
    }, true);
    window.__uiuxHold = {on: false};
  }
  window.__uiuxHold.on = on;
}"""
FILL = """(el) => { const L = __looks; const c = L.bg(el); return c ? L.light(c) : null; }"""


def measure(page, run):
    block_writes(page)   # the guard keeps risky parts out; this stops any write the rest start
    looks(page)
    buttons = page.evaluate(BUTTONS, MOST)
    safe = safe_to_tap()
    away = rest_point(page)
    if away is None:
        yield Finding(LINE, NOT_MEASURED, {"page": run.label}, note="no spot on the page to rest the pointer away from the buttons")
        return
    for i, b in enumerate(buttons):
        name = b["name"]
        if b["risky"] and not any(name == s or name.startswith(s + " ") for s in safe):
            yield risky_finding(LINE, run, b)   # a press could start a delete or a payment
            continue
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
            page.evaluate(HOLD, True)
            try:
                page.mouse.down()
                page.wait_for_timeout(250)
                pressed = el.evaluate(FILL)
                page.mouse.move(*away)  # slide off before letting go: no click
                page.mouse.up()
            finally:
                page.evaluate(HOLD, False)
        except Exception as exc:
            yield Finding(LINE, NOT_MEASURED, {"page": run.label, "element": name},
                          note=f"could not hover or press it ({str(exc).splitlines()[0][:120]})")
            continue
        if None in (rest, hover, pressed) or abs(hover - rest) < STEP:
            continue
        dh, dp = hover - rest, pressed - rest
        if dh * dp > 0 and abs(dp) > abs(dh) + STEP:
            continue
        yield Finding(LINE, FAIL, {"page": run.label, "element": name},
                      f"brightness rest {rest * 100:.0f}%, hover {hover * 100:.0f}%, pressed {pressed * 100:.0f}%",
                      "pressed one step past hover, the same way")
