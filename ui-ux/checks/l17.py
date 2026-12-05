"""Line L17: a greyed-out part shows at 38% of its normal strength.

For each greyed-out control (disabled or aria-disabled), its strength is its
opacity with its parents', times its text color's alpha. A control greyed by
another color alone cannot be measured this way and is left out.
"""
from __future__ import annotations

from probelib import looks
from scanlib import house_result
from uiux_core import PASS, Finding, judge

LINE = "L17"
HOUSE = house_result(LINE)
AIM = 0.38
NEAR = 0.04   # within 4 points of 38% is near
OK = 0.02     # within 2 points passes

GREYED = r"""() => {
  const L = __looks, out = [];
  for (const el of document.querySelectorAll(':disabled, [aria-disabled="true"]')) {
    if (!L.shown(el) || el.tagName === 'FIELDSET' || el.tagName === 'OPTION') continue;
    const strength = L.opacity(el) * L.rgba(getComputedStyle(el).color)[3];
    if (strength >= 0.999) continue;
    out.push({name: L.name(el), strength});
  }
  return out;
}"""


def measure(page, run):
    looks(page)
    for g in page.evaluate(GREYED)[:10]:
        off = abs(g["strength"] - AIM)
        result = judge(off, OK, NEAR - OK, higher_is_better=False)
        if result == PASS:
            continue
        yield Finding(LINE, result, {"page": run.label, "element": g["name"]},
                      f"shown at {g['strength'] * 100:.0f}%", "38%")
