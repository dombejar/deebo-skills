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
import time

# How many parts a check presses or opens on one page, at most.
MAX_PARTS = 12
# The longest wait for motions to end after a tap, in ms.
SETTLE_MS = 2500
# The most time one check spends tapping or pressing on one page, in seconds.
# Parts past it are left out, so a page that never settles does not hang the run.
BUDGET_S = 40
# How long explore() watches the page with no tap, to learn the motion it runs on its own.
AMBIENT_MS = 800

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
  // While a press is held, no click reaches the page: a press must change nothing.
  window.addEventListener('click', (e) => {
    if (window.__uiux.block) { e.stopImmediatePropagation(); e.preventDefault(); }
  }, true);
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
    if (r.right <= 0 || r.left >= document.documentElement.clientWidth) continue;  // off to the side, as a closed drawer
    let shown = true;
    for (let up = el; up; up = up.parentElement) {
      const s = getComputedStyle(up);
      if (s.opacity === '0' || s.pointerEvents === 'none') { shown = false; break; }
    }
    if (!shown) continue;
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

# A point on the page that is on no part a person taps, for the pointer to
# rest on or for a tap on a backdrop. Null when every candidate is on a part.
REST_POINT = r"""() => {
  const q = 'a[href], button, input, select, textarea, summary, label, [role=button], [role=link], '
    + '[role=menuitem], [role=tab], [role=checkbox], [role=switch], [aria-expanded], [aria-haspopup]';
  const w = document.documentElement.clientWidth, h = innerHeight;
  for (const [x, y] of [[1, 1], [w - 2, 1], [1, h - 2], [w - 2, h - 2], [w / 2, h - 2], [w / 2, 1],
                        [1, h / 2], [w - 2, h / 2]]) {
    const el = document.elementFromPoint(x, y);
    if (!el || !el.closest(q)) return [x, y];
  }
  return null;
}"""

# Whether a press at the part's center lands on the part, not on something over it.
HITS = r"""([key, x, y]) => {
  const el = document.querySelector('[data-uiux-n="' + key + '"]');
  const hit = document.elementFromPoint(x, y);
  return !!(el && hit && (hit === el || el.contains(hit)));
}"""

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


