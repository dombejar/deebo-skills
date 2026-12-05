"""Line J7: An icon sits 8 or less from its text.

A page check. Reads each icon: an svg or img, an element whose class holds
"icon", or an i or span set in an icon font (a font family named icon,
awesome, material or symbols), at most 32 px on each side. It must sit beside
text in the same parent: a button, a link, a list item, a label. Takes the
gap from the icon's box to the nearest text beside it (its parent's own text,
or a sibling part that holds text), measured to where the letters start, not
to a space before them (line J12; see layoutlib). A gap over 8 px fails; over
8 up to 9 px is near.
Leaves out: icons with no text beside them in their parent (an icon-only
button), icons larger than 32 px (pictures, not icons), an icon inside
another icon, hidden icons, icons that overlap their text, icons in a row
that spreads its parts apart (a chevron pushed to the row's end: see
layoutlib spread), and icons more than 48 px from the nearest words, which
are not a pair.
"""
from __future__ import annotations

import layoutlib
from scanlib import house_result
from uiux_core import FAIL, Finding, judge

LINE = "J7"
HOUSE = house_result(LINE)
LIMIT = "8 px or less from its text"
MAX_GAP = 8
NEAR_BY = 1
MAX_FINDINGS = 30

READ = r"""() => {
  const L = window.__lay;
  const NEAREST = 48;
  const FONT = /icon|awesome|material|symbols/i;
  const PUA = /^[-\s]*$/;
  const iconish = el => {
    const tag = el.tagName.toLowerCase();
    if (tag === 'svg' || tag === 'img') return true;
    const t = (el.textContent || '').trim();
    const font = FONT.test(getComputedStyle(el).fontFamily);
    const emptyish = !t || PUA.test(t) || (font && t.length <= 2);
    if (!emptyish && !(font && /^(i|span)$/.test(tag))) return false;
    return /icon/i.test(el.getAttribute('class') || '') || (font && /^(i|span)$/.test(tag));
  };
  // A text node's box, edges at the first and last letter.
  const letters = node => {
    const tb = L.textBox(node);
    if (!tb) return null;
    const s = node.textContent;
    const a = s.search(/\S/), z = s.length - (s.match(/\s*$/)[0].length);
    const range = document.createRange();
    range.setStart(node, a);
    range.setEnd(node, z);
    let l = Infinity, r = -Infinity;
    for (const q of range.getClientRects()) if (q.width > 0) { l = Math.min(l, q.left + scrollX); r = Math.max(r, q.right + scrollX); }
    return l === Infinity ? tb : {l, r, t: tb.t, b: tb.b};
  };
  const out = [];
  for (const el of document.querySelectorAll('svg, img, i, span, [class*=icon]')) {
    if (el.closest('svg') !== el && el.closest('svg')) continue;
    if (!iconish(el) || !L.shown(el)) continue;
    let nested = false;
    for (let up = el.parentElement; up; up = up.parentElement) if (iconish(up)) nested = true;
    if (nested) continue;
    const r = el.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0 || r.width > 32 || r.height > 32) continue;
    const box = {l: r.left + scrollX, t: r.top + scrollY, r: r.right + scrollX, b: r.bottom + scrollY};
    const parent = el.parentElement;
    if (!parent || L.spread(parent)) continue;   // a chevron pushed to the row's end is not beside the words
    const pieces = [];
    for (const k of parent.childNodes) {
      if (k === el) continue;
      if (k.nodeType === 3) { const b = letters(k); if (b) pieces.push(b); }
      else if (k.nodeType === 1 && !iconish(k) && (k.innerText || '').trim() && L.shown(k)) {
        const b = L.vbox(k);
        if (b) pieces.push(b);
      }
    }
    let best = null;
    for (const p of pieces) {
      const dx = Math.max(0, p.l - box.r, box.l - p.r), dy = Math.max(0, p.t - box.b, box.t - p.b);
      if (dx === 0 && dy === 0) continue;
      const g = Math.max(dx, dy);
      if (best === null || g < best) best = g;
    }
    // Farther than NEAREST px, the icon and the words are not a pair: a row's end, a logo beside a menu.
    if (best !== null && best <= NEAREST) out.push({name: L.name(el), gap: best});
  }
  return out;
}"""


def measure(page, run):
    layoutlib.load(page)
    n = 0
    for i in page.evaluate(READ):
        result = judge(i["gap"], MAX_GAP, NEAR_BY, higher_is_better=False)
        if result != "pass" and n < MAX_FINDINGS:
            n += 1
            yield Finding(LINE, result, {"page": run.label, "element": i["name"]},
                          f"{layoutlib.num(i['gap'])} px from its text", LIMIT)
