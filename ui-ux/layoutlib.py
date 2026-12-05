"""What the page checks for spacing and type share: a reader for the boxes
and the text on a page.

No Playwright import here: a check calls these inside its own `measure`, with
the page the probe gave it.

A gap is measured from one visible edge to the next, not from a hidden box
(line J12). A box's visible edge is its border box when it shows an edge: a
border, a background, a shadow, or a part drawn by the browser (an image, a
field, a button). Otherwise it is the union of what it holds that shows: its
text, as drawn, and the visible edges of its children. Text's edge is its
line box: each drawn line, as tall as its line height, as a design tool
shows a text box. So a paragraph's edge is its first line's top and its last
line's bottom, not its margin box or a wrapper's padding.
"""
from __future__ import annotations

from collections import Counter

# Put once in the page as window.__lay.
LIB = r"""(() => {
  if (window.__lay) return;
  const DRAWN = new Set(['IMG', 'SVG', 'VIDEO', 'CANVAS', 'INPUT', 'SELECT', 'TEXTAREA', 'BUTTON', 'HR',
                         'IFRAME', 'PICTURE', 'OBJECT', 'EMBED', 'METER', 'PROGRESS']);
  const clear = (c) => !c || c === 'transparent' || /rgba\([^)]*,\s*0\)$/.test(c);
  const shown = (el) => {
    for (let up = el; up && up.nodeType === 1; up = up.parentElement) {
      const s = getComputedStyle(up);
      if (s.display === 'none' || s.visibility === 'hidden' || s.opacity === '0') return false;
    }
    return true;
  };
  const hasEdge = (el) => {
    if (DRAWN.has(el.tagName.toUpperCase())) return true;
    const s = getComputedStyle(el);
    for (const side of ['Top', 'Right', 'Bottom', 'Left'])
      if (parseFloat(s['border' + side + 'Width']) > 0 && s['border' + side + 'Style'] !== 'none'
          && !clear(s['border' + side + 'Color'])) return true;
    return !clear(s.backgroundColor) || s.backgroundImage !== 'none' || s.boxShadow !== 'none';
  };
  const join = (a, b) => !a ? b : !b ? a :
    {l: Math.min(a.l, b.l), t: Math.min(a.t, b.t), r: Math.max(a.r, b.r), b: Math.max(a.b, b.b)};
  const rect = (r) => ({l: r.left + scrollX, t: r.top + scrollY, r: r.right + scrollX, b: r.bottom + scrollY});
  // The line height of a font with line-height: normal, measured once per font.
  const normals = new Map();
  const normal = (s) => {
    const key = s.fontStyle + ' ' + s.fontWeight + ' ' + s.fontSize + ' ' + s.fontFamily;
    if (!normals.has(key)) {
      const d = document.createElement('div');
      d.style.cssText = 'position:absolute;visibility:hidden;line-height:normal;white-space:nowrap;'
        + 'font:' + s.fontStyle + ' ' + s.fontWeight + ' ' + s.fontSize + ' ' + s.fontFamily;
      d.textContent = 'Hg';
      document.body.appendChild(d);
      normals.set(key, d.getBoundingClientRect().height);
      d.remove();
    }
    return normals.get(key);
  };
  const lineHeight = (s) => s.lineHeight === 'normal' ? normal(s) : parseFloat(s.lineHeight);
  // How far a font's line box reaches above and below its drawn glyphs, at
  // one line height: measured once per font and line height on a hidden line.
  const reach = new Map();
  const offsets = (s, lh) => {
    const key = s.fontStyle + ' ' + s.fontWeight + ' ' + s.fontSize + ' ' + s.fontFamily + ' ' + lh;
    if (!reach.has(key)) {
      const d = document.createElement('div');
      d.style.cssText = 'position:absolute;top:0;left:0;visibility:hidden;white-space:nowrap;padding:0;border:0;'
        + 'line-height:' + lh + 'px;font:' + s.fontStyle + ' ' + s.fontWeight + ' ' + s.fontSize + ' ' + s.fontFamily;
      d.style.lineHeight = lh + 'px';
      d.textContent = 'Hg';
      document.body.appendChild(d);
      const box = d.getBoundingClientRect();
      const range = document.createRange();
      range.selectNodeContents(d);
      const g = range.getClientRects()[0];
      reach.set(key, g ? [g.top - box.top, box.bottom - g.bottom] : [0, 0]);
      d.remove();
    }
    return reach.get(key);
  };
  // A text's visible box: each drawn line, as tall as its line height (the
  // line box a design tool shows), not the glyphs' own height.
  const textBox = (node) => {
    if (!node.textContent.trim() || !node.parentElement) return null;
    const s = getComputedStyle(node.parentElement);
    const [up, down] = offsets(s, lineHeight(s));
    const range = document.createRange();
    range.selectNodeContents(node);
    let out = null;
    for (const r of range.getClientRects()) {
      if (r.width <= 0 || r.height <= 0) continue;
      const b = rect(r);
      out = join(out, {l: b.l, t: b.t - up, r: b.r, b: b.b + down});
    }
    return out;
  };
  // The visible box of an element, or null when nothing of it shows.
  const vbox = (el, depth = 0) => {
    if (!el || el.nodeType !== 1 || !shown(el)) return null;
    const r = el.getBoundingClientRect();
    if (hasEdge(el)) return (r.width > 0 && r.height > 0) ? rect(r) : null;
    if (depth > 40) return null;
    let out = null;
    for (const k of el.childNodes) {
      if (k.nodeType === 3) out = join(out, textBox(k));
      else if (k.nodeType === 1) out = join(out, vbox(k, depth + 1));
    }
    return out;
  };
  const name = (el) => {
    let n = el.tagName.toLowerCase();
    if (el.id) return n + '#' + el.id;
    const cls = [...el.classList].slice(0, 2);
    if (cls.length) n += '.' + cls.join('.');
    const t = (el.getAttribute('aria-label') || el.innerText || el.value || '').trim().replace(/\s+/g, ' ').slice(0, 24);
    return t ? n + ' "' + t + '"' : n;
  };
  // Each element that holds text of its own, with how that text is set.
  const texts = () => {
    const out = [];
    const walk = document.createTreeWalker(document.body || document.documentElement, NodeFilter.SHOW_ELEMENT);
    for (let el = walk.currentNode; el; el = walk.nextNode()) {
      if (['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE', 'SVG'].includes(el.tagName.toUpperCase())) continue;
      if (el.closest('svg')) continue;   // a chart label or a logo drawn in an svg is a picture
      const own = ownText(el);
      if (!own || !shown(el)) continue;
      const box = (() => { let b = null; for (const k of el.childNodes) if (k.nodeType === 3) b = join(b, textBox(k)); return b; })();
      if (!box) continue;
      const s = getComputedStyle(el);
      const size = parseFloat(s.fontSize);
      const lh = lineHeight(s);
      const ls = s.letterSpacing === 'normal' ? 0 : parseFloat(s.letterSpacing);
      const lines = Math.max(1, Math.round((box.b - box.t) / (lh || size * 1.2)));  // line boxes, so exact
      const tag = el.tagName.toLowerCase();
      const role = el.getAttribute('role') || '';
      // Words in a heading count as the heading's, even inside a span in it.
      const heading = !!el.closest('h1, h2, h3, h4, h5, h6, [role=heading]');
      const button = tag === 'button' || role === 'button' || (tag === 'input' && /^(button|submit|reset)$/.test(el.type))
        || !!el.closest('button, [role=button]');
      out.push({
        element: name(el), tag, role, text: own.slice(0, 200), chars: own.length,
        size, line_height: lh, ratio: lh / size, letter_px: ls, letter_em: ls / size,
        weight: parseFloat(s.fontWeight) || 400, transform: s.textTransform,
        heading, button, link: !!el.closest('a[href]'),
        reading: !heading && !button && /^(p|li|dd|blockquote|figcaption|td|div|span|article|section)$/.test(tag) && own.length >= 80,
        lines, box,
      });
    }
    return out;
  };
  // The words an element holds of its own (its text nodes, not its children's).
  const ownText = (el) => {
    let own = '';
    for (const k of el.childNodes) if (k.nodeType === 3) own += k.textContent;
    return own.replace(/\s+/g, ' ').trim();
  };
  const drawn = (el) => DRAWN.has(el.tagName.toUpperCase());
  // Whether a box spreads its parts apart (justify-content space-between,
  // space-around or space-evenly, or a part with an auto side margin): the
  // space between them is then what is left over, not a gap anyone set. A
  // used margin is a number, so an auto margin is read from the style rules.
  const autoSide = (st) => st && (st.marginLeft === 'auto' || st.marginRight === 'auto'
    || st.marginInlineStart === 'auto' || st.marginInlineEnd === 'auto');
  const autoMargin = (k) => {
    if (autoSide(k.style)) return true;
    for (const sheet of document.styleSheets) {
      let rules;
      try { rules = sheet.cssRules; } catch (e) { continue; }   // a sheet the page cannot read
      for (const rule of rules)
        try { if (rule.style && rule.selectorText && k.matches(rule.selectorText) && autoSide(rule.style)) return true; }
        catch (e) { /* a selector this browser cannot match */ }
    }
    return false;
  };
  const spreads = new Map();
  const spread = (el) => {
    if (!spreads.has(el)) {
      const s = getComputedStyle(el);
      spreads.set(el, /^space-(between|around|evenly)$/.test(s.justifyContent) || [...el.children].some(autoMargin));
    }
    return spreads.get(el);
  };
  window.__lay = {shown, hasEdge, vbox, textBox, name, texts, lineHeight, join, clear, drawn, ownText, spread, DRAWN};
})()"""


def load(page) -> None:
    """Puts the reader in the page, once."""
    page.evaluate(LIB)


def texts(page) -> list[dict]:
    """Each element that holds text of its own: its name, size, line height (px
    and as a ratio of the size), letter space (px and em), weight, text
    transform, whether it is a heading, a button, a link or reading text (80
    characters or more of running text), its line count and its drawn box."""
    load(page)
    return page.evaluate("window.__lay.texts()")


def body_size(found: list[dict]) -> float | None:
    """The body text size: the size most characters are set in, outside
    headings and buttons. None when the page holds no such text."""
    count: Counter = Counter()
    for t in found:
        if not t["heading"] and not t["button"]:
            count[round(t["size"], 1)] += t["chars"]
    return count.most_common(1)[0][0] if count else None


def gap(a: dict, b: dict) -> float:
    """The space between two boxes: across, down, or corner to corner as the
    larger of the two (so two boxes side by side are read across)."""
    dx = max(0.0, b["l"] - a["r"], a["l"] - b["r"])
    dy = max(0.0, b["t"] - a["b"], a["t"] - b["b"])
    return max(dx, dy)


def num(v: float) -> str:
    return f"{round(v, 1):g}"
