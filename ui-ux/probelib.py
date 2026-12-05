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
    is covered, the pointer has no free point to slide off to, or the guard
    calls it risky (see risky_part). Writes are blocked first (block_writes).
    With `n`, the motions of the press itself are logged under mark n: not
    the hover before it, nor the release after it."""
    block_writes(page)
    if risky_part(page, key):
        return None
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

    Returns {"load": [motions at load], "steps": [{"part", "press", "open", "close"}],
    "risky": [{"name", "risky"}]}, where each motion is a recorder entry.
    Writes are blocked first (block_writes). A part the guard calls risky is
    not tapped: it goes in "risky", for risky_findings, unless the project
    lists it in safe_to_tap. A motion on the tapped part itself, or on a small
    part inside it (PRESS_TAGS), is its press, kept apart in "press". When a
    second tap cannot close what opened, it presses Escape, then taps a point
    on no part (rest_point), as on a backdrop. Motion the page runs on its
    own, seen in AMBIENT_MS with no tap, is left out of each step. A hover
    look is let run before each tap is marked. It stops tapping after BUDGET_S.
    """
    block_writes(page)
    start(page)
    home = page.url
    out = {"load": log(page, 0), "steps": [], "risky": []}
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
        risky = risky_part(page, p["key"])
        if risky:
            out["risky"].append(risky)
            continue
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
    """Presses Tab (Shift+Tab with back) and returns the part that took the focus.
    Writes are blocked first (block_writes): a focus handler may save."""
    block_writes(page)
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


# --- For the checks that act on a page (ticket 194) --------------------------------
# A check that taps, types or submits asks the guard first. The guard is one
# list, ticket 189's (probe_kit.RISKY_JS), with the project's safe_to_tap.

WRITES_OK = ("GET", "HEAD", "OPTIONS")


def block_writes(page) -> None:
    """Stops every request that could change something on the app's side (any
    method but GET, HEAD or OPTIONS), for the rest of the check. A check that
    taps or submits calls it first, as a second fence behind the guard. It
    covers the page's whole context, so a popup or a new tab is fenced too.
    A second call on the same context does nothing."""
    if getattr(page.context, "_uiux_writes_blocked", False):
        return

    def handle(route):
        if route.request.method in WRITES_OK:
            route.continue_()
        else:
            route.abort()
    page.context.route("**/*", handle)
    page.context._uiux_writes_blocked = True   # only once the route is in place


def guard(loc) -> tuple[str, str]:
    """(the part's name, why it must not be tapped) for one Playwright locator
    or element. Why is "" when the tap is safe, or the project file lists
    the part in safe_to_tap. Uses ticket 189's guard: no second word list."""
    from probe_kit import NAME_JS, RISKY_JS
    from uiux_core import safe_to_tap
    got = loc.evaluate("(el) => { " + NAME_JS + RISKY_JS
                       + " return {name: uiuxName(el), risky: uiuxRisky(el)}; }")
    if got["risky"] and any(got["name"] == s or got["name"].startswith(s + " ") for s in safe_to_tap()):
        got["risky"] = ""
    return got["name"], got["risky"]


def risky_part(page, key: str) -> dict | None:
    """None when the marked part is safe to tap. Else {"name", "risky"}, and
    the part is not tapped: "risky" says why, or is "" when the guard could
    not read the part (it fails closed; risky_findings leaves those out)."""
    try:
        loc = locate(page, key)
        loc.wait_for(state="attached", timeout=2000)   # a part gone from the page costs 2 s, not 30
        name, why = guard(loc)
    except Exception:
        return {"name": key, "risky": ""}
    return {"name": name, "risky": why} if why else None


def risky_findings(line: str, run, found: dict) -> list:
    """A "not measured: risky control" finding for each part left untapped
    because the guard calls it risky, once per name."""
    from probe_kit import risky_finding
    seen, out = set(), []
    for c in found.get("risky", []):
        if c["risky"] and c["name"] not in seen:
            seen.add(c["name"])
            out.append(risky_finding(line, run, c))
    return out