def rest_point(page):
    return page.evaluate(REST_POINT)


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
    go. No click reaches the page while the press is held. Returns (look
    before, look while pressed), or None when the part cannot be pressed: it
    is covered, or the pointer has no free point to slide off to. With `n`,
    the motions of the press itself are logged under mark n: not the hover
    before it, nor the release after it."""
    loc = locate(page, key)
    try:
        loc.scroll_into_view_if_needed(timeout=2000)
        box = loc.bounding_box()
    except Exception:
        return None
    off = rest_point(page)
    if not box or not off:
        return None
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    if not page.evaluate(HITS, [key, x, y]):
        return None
    page.mouse.move(x, y)
    settle(page)                       # a hover look settles first, so it is not taken for the press
    before = look(page, key)
    page.evaluate("window.__uiux.block = true")
    try:
        if n is not None:
            mark(page, n)
        page.mouse.down()
        page.wait_for_timeout(60)
        settle(page)
        during = look(page, key)
        page.evaluate("window.__uiux.record()")
        mark(page, -1)                 # the release is not the press
        page.mouse.move(*off)          # slide off
        page.mouse.up()
        settle(page)
    finally:
        try:
            page.evaluate("window.__uiux.block = false")
        except Exception:
            pass
    return before, during


def _sig(entry: dict) -> tuple:
    return entry["element"], tuple(sorted(entry["props"]))


def _is_press(entry: dict, key: str) -> bool:
    return entry["key"] == key or (entry["inside"] == key and entry["tag"] in PRESS_TAGS)


def _rest(page) -> None:
    """Moves the pointer off the last part and lets its hover look end, so
    that motion is not taken for what the next tap opens."""
    off = rest_point(page)
    if off:
        page.mouse.move(*off)
        settle(page)


def _hover(page, key: str) -> None:
    """Brings the pointer onto a part before its tap is marked, so a hover
    look on the part or on a card around it is not taken for what it opened."""
    try:
        locate(page, key).hover(timeout=2000)
    except Exception:
        return
    settle(page)


def explore(page, run, close: bool = False) -> dict:
    """Opens each part a person taps, and closes it again when `close`.

    Returns {"load": [motions at load], "steps": [{"part", "press", "open", "close"}]},
    where each motion is a recorder entry. A motion on the tapped part itself,
    or on a small part inside it (PRESS_TAGS), is its press, kept apart in
    "press". When a second tap cannot close what opened, it presses Escape,
    then taps a point on no part (rest_point), as on a backdrop. Motion the
    page runs on its own, seen in AMBIENT_MS with no tap, is left out of each step. A hover look
    is let run before each tap is marked. It stops tapping after BUDGET_S.
    """
    start(page)
    home = page.url
    out = {"load": log(page, 0), "steps": []}
    # Motion the page runs on its own (a carousel, a ticker) is not what a tap opened.
    mark(page, -3)
    page.wait_for_timeout(AMBIENT_MS)
    settle(page)
    ambient = {_sig(e) for e in log(page, -3)}
    found = parts(page)
    n = 1
    began = time.monotonic()
    for p in found:
        if p["submits"]:
            continue
        if time.monotonic() - began > BUDGET_S:
            break
        _rest(page)
        _hover(page, p["key"])
        mark(page, n)
        if not tap(page, p["key"], home):
            continue
        opened = [e for e in log(page, n) if _sig(e) not in ambient]
        step = {"part": p, "press": [e for e in opened if _is_press(e, p["key"])],
                "open": [e for e in opened if not _is_press(e, p["key"])], "close": []}
        n += 1
        if close and step["open"]:
            _rest(page)
            _hover(page, p["key"])
            mark(page, n)
            if tap(page, p["key"], home) is False:
                page.keyboard.press("Escape")
                settle(page)
            if not log(page, n):
                # A menu closed by a backdrop over its opener: tap the backdrop.
                spot = rest_point(page)
                if spot:
                    page.mouse.click(*spot)
                    settle(page)
                if page.url.split("#")[0] != home.split("#")[0]:
                    page.goto(home, wait_until="load")
                    settle(page)
                    parts(page)
            step["close"] = [e for e in log(page, n) if not _is_press(e, p["key"]) and _sig(e) not in ambient]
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


# --- keys and focus (ticket 193) ------------------------------------------------
# What the keyboard checks share: press Tab and read where the focus went, name
# a part as the other checks do, and say whether a part can be seen.

# The most Tab presses a check makes on one page.
MAX_TABS = 40

# Names a part the way probe_kit names a button: tag#id or tag.class, then its words.
KEY_NAME = r"""
function uiuxKeyName(el) {
  if (!el || !el.tagName) return '';
  let name = el.tagName.toLowerCase();
  if (el.id) name += '#' + el.id;
  else if (el.classList && el.classList.length) name += '.' + [...el.classList].slice(0, 2).join('.');
  const text = (el.getAttribute('aria-label') || el.innerText || el.value || '')
    .trim().replace(/\s+/g, ' ').slice(0, 30);
  return text ? name + ' "' + text + '"' : name;
}
function uiuxShown(el) {
  if (!el || !el.isConnected) return false;
  for (let up = el; up && up.nodeType === 1; up = up.parentElement) {
    const s = getComputedStyle(up);
    if (s.display === 'none' || s.visibility === 'hidden' || s.opacity === '0') return false;
  }
  const r = el.getBoundingClientRect();
  return r.width > 0 && r.height > 0;
}
"""

FOCUSED = r"""() => {
""" + KEY_NAME + r"""
  const el = document.activeElement;
  if (!el || el === document.body || el === document.documentElement) return null;
  if (!el.hasAttribute('data-uiux-f')) el.setAttribute('data-uiux-f', String(document.querySelectorAll('[data-uiux-f]').length + 1));
  const r = el.getBoundingClientRect();
  return {key: el.getAttribute('data-uiux-f'), name: uiuxKeyName(el), tag: el.tagName.toLowerCase(),
          x: r.x, y: r.y, w: r.width, h: r.height};
}"""


def focused(page) -> dict | None:
    """The part that has the focus: {key, name, tag, x, y, w, h}, or None on the page itself.
    Each focused part gets a data-uiux-f key, so a check can find it again."""
    return page.evaluate(FOCUSED)


def find_focused(page, key: str):
    """A focused part found again by its key, as a Playwright element, or None."""
    return page.query_selector('[data-uiux-f="%s"]' % key)


def tab(page, back: bool = False) -> dict | None:
    """Presses Tab (Shift+Tab with back) and returns the part that took the focus."""
    page.keyboard.press("Shift+Tab" if back else "Tab")
    return focused(page)


def tab_stops(page, most: int = MAX_TABS) -> list[dict]:
    """Each part Tab stops on from the top of the page, in order, until the focus
    comes back to a part it met before or leaves the page. At most `most` presses."""
    page.evaluate("() => { if (document.activeElement) document.activeElement.blur(); window.scrollTo(0, 0); }")
    stops, seen = [], set()
    for _ in range(most):
        f = tab(page)
        if f is None or f["key"] in seen:
            break
        seen.add(f["key"])
        stops.append(f)
    return stops


def rgba(text: str) -> tuple[float, float, float, float] | None:
    """A computed color, such as "rgb(26, 79, 138)" or "rgba(0, 0, 0, 0.5)", as (r, g, b, a). None for others."""
    m = re.match(r"rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)(?:\s*[,/]\s*([\d.]+%?))?\s*\)", text or "")
    if not m:
        return None
    a = m.group(4)
    alpha = 1.0 if a is None else (float(a[:-1]) / 100 if a.endswith("%") else float(a))
    return float(m.group(1)), float(m.group(2)), float(m.group(3)), alpha


def contrast(fore: tuple, back: tuple) -> float:
    """The contrast of two colors, from 1 to 21. A see-through front color is laid on the back one first."""
    a = fore[3] if len(fore) > 3 else 1.0
    f = [fore[i] * a + back[i] * (1 - a) for i in range(3)]

    def lum(c):
        ch = [v / 255 for v in c[:3]]
        ch = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in ch]
        return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]

    hi, lo = sorted((lum(f), lum(back)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


# The first color with some paint behind a part: its own parents' backgrounds, or white.
BACKDROP = r"""(key) => {
  let el = document.querySelector('[data-uiux-f="' + key + '"]');
  for (el = el && el.parentElement; el; el = el.parentElement) {
    const c = getComputedStyle(el).backgroundColor;
    const m = c.match(/[\d.]+/g);
    if (m && (m.length < 4 || parseFloat(m[3]) > 0)) return c;
  }
  return 'rgb(255, 255, 255)';
}"""


# Hover notes: each part whose aria-describedby names a role="tooltip" element.
HOVER_NOTES = r"""() => {
""" + KEY_NAME + r"""
  const out = [];
  for (const el of document.querySelectorAll('[aria-describedby]')) {
    const tip = (el.getAttribute('aria-describedby') || '').split(/\s+/).map(id => document.getElementById(id))
      .find(t => t && t.getAttribute('role') === 'tooltip');
    if (!tip || !uiuxShown(el)) continue;
    if (!el.hasAttribute('data-uiux-h')) el.setAttribute('data-uiux-h', String(out.length + 1));
    out.push({key: el.getAttribute('data-uiux-h'), tip: tip.id, name: uiuxKeyName(el)});
  }
  return out;
}"""

NOTE_SHOWN = r"""(id) => {
""" + KEY_NAME + r"""
  return uiuxShown(document.getElementById(id));
}"""


def hover_notes(page) -> list[dict]:
    """Each part with a hover note: {key, tip (the note's id), name}. The part gets a data-uiux-h key."""
    return page.evaluate(HOVER_NOTES)


def note_shown(page, tip: str) -> bool:
    return page.evaluate(NOTE_SHOWN, tip)


def wait_note(page, tip: str, most_ms: int = 1500) -> float | None:
    """How long, in ms, until the note shows; None when it does not show in `most_ms`."""
    start = time.monotonic()
    while (time.monotonic() - start) * 1000 < most_ms:
        if note_shown(page, tip):
            return (time.monotonic() - start) * 1000
        page.wait_for_timeout(20)
    return None


# A page wider than its view: how far it scrolls sideways, and the part that pushes it out
# (the first part past the edge whose parent is not, and that no box clips or scrolls).
SIDEWAYS = r"""() => {
""" + KEY_NAME + r"""
  const root = document.scrollingElement || document.documentElement;
  const cw = root.clientWidth, over = root.scrollWidth - cw;
  if (over <= 1) return null;
  const clips = (el) => {
    for (let up = el.parentElement; up && up !== document.body && up !== document.documentElement; up = up.parentElement)
      if (getComputedStyle(up).overflowX !== 'visible') return true;
    return false;
  };
  for (const el of document.body.querySelectorAll('*')) {
    const r = el.getBoundingClientRect();
    if (r.right <= cw + 1 || r.width === 0 || clips(el)) continue;
    const p = el.parentElement && el.parentElement.getBoundingClientRect();
    if (p && p.right > cw + 1 && el.parentElement !== document.body) continue;
    return {over: over, name: uiuxKeyName(el).split(' "')[0]};
  }
  return {over: over, name: 'body'};
}"""


def sideways(page, width: int, height: int) -> dict | None:
    """Lays the page out at this size and returns {over, name} when it scrolls sideways, else None."""
    page.set_viewport_size({"width": width, "height": height})
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    return page.evaluate(SIDEWAYS)
