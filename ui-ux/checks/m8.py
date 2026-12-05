"""Line M8: a button lifts by one level on hover (desk).

For each button with a shadow at rest, the pointer rests on it: its shadow
must grow, or it must move up. A raised button that stays as it is on hover
is named. A flat button, with no shadow at rest, is left out.
"""
from __future__ import annotations

from probelib import block_writes, looks, rest_point
from scanlib import house_result
from uiux_core import FAIL, NOT_MEASURED, Finding

LINE = "M8"
HOUSE = house_result(LINE)
MOST = 8

BUTTONS = r"""(most) => {
  const L = __looks, out = [];
  document.querySelectorAll('[data-uiux-m8]').forEach(e => e.removeAttribute('data-uiux-m8'));
  for (const el of document.querySelectorAll('button, [role=button], input[type=submit], input[type=button], a.button, a.btn')) {
    if (out.length >= most) break;
    if (el.disabled || !L.shown(el) || !L.shadowed(getComputedStyle(el))) continue;
    el.setAttribute('data-uiux-m8', String(out.length));
    out.push(L.name(el));
  }
  return out;
}"""
# How far a shadow reaches: the largest offset down plus blur, and how high the part sits.
LIFT = r"""(el) => {
  const cs = getComputedStyle(el);
  let reach = 0;
  for (const s of cs.boxShadow === 'none' ? [] : cs.boxShadow.split(/,(?![^(]*\))/)) {
    if (/inset/.test(s)) continue;
    const nums = (s.replace(/rgba?\([^)]*\)/g, '').match(/-?\d*\.?\d+px/g) || []).map(parseFloat);
    reach = Math.max(reach, Math.abs(nums[1] || 0) + (nums[2] || 0) + (nums[3] || 0));
  }
  return {reach, top: el.getBoundingClientRect().top};
}"""


def measure(page, run):
    block_writes(page)   # it only hovers; a hover handler still writes nothing
    looks(page)
    away = rest_point(page)
    if away is None:
        yield Finding(LINE, NOT_MEASURED, {"page": run.label}, note="no spot on the page to rest the pointer away from the buttons")
        return
    for i, name in enumerate(page.evaluate(BUTTONS, MOST)):
        el = page.query_selector(f'[data-uiux-m8="{i}"]')
        if el is None:
            continue
        try:
            page.mouse.move(*away)
            page.wait_for_timeout(300)
            rest = el.evaluate(LIFT)
            el.hover(timeout=2000)
            page.wait_for_timeout(400)
            hover = el.evaluate(LIFT)
        except Exception as exc:
            yield Finding(LINE, NOT_MEASURED, {"page": run.label, "element": name},
                          note=f"could not hover or press it ({str(exc).splitlines()[0][:120]})")
            continue
        if hover["reach"] > rest["reach"] + 0.5 or hover["top"] < rest["top"] - 0.5:
            continue
        yield Finding(LINE, FAIL, {"page": run.label, "element": name},
                      f"shadow {rest['reach']:g} px at rest and {hover['reach']:g} px on hover", "lifts one level on hover")
