"""What the page checks for touch and motion share: a recorder for every
motion a page runs, the parts a person taps, and a way to press or open each.

No Playwright import here: a check calls these inside its own `measure`, with
the page the probe gave it. Each check gets a fresh page of its own.

The recorder reads the browser's own list of running animations, so it sees
CSS transitions, CSS animations and the Web Animations API (most motion
libraries use it). It reads each motion's declared time, not a stopwatch, so
the numbers do not depend on a slow machine. A motion a script draws frame by
frame (requestAnimationFrame) is not seen.
"""
from __future__ import annotations

import math
import re

# How many parts a check presses or opens on one page, at most.
MAX_PARTS = 12
# The longest wait for motions to end after a tap, in ms.
SETTLE_MS = 2500

# Records each motion once, as it starts. `mark` says which step started it.
RECORDER = r"""(() => {
  if (window.__uiux) return;
  const log = [];
  const seen = new WeakSet();
  window.__uiux = {log, mark: 0};
  const name = (el) => {
    if (!el || !el.tagName) return '';
    let n = el.tagName.toLowerCase();
    if (el.id) return n + '#' + el.id;
    const cls = [...el.classList].filter(c => !c.startsWith('uiux-')).slice(0, 2);
    return cls.length ? n + '.' + cls.join('.') : n;
  };
  const record = () => {
    for (const a of document.getAnimations()) {
      if (seen.has(a)) continue;
      seen.add(a);
      try {
        const eff = a.effect;
        if (!eff) continue;
        const t = eff.getComputedTiming();
        const el = eff.target;
        const props = new Set();
        for (const k of eff.getKeyframes())
          for (const p of Object.keys(k))
            if (!['offset', 'computedOffset', 'easing', 'composite'].includes(p)) props.add(p);
        if (a.transitionProperty) props.add(a.transitionProperty);
        log.push({
          mark: window.__uiux.mark,
          kind: a.constructor.name,
          element: name(el) + (eff.pseudoElement || ''),
          key: el && el.getAttribute ? (el.getAttribute('data-uiux-n') || '') : '',
          inside: el && el.closest ? (el.closest('[data-uiux-n]') || {getAttribute: () => ''}).getAttribute('data-uiux-n') || '' : '',
          classes: el && el.classList ? [...el.classList].join(' ') : '',
          role: el && el.getAttribute ? (el.getAttribute('role') || '') : '',
          tag: el && el.tagName ? el.tagName.toLowerCase() : '',
          props: [...props],
          duration: typeof t.duration === 'number' ? t.duration : 0,
          infinite: t.iterations === Infinity,
        });
      } catch (e) { /* a motion that cannot be read is left out */ }
    }
  };
  window.__uiux.record = record;
  document.addEventListener('transitionrun', record, true);
  document.addEventListener('animationstart', record, true);
  const animate = Element.prototype.animate;
  Element.prototype.animate = function (...args) {
    const a = animate.apply(this, args);
    try { record(); } catch (e) {}
    return a;
  };
})()"""

# Marks each part a person taps with data-uiux-n and returns them in page
# order. Links are left out, as in H1 and the H4 scan: a link is not a button.
PARTS = r"""(max) => {
  const q = 'button, [role=button], input[type=button], input[type=submit], input[type=reset], summary, [aria-expanded], [aria-haspopup]';
  const out = [];
  let n = 0;
  for (const el of document.querySelectorAll(q)) {
    if (out.length >= max) break;
    if (el.disabled || el.getAttribute('aria-disabled') === 'true') continue;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    const r = el.getBoundingClientRect();
    if (r.width <= 1 || r.height <= 1) continue;
    n += 1;
    el.setAttribute('data-uiux-n', String(n));
    let name = el.tagName.toLowerCase();
    if (el.id) name += '#' + el.id;
    else if (el.classList.length) name += '.' + [...el.classList].slice(0, 2).join('.');
    const text = (el.getAttribute('aria-label') || el.innerText || el.value || '').trim().replace(/\s+/g, ' ').slice(0, 30);
    // A button that submits a form would leave the page.
    const submits = (el.tagName === 'BUTTON' && el.form && (el.getAttribute('type') || 'submit') === 'submit')
      || (el.tagName === 'INPUT' && el.type === 'submit');
    out.push({key: String(n), name: name + (text ? ' "' + text + '"' : ''), submits});
  }
  return out;
}"""

