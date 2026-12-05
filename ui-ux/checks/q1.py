"""Line Q1: every part that takes focus shows it, with a ring of 2 px or more at 3 to 1.

Presses Tab through the page. For each part it stops on, a picture of the part
without focus is laid against one with focus: no change is no visible ring.
An outline is then judged: its width, and its contrast with the color behind
the part. The browser's own ring (outline style auto) passes. A ring drawn
another way (a shadow, a border or a fill that changes) counts as visible.
"""
from __future__ import annotations

from probelib import BACKDROP, MAX_TABS, block_writes, contrast, rgba, tab
from scanlib import house_result
from uiux_core import FAIL, Finding, number

LINE = "Q1"
HOUSE = house_result(LINE)
LIMIT = "2 px at 3 to 1"
PAD = 6  # px around the part, so a ring outside it shows in the picture

RING = r"""(key) => {
  const el = document.querySelector('[data-uiux-f="' + key + '"]');
  const cs = getComputedStyle(el);
  return {style: cs.outlineStyle, width: parseFloat(cs.outlineWidth) || 0, color: cs.outlineColor,
          shadow: cs.boxShadow && cs.boxShadow !== 'none'};
}"""


def _shot(page, f):
    clip = {"x": max(0, f["x"] - PAD), "y": max(0, f["y"] - PAD), "width": f["w"] + 2 * PAD, "height": f["h"] + 2 * PAD}
    return page.screenshot(clip=clip, animations="disabled", caret="hide")


def measure(page, run):
    block_writes(page)   # it tabs and focuses parts; a focus handler could save
    page.evaluate("() => { if (document.activeElement) document.activeElement.blur(); window.scrollTo(0, 0); }")
    seen = set()
    for _ in range(MAX_TABS):
        f = tab(page)
        if f is None or f["key"] in seen:
            break
        seen.add(f["key"])
        if f["w"] <= 0 or f["h"] <= 0:
            continue
        with_ring = _shot(page, f)
        page.evaluate("() => document.activeElement.blur()")
        without = _shot(page, f)
        # Back to the same part by keyboard, so the next Tab goes on from it.
        page.evaluate("(k) => { const el = document.querySelector('[data-uiux-f=\"' + k + '\"]'); el.focus(); }", f["key"])
        part = {"page": run.label, "element": f["name"]}
        if with_ring == without:
            yield Finding(LINE, FAIL, part, "no visible ring", LIMIT)
            continue
        ring = page.evaluate(RING, f["key"])
        if ring["style"] in ("none", "hidden") or ring["width"] <= 0 or ring["style"] == "auto" or ring["shadow"]:
            continue  # drawn another way (a shadow too), or the browser's own ring
        if ring["width"] < 2:
            yield Finding(LINE, FAIL, part, f"a {number(ring['width'])} px ring", LIMIT)
            continue
        fore, back = rgba(ring["color"]), rgba(page.evaluate(BACKDROP, f["key"]))
        if fore and back:
            ratio = contrast(fore, back)
            if ratio < 3:
                yield Finding(LINE, FAIL, part, f"the ring is {ratio:.1f} to 1", LIMIT)