def touch(loc, run) -> bool:
    """Taps a part like a person: a touch tap on a phone, a click elsewhere.
    False when it could not be tapped (gone, or covered)."""
    try:
        if run.app == "phone":
            loc.tap(timeout=2000)
        else:
            loc.click(timeout=2000)
    except Exception:
        return False
    settle(page_of(loc))
    return True


def page_of(loc):
    return loc.page if hasattr(loc, "page") else loc.owner_frame().page


# --- color, depth and shape (ticket 192) --------------------------------------
#
# LOOKS puts window.__looks in the page: colors read from computed styles, the
# background a part sits on, corners, and text lines. text_contrast() reads the
# real background from a screenshot with all text hidden, so a picture or a
# gradient behind text counts too.

LOOKS = r"""(() => {
  if (window.__looks) return;
  const cv = document.createElement('canvas'); cv.width = cv.height = 1;
  const cx = cv.getContext('2d', {willReadFrequently: true});
  const memo = new Map();
  const L = window.__looks = {};
  L.rgba = (s) => {
    if (!s || s === 'transparent' || s === 'none') return [0, 0, 0, 0];
    if (memo.has(s)) return memo.get(s);
    let out;
    const m = s.match(/^rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)(?:\s*[,/]\s*([\d.]+)(%?))?\s*\)$/);
    if (m) out = [+m[1], +m[2], +m[3], m[4] === undefined ? 1 : (m[5] ? m[4] / 100 : +m[4])];
    else {
      cx.clearRect(0, 0, 1, 1); cx.fillStyle = '#000'; cx.fillStyle = s; cx.fillRect(0, 0, 1, 1);
      const d = cx.getImageData(0, 0, 1, 1).data; out = [d[0], d[1], d[2], d[3] / 255];
    }
    memo.set(s, out); return out;
  };
  L.over = (top, under) => {
    const a = top[3] + under[3] * (1 - top[3]);
    if (!a) return [0, 0, 0, 0];
    return [0, 1, 2].map(i => (top[i] * top[3] + under[i] * under[3] * (1 - top[3])) / a).concat([a]);
  };
  L.lum = (c) => {
    const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]);
  };
  L.contrast = (a, b) => { const x = L.lum(a), y = L.lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  // OKLab lightness, 0 to 1: how bright a color looks.
  L.light = (c) => {
    const f = v => { v /= 255; return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    const [r, g, b] = [f(c[0]), f(c[1]), f(c[2])];
    const l = Math.cbrt(0.4122214708 * r + 0.5363015620 * g + 0.0514459929 * b);
    const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
    const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
    return 0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s;
  };
  L.hsl = (c) => {
    const [r, g, b] = c.slice(0, 3).map(v => v / 255), mx = Math.max(r, g, b), mn = Math.min(r, g, b);
    const l = (mx + mn) / 2, d = mx - mn;
    if (!d) return [0, 0, l];
    const s = d / (1 - Math.abs(2 * l - 1));
    let h = mx === r ? ((g - b) / d) % 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4;
    return [(h * 60 + 360) % 360, s, l];
  };
  L.hex = (c) => '#' + c.slice(0, 3).map(v => Math.round(v).toString(16).padStart(2, '0')).join('');
  L.dark = () => matchMedia('(prefers-color-scheme: dark)').matches
    && /dark/.test(getComputedStyle(document.documentElement).colorScheme || '');
  L.canvas = () => L.dark() ? [18, 18, 18, 1] : [255, 255, 255, 1];
  // The color under a part, from its own and its ancestors' backgrounds; null
  // when a picture or a gradient is under it. own: start at the part itself.
  L.bg = (el, own = true) => {
    const layers = [];
    for (let e = own ? el : el.parentElement; e && e.nodeType === 1; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (cs.backgroundImage && cs.backgroundImage !== 'none') return null;
      const c = L.rgba(cs.backgroundColor);
      if (c[3] > 0) { layers.push(c); if (c[3] >= 1) break; }
    }
    let base = L.canvas();
    for (let i = layers.length - 1; i >= 0; i--) base = L.over(layers[i], base);
    return base;
  };
  L.page = () => L.bg(document.body) || L.canvas();
  L.shown = (el) => {
    if (!el.isConnected || !el.getClientRects().length) return false;
    for (let e = el; e && e.nodeType === 1; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (cs.visibility === 'hidden' || cs.opacity === '0' || cs.display === 'none') return false;
    }
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  };
  L.opacity = (el) => { let o = 1; for (let e = el; e && e.nodeType === 1; e = e.parentElement) o *= +getComputedStyle(e).opacity; return o; };
  L.name = (el) => {
    let n = el.tagName.toLowerCase();
    if (el.id) n += '#' + el.id;
    else if (el.classList && el.classList.length) n += '.' + [...el.classList].filter(c => !c.startsWith('uiux-')).slice(0, 2).join('.');
    const t = String(el.getAttribute('aria-label') || el.getAttribute('alt') || el.innerText || el.value || '').trim().replace(/\s+/g, ' ').slice(0, 30);
    return t ? n + ' "' + t + '"' : n;
  };
  // The four corners in px, as drawn: [top-left, top-right, bottom-right, bottom-left].
  L.radii = (el) => {
    const cs = getComputedStyle(el), r = el.getBoundingClientRect();
    const one = (v, size) => { const p = v.split(' ')[0]; return p.endsWith('%') ? parseFloat(p) / 100 * size : parseFloat(p) || 0; };
    const raw = [cs.borderTopLeftRadius, cs.borderTopRightRadius, cs.borderBottomRightRadius, cs.borderBottomLeftRadius]
      .map(v => one(v, Math.min(r.width, r.height)));
    // The browser shrinks corners that do not fit.
    const f = Math.min(1, r.width / ((raw[0] + raw[1]) || 1), r.width / ((raw[2] + raw[3]) || 1),
                       r.height / ((raw[0] + raw[3]) || 1), r.height / ((raw[1] + raw[2]) || 1));
    return raw.map(v => Math.round(v * f * 10) / 10);
  };
  L.raw = (el) => parseFloat(getComputedStyle(el).borderTopLeftRadius) || 0;
  // Each shadow: {x, y, blur, spread, color, inset}; a see-through or empty one is left out.
  L.shadows = (cs) => {
    if (!cs.boxShadow || cs.boxShadow === 'none') return [];
    const out = [];
    for (const s of cs.boxShadow.split(/,(?![^(]*\))/)) {
      const m = s.match(/(rgba?\([^)]*\)|#[0-9a-f]{3,8}\b|[a-z]+(?=\s|$))/i);
      const color = L.rgba(m ? m[1] : 'black');
      const nums = (s.replace(/rgba?\([^)]*\)/g, '').match(/-?\d*\.?\d+px|(?<![#\w.])0(?![\w.])/g) || []).map(parseFloat);
      const [x = 0, y = 0, blur = 0, spread = 0] = nums;
      if (color[3] === 0 || (!x && !y && !blur && !spread)) continue;
      out.push({x, y, blur, spread, color, inset: /inset/.test(s)});
    }
    return out;
  };
  // A shadow that lifts the part: an offset or a blur. A ring (spread only) is an edge, not a lift.
  L.shadowed = (cs) => L.shadows(cs).some(s => !s.inset && (s.x || s.y || s.blur));
  // The focus ring as drawn: a seen outline, or else the outermost shadow ring that focus added.
  L.ring = (el, restShadow) => {
    const cs = getComputedStyle(el);
    const oc = L.rgba(cs.outlineColor);
    if (cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) >= 1 && oc[3] > 0) return oc;
    if (cs.boxShadow === restShadow) return null;
    const rings = L.shadows(cs).filter(s => !s.inset && !s.blur && !s.x && !s.y && s.spread >= 1);
    return rings.length ? rings.sort((a, b) => b.spread - a.spread)[0].color : null;
  };
  // A part whose box can be seen: a fill, a border, a shadow, or a picture.
  L.boxed = (el) => {
    const cs = getComputedStyle(el);
    if (['IMG', 'VIDEO', 'CANVAS', 'PICTURE', 'IFRAME'].includes(el.tagName)) return true;
    if (L.rgba(cs.backgroundColor)[3] > 0 || cs.backgroundImage !== 'none' || L.shadows(cs).some(s => !s.inset)) return true;
    return ['Top', 'Right', 'Bottom', 'Left'].some(s => parseFloat(cs['border' + s + 'Width']) > 0
      && cs['border' + s + 'Style'] !== 'none' && L.rgba(cs['border' + s + 'Color'])[3] > 0);
  };
  L.border = (el) => {
    const cs = getComputedStyle(el);
    for (const s of ['Top', 'Right', 'Bottom', 'Left'])
      if (parseFloat(cs['border' + s + 'Width']) >= 1 && cs['border' + s + 'Style'] !== 'none') {
        const c = L.rgba(cs['border' + s + 'Color']);
        if (c[3] > 0) return c;
      }
    return null;
  };
  // How many lines of text a part shows.
  // Only text boxes count; tops within 4 px are one line.
  L.lines = (el) => {
    const tops = [], walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let n = walk.nextNode(); n; n = walk.nextNode()) {
      if (!n.textContent.trim()) continue;
      const rg = document.createRange(); rg.selectNodeContents(n);
      for (const r of rg.getClientRects()) if (r.width > 1 && r.height > 1) tops.push(r.top);
    }
    tops.sort((a, b) => a - b);
    return tops.filter((t, i) => i === 0 || t - tops[i - 1] > 4).length;
  };
  // Each shown element that holds text of its own, at most max.
  L.texts = (max) => {
    const out = [];
    const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const seen = new Set();
    for (let n = walk.nextNode(); n && out.length < max; n = walk.nextNode()) {
      const el = n.parentElement;
      if (!el || seen.has(el) || !n.textContent.trim()) continue;
      if (['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE', 'OPTION'].includes(el.tagName)) continue;
      seen.add(el);
      if (el.closest('[aria-hidden="true"]') || !L.shown(el) || L.clipped(el)) continue;
      out.push(el);
    }
    return out;
  };
  // Shown to a screen reader only: in a box 2 px or less that hides what overflows it.
  L.clipped = (el) => {
    for (let e = el; e && e.nodeType === 1 && e !== document.body; e = e.parentElement) {
      const cs = getComputedStyle(e), r = e.getBoundingClientRect();
      if ((r.width <= 2 || r.height <= 2) && (cs.overflow !== 'visible' || cs.clip !== 'auto')) return true;
    }
    return false;
  };
  L.controls = () => [...document.querySelectorAll(
    'button, [role=button], input:not([type=hidden]), select, textarea, [role=checkbox], [role=switch], [role=tab]')]
    .filter(el => L.shown(el));
})()"""


