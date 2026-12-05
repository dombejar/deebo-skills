"""Line O7: a button's icon is 20.

For each icon in a button (an <svg>, or an icon-font <i> or <span>, up to
48 px; a picture in a button, such as an avatar, is not an icon), its drawn width and height are read. An icon that is
not 20 by 20, half a pixel either way, is named.
"""
from __future__ import annotations

from probelib import looks
from scanlib import house_result
from uiux_core import FAIL, Finding, number

LINE = "O7"
HOUSE = house_result(LINE)
SIZE = 20
EVEN = 0.5
MOST = 8

ICONS = r"""() => {
  const L = __looks, out = [];
  for (const b of document.querySelectorAll('button, [role=button], a.button, a.btn')) {
    if (out.length >= 24 || !L.shown(b)) continue;
    const icon = b.querySelector('svg, i[class*=icon]:not([class*=toggler]), span[class*=icon]:not([class*=toggler]), i.material-icons, span.material-symbols-outlined');
    if (!icon || !L.shown(icon)) continue;
    const r = icon.getBoundingClientRect();
    if (r.width > 48 || r.height > 48) continue;
    out.push({name: L.name(b), w: r.width, h: r.height});
  }
  return out;
}"""


def measure(page, run):
    looks(page)
    odd = [i for i in page.evaluate(ICONS) if abs(i["w"] - SIZE) > EVEN or abs(i["h"] - SIZE) > EVEN]
    for i in odd[:MOST]:
        yield Finding(LINE, FAIL, {"page": run.label, "element": i["name"]},
                      f"icon {number(i['w'])} by {number(i['h'])} px", f"{SIZE} by {SIZE} px")