# The look of a part, and the size of the first few parts inside it (a
# pressed look may scale a child, as `.btn:active span`).
LOOK = r"""(key) => {
  const el = document.querySelector('[data-uiux-n="' + key + '"]');
  if (!el) return null;
  const cs = getComputedStyle(el);
  const out = {};
  for (const p of ['transform', 'scale', 'opacity', 'background-color', 'background-image', 'box-shadow',
                   'filter', 'color', 'border-color', 'outline-color', 'translate'])
    out[p] = cs.getPropertyValue(p);
  out.kids = [...el.querySelectorAll('*')].slice(0, 8).map(k => {
    const ks = getComputedStyle(k);
    return {transform: ks.transform, scale: ks.scale};
  });
  return out;
}"""

# A motion on one of these inside a tapped part is the part's own press look
# (an icon or a label that scales); one on any other element inside it, such
# as a submenu the part holds, is what the tap opened.
PRESS_TAGS = {"span", "svg", "path", "g", "img", "picture", "i", "b", "strong", "em", "small", "label"}

SETTLED = r"""() => !document.getAnimations().some(a => {
  if (a.playState !== 'running') return false;
  const t = a.effect && a.effect.getComputedTiming();
  return t && isFinite(t.endTime);
})"""


def start(page) -> None:
    """Puts the recorder in the page and opens it again, so motions at load are seen too."""
    page.add_init_script(RECORDER)
    page.reload(wait_until="load")
    settle(page)


def settle(page) -> None:
    page.wait_for_timeout(60)   # a transition starts on the next frame
    try:
        page.wait_for_function(SETTLED, timeout=SETTLE_MS)
    except Exception:
        pass   # a motion that never ends: the log already holds its start


def mark(page, n: int) -> None:
    page.evaluate(f"window.__uiux.mark = {int(n)}")


def log(page, n: int | None = None) -> list[dict]:
    page.evaluate("window.__uiux.record()")
    entries = page.evaluate("window.__uiux.log")
    return [e for e in entries if n is None or e["mark"] == n]


def parts(page, limit: int = MAX_PARTS) -> list[dict]:
    return page.evaluate(PARTS, limit)


def locate(page, key: str):
    return page.locator(f'[data-uiux-n="{key}"]').first


def look(page, key: str):
    return page.evaluate(LOOK, key)


def kebab(prop: str) -> str:
    return re.sub(r"([a-z])([A-Z])", r"\1-\2", prop).lower()


def props_of(entry: dict) -> list[str]:
    return sorted({kebab(p) for p in entry["props"]})


def motion_text(entry: dict) -> str:
    """Such as "div.menu height 600ms"."""
    return f"{entry['element']} {', '.join(props_of(entry))} {entry['duration']:g}ms"


def tap(page, key: str, home: str) -> bool:
    """Taps one part like a person. Returns False when it could not be tapped.
    If the tap left the page, the page opens again and the parts are marked again."""
    try:
        locate(page, key).click(timeout=2000)
    except Exception:
        return False
    settle(page)
    if page.url.split("#")[0] != home.split("#")[0]:
        page.goto(home, wait_until="load")
        settle(page)
        parts(page)
    return True