def looks(page) -> None:
    """Puts window.__looks in the page (once)."""
    page.evaluate(LOOKS)


DARK_ALREADY = "() => __looks.light(__looks.page()) < 0.5"   # call looks(page) first


def in_dark(page, run) -> bool:
    """Opens the page again as a device that asks for dark. True when the page
    then draws a dark page (its page color is dark); False when it has no dark form."""
    page.emulate_media(color_scheme="dark")
    page.reload(wait_until="load")
    page.wait_for_timeout(300)
    looks(page)
    return page.evaluate("() => __looks.light(__looks.page()) < 0.5")


# Marks each text part and returns what the sampler needs, in page coordinates.
_TEXT_PARTS = r"""(max) => {
  const L = __looks, out = [];
  L.texts(max).forEach((el, i) => {
    const rg = document.createRange(); rg.selectNodeContents(el);
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    for (const r of rg.getClientRects()) {
      if (r.width < 1 || r.height < 1) continue;
      x0 = Math.min(x0, r.left); y0 = Math.min(y0, r.top); x1 = Math.max(x1, r.right); y1 = Math.max(y1, r.bottom);
    }
    if (x1 <= x0) return;
    const cs = getComputedStyle(el), fill = cs.webkitTextFillColor, c = L.rgba(fill && fill !== cs.color ? fill : cs.color);
    if (c[3] === 0) return;  // see-through words, as in gradient text: their color is a picture
    out.push({name: L.name(el), color: [c[0], c[1], c[2], c[3] * L.opacity(el)],
              size: parseFloat(cs.fontSize), weight: parseInt(cs.fontWeight) || 400,
              disabled: !!el.closest(':disabled, [aria-disabled="true"]'),
              box: [x0 + scrollX, y0 + scrollY, x1 + scrollX, y1 + scrollY]});
  });
  return out;
}"""

