"""Line O3: an icon beside text has less contrast than the text.

For each small icon (an <svg> up to 48 px) whose parent also holds text, the
icon's stroke or fill is read against the color under it, and so is the
text's color. An icon with more contrast than its text is named, with both.
"""
from __future__ import annotations

from probelib import looks, ratio_text
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "O3"
HOUSE = house_result(LINE)
MOST = 8
EVEN = 0.1   # a ratio this close to the text's is the same

ICONS = r"""() => {
  const L = __looks, out = [];
  for (const svg of document.querySelectorAll('svg')) {
    if (out.length >= 40) break;
    const r = svg.getBoundingClientRect(), box = svg.parentElement;
    if (!box || r.width > 48 || r.height > 48 || !L.shown(svg)) continue;
    const words = [...box.childNodes].some(c => c.nodeType === 3 && c.textContent.trim())
      || [...box.children].some(c => c !== svg && !c.querySelector('svg') && c.innerText && c.innerText.trim());
    if (!words) continue;
    const under = L.bg(box);
    if (!under) continue;
    let ink = null;
    for (const s of [svg, ...svg.querySelectorAll('path, line, circle, polyline, polygon, rect, ellipse')]) {
      const cs = getComputedStyle(s);
      for (const v of [cs.stroke, cs.fill]) {
        const c = L.rgba(v);
        if (v && v !== 'none' && !v.startsWith('url') && c[3] > 0) { ink = c; break; }
      }
      if (ink) break;
    }
    if (!ink) continue;
    const text = L.rgba(getComputedStyle(box).color);
    const icon = L.contrast(L.over(ink, under), under), words_r = L.contrast(L.over(text, under), under);
    out.push({name: L.name(box), icon, text: words_r, ink: L.hex(ink), ink_text: L.hex(text)});
  }
  return out;
}"""


def measure(page, run):
    looks(page)
    found = 0
    for i in page.evaluate(ICONS):
        if i["icon"] <= i["text"] + EVEN:
            continue
        found += 1
        if found > MOST:
            return
        yield Finding(LINE, FAIL, {"page": run.label, "element": i["name"]},
                      f"icon {ratio_text(i['icon'])} ({i['ink']}), text {ratio_text(i['text'])} ({i['ink_text']})",
                      "the icon has less contrast than its text")
