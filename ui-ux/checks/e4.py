"""Line E4: no text runs out of its box. Numbers and dates are never cut.

The probe reads each shown part that holds text of its own. Text that is drawn
past the edge of its part, where the part does not clip it, runs out of its box.
A number or a date (text with a digit and no letters, or a date with a month's
name) in a part that clips it, as an ellipsis does, is cut. Other text may end
in an ellipsis. A part with a scroll bar, one hidden for screen readers, or one
whose words are pushed far off it (text-indent, as a logo does) is left out.
It taps and presses nothing, and writes are blocked.
"""
from __future__ import annotations

from probelib import KEY_NAME, block_writes
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "E4"
HOUSE = house_result(LINE)
LIMIT = "text stays in its box; a number or date is never cut"

TEXTS = r"""() => {
""" + KEY_NAME + r"""
  const MONTH = /\b(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\b/i;
  const numberish = (t) => /^[^\p{L}]*\d[^\p{L}]*$/u.test(t) || (/\d/.test(t) && MONTH.test(t) && t.length <= 30);
  const out = [];
  for (const el of document.querySelectorAll('body *')) {
    if (out.length >= 8) break;
    if (['SCRIPT', 'STYLE', 'NOSCRIPT', 'SVG', 'svg', 'OPTION', 'TEXTAREA', 'INPUT', 'SELECT'].includes(el.tagName)) continue;
    const own = [...el.childNodes].filter(n => n.nodeType === 3 && n.textContent.trim());
    if (!own.length || !uiuxShown(el)) continue;
    const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
    if (r.width <= 2 || r.height <= 2) continue;   // hidden for screen readers
    if (['auto', 'scroll'].includes(cs.overflowX) || ['auto', 'scroll'].includes(cs.overflowY)) continue;
    const text = own.map(n => n.textContent).join(' ').trim().replace(/\s+/g, ' ');
    const clipsX = cs.overflowX !== 'visible', clipsY = cs.overflowY !== 'visible';
    let right = -Infinity, bottom = -Infinity, left = Infinity;
    for (const n of own) {
      const range = document.createRange();
      range.selectNodeContents(n);
      for (const b of range.getClientRects()) if (b.width > 0) {
        right = Math.max(right, b.right); bottom = Math.max(bottom, b.bottom); left = Math.min(left, b.left); }
    }
    // the box's own text past its inner edge: a wider child inside it is not its text
    const inRight = r.right - parseFloat(cs.borderRightWidth) - parseFloat(cs.paddingRight) + 1;
    const ownCut = (clipsX && right > inRight) || (clipsY && !el.children.length && el.scrollHeight > el.clientHeight + 1);
    if (ownCut && numberish(text)) { out.push({name: uiuxKeyName(el), what: 'a number or date is cut', text}); continue; }
    if (cs.display === 'inline' || clipsX || clipsY || Math.abs(parseFloat(cs.textIndent) || 0) > 999) continue;
    const slack = parseFloat(cs.fontSize) / 2;   // a glyph's box stands above a tight line; a wrapped line is a whole line
    if (right > r.right + 1 || left < r.left - 1 || bottom > r.bottom + slack)
      out.push({name: uiuxKeyName(el), what: 'the text runs out of its box', text});
  }
  return out;
}"""


def measure(page, run):
    block_writes(page)  # it reads only; the fence is there all the same
    for t in page.evaluate(TEXTS):
        yield Finding(LINE, FAIL, {"page": run.label, "element": t["name"]}, t["what"], LIMIT)