_HIDE_TEXT = ("*, *::before, *::after, ::placeholder { color: transparent !important; "
              "-webkit-text-fill-color: transparent !important; text-shadow: none !important; "
              "caret-color: transparent !important; }")

# Reads each text part's background from the screenshot: the pixel of middle
# brightness under its words. Then the contrast of its color over that pixel.
_SAMPLE = r"""async ([png, items]) => {
  const L = __looks;
  const img = new Image();
  img.src = 'data:image/png;base64,' + png;
  await img.decode();
  const cv = document.createElement('canvas'); cv.width = img.width; cv.height = img.height;
  const cx = cv.getContext('2d', {willReadFrequently: true});
  cx.drawImage(img, 0, 0);
  const out = [];
  for (const it of items) {
    const [x0, y0, x1, y1] = it.box.map(Math.round);
    const w = Math.min(x1, cv.width) - Math.max(x0, 0), h = Math.min(y1, cv.height) - Math.max(y0, 0);
    if (w < 1 || h < 1) continue;
    const d = cx.getImageData(Math.max(x0, 0), Math.max(y0, 0), w, h).data;
    const step = Math.max(1, Math.floor(Math.sqrt(w * h / 400)));
    const px = [];
    for (let y = 0; y < h; y += step) for (let x = 0; x < w; x += step) {
      const i = (y * w + x) * 4;
      px.push([d[i], d[i + 1], d[i + 2], 1]);
    }
    px.sort((a, b) => L.lum(a) - L.lum(b));
    const bg = px[Math.floor(px.length / 2)];
    const fg = L.over(it.color, bg);
    out.push(Object.assign({}, it, {bg: L.hex(bg), fg: L.hex(fg), ratio: L.contrast(fg, bg)}));
  }
  return out;
}"""