def press(page, key: str, n: int | None = None):
    """Holds a press on one part, reads its look, then slides off before letting
    go, so no click happens. Returns (look before, look while pressed), or None.
    With `n`, the motions of the press itself (not the hover before it) are
    logged under mark n."""
    loc = locate(page, key)
    try:
        loc.scroll_into_view_if_needed(timeout=2000)
        box = loc.bounding_box()
    except Exception:
        return None
    if not box:
        return None
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    settle(page)                       # a hover look settles first, so it is not taken for the press
    before = look(page, key)
    if n is not None:
        mark(page, n)
    page.mouse.down()
    page.wait_for_timeout(60)
    settle(page)
    during = look(page, key)
    page.mouse.move(1, 1)              # slide off: no click
    page.mouse.up()
    settle(page)
    return before, during


def _is_press(entry: dict, key: str) -> bool:
    return entry["key"] == key or (entry["inside"] == key and entry["tag"] in PRESS_TAGS)


def _rest(page) -> None:
    """Moves the pointer off the last part and lets its hover look end, so
    that motion is not taken for what the next tap opens."""
    page.mouse.move(1, 1)
    settle(page)


def explore(page, run, close: bool = False) -> dict:
    """Opens each part a person taps, and closes it again when `close`.

    Returns {"load": [motions at load], "steps": [{"part", "press", "open", "close"}]},
    where each motion is a recorder entry. A motion on the tapped part itself,
    or on a small part inside it (PRESS_TAGS), is its press, kept apart in
    "press". When a second tap cannot close what opened, it presses Escape,
    then taps the page's top left corner, as on a backdrop.
    """
    start(page)
    home = page.url
    out = {"load": log(page, 0), "steps": []}
    found = parts(page)
    n = 1
    for p in found:
        if p["submits"]:
            continue
        _rest(page)
        mark(page, n)
        if not tap(page, p["key"], home):
            continue
        opened = log(page, n)
        step = {"part": p, "press": [e for e in opened if _is_press(e, p["key"])],
                "open": [e for e in opened if not _is_press(e, p["key"])], "close": []}
        n += 1
        if close and step["open"]:
            _rest(page)
            mark(page, n)
            if tap(page, p["key"], home) is False:
                page.keyboard.press("Escape")
                settle(page)
            if not log(page, n):
                # A menu closed by a backdrop over its opener: tap the backdrop.
                page.mouse.click(2, 2)
                settle(page)
                if page.url.split("#")[0] != home.split("#")[0]:
                    page.goto(home, wait_until="load")
                    settle(page)
                    parts(page)
            step["close"] = [e for e in log(page, n) if not _is_press(e, p["key"])]
            n += 1
        out["steps"].append(step)
    return out


def kid_ratio(before: dict, during: dict) -> float:
    """How much the first part inside a pressed part that changed size grew or shrank, or 1."""
    for a, b in zip(before.get("kids", []), during.get("kids", [])):
        r = round(scale_of(b) / (scale_of(a) or 1), 3)
        if r != 1:
            return r
    return 1.0


def scale_of(seen: dict) -> float:
    """The size a part is drawn at, from its look: its transform times its scale."""
    s = 1.0
    m = re.match(r"matrix(3d)?\(([^)]*)\)", (seen.get("transform") or "none").strip())
    if m:
        v = [float(x) for x in m.group(2).split(",")]
        s *= math.hypot(v[0], v[1])
    words = (seen.get("scale") or "none").split()
    if words and words[0] != "none":
        try:
            s *= float(words[0].rstrip("%")) / (100 if words[0].endswith("%") else 1)
        except ValueError:
            pass
    return s


def timed(entries: list[dict]) -> list[dict]:
    """The motions that end: a spinner's endless turn and a 0 ms change are left out."""
    return [e for e in entries if not e["infinite"] and e["duration"] > 0]


def motions(found: dict, press: bool = False):
    """Each motion explore() saw that ends, as (entry, when): "at load" or
    "after tapping <part>". The press motions on a tapped part are left out
    unless `press`."""
    for e in timed(found["load"]):
        yield e, "at load"
    for step in found["steps"]:
        for e in timed(step["open"] + (step["press"] if press else [])):
            yield e, f"after tapping {step['part']['name']}"