MAX_TEXTS = 300
MAX_SHOT_PX = 6000


def text_contrast(page, max_texts: int = MAX_TEXTS) -> list[dict]:
    """Each text part with its contrast against the real background:
    {name, color, size, weight, disabled, fg, bg, ratio}. The background is
    read from a screenshot with all text hidden."""
    looks(page)
    items = page.evaluate(_TEXT_PARTS, max_texts)
    if not items:
        return []
    size = page.evaluate("() => [document.documentElement.clientWidth, document.documentElement.scrollHeight]")
    style = page.add_style_tag(content=_HIDE_TEXT)
    try:
        png = page.screenshot(full_page=True, scale="css", animations="disabled",
                              clip={"x": 0, "y": 0, "width": size[0], "height": min(size[1], MAX_SHOT_PX)})
    finally:
        style.evaluate("el => el.remove()")
    import base64
    return page.evaluate(_SAMPLE, [base64.b64encode(png).decode(), items])


def large_text(size_px: float, weight: int) -> bool:
    """WCAG large text: 18 pt (24 px), or 14 pt (about 18.66 px) in bold."""
    return size_px >= 24 or (size_px >= 18.66 and weight >= 700)


def ratio_text(r: float) -> str:
    """A contrast ratio, cut (never rounded up) to two places: 4.4999 is "4.49 to 1"."""
    return f"{math.floor(r * 100) / 100:g} to 1"


def low_texts(page) -> list[tuple[dict, float]]:
    """Each text part under its contrast limit, with that limit: 4.5, or 3
    for large text. Greyed-out text is left out."""
    out = []
    for t in text_contrast(page):
        need = 3.0 if large_text(t["size"], t["weight"]) else 4.5
        if not t["disabled"] and t["ratio"] < need:
            out.append((t, need))
    return out


# The saturated colors on the page (fills, text, borders): {hex, h, light, where}.
PALETTE = r"""() => {
  const L = __looks, seen = new Map();
  let n = 0;
  for (const el of document.querySelectorAll('body *')) {
    if (++n > 1500) break;
    if (!L.shown(el)) continue;
    const cs = getComputedStyle(el), cols = [L.rgba(cs.backgroundColor)];
    if ([...el.childNodes].some(c => c.nodeType === 3 && c.textContent.trim())) cols.push(L.rgba(cs.color));
    const b = L.border(el); if (b) cols.push(b);
    for (const c of cols) {
      if (c[3] < 0.5) continue;
      const [h, s, l] = L.hsl(c), hex = L.hex(c);
      if (s < 0.35 || l < 0.15 || l > 0.85 || seen.has(hex)) continue;
      seen.set(hex, {hex, h, light: L.light(c), where: L.name(el)});
    }
  }
  return [...seen.values()];
}"""

# Each part with a seen box and a corner, paired with each seen box inside it
# whose nearest seen box above is that part. Corners are top-left ones, and
# the gap is how far in the inner part's corner sits from the outer edge.
PAIRS = r"""() => {
  const L = __looks, out = [];
  const boxes = [...document.querySelectorAll('body *')].slice(0, 2000).filter(el => L.shown(el) && L.boxed(el));
  const set = new Set(boxes);
  for (const kid of boxes) {
    let up = kid.parentElement;
    while (up && !set.has(up)) up = up.parentElement;
    if (!up) continue;
    const ro = L.radii(up)[0];
    if (ro <= 0) continue;
    const a = up.getBoundingClientRect(), b = kid.getBoundingClientRect();
    const dx = b.left - a.left, dy = b.top - a.top;
    if (dx < -0.5 || dy < -0.5 || Math.abs(dx - dy) > 2) continue;
    const cs = getComputedStyle(up);
    out.push({outer: L.name(up), inner: L.name(kid), ro, ri: L.radii(kid)[0], full: L.radii(kid)[0] >= Math.min(b.width, b.height) / 2 - 1,
              gap: Math.round(Math.min(dx, dy) * 10) / 10, picture: ['IMG', 'VIDEO', 'PICTURE', 'CANVAS'].includes(kid.tagName),
              clips: cs.overflow !== 'visible' || cs.overflowX !== 'visible' || cs.clipPath !== 'none'});
  }
  return out;
}"""


# --- pictures, shared by O8 and E7 (ticket 205) -----------------------------------
# Each picture on the page that is not hidden: its name, where it comes from, whether
# it failed to load, the box it is drawn in, its own size and its object-fit.
PICTURES = r"""() => {
  const L = __looks, out = [];
  for (const img of document.querySelectorAll('img')) {
    if (out.length >= 40) break;
    const cs = getComputedStyle(img), r = img.getBoundingClientRect();
    let hidden = false;
    for (let e = img; e && e.nodeType === 1; e = e.parentElement) {
      const s = getComputedStyle(e);
      if (s.display === 'none' || s.visibility === 'hidden') { hidden = true; break; }
    }
    if (hidden) continue;
    const src = (img.getAttribute('src') || img.currentSrc || '').slice(0, 80);
    out.push({name: L.name(img), src, broken: img.complete && img.naturalWidth === 0 && !!src,
              w: r.width, h: r.height, nw: img.naturalWidth, nh: img.naturalHeight, fit: cs.objectFit});
  }
  return out;
}"""


def pictures(page) -> list[dict]:
    """Each shown <img> on the page, once the page has loaded (at most 40):
    {name, src, broken, w, h, nw, nh, fit}. Broken is a picture that came back
    with no pixels. O8 reads its shape and size; E7 names a broken one."""
    looks(page)
    page.wait_for_load_state("load")
    return page.evaluate(PICTURES)
