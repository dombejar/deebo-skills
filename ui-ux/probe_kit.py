"""Helpers a probe check may import: wait for a page to go quiet, tap each
button and time the first change, take the middle of three runs, judge a
time with a near band, and watch a page load from its first moment.

Every function takes the real Playwright page a check gets from probe.py.
Nothing here imports Playwright, so a scan never pulls it in.
"""
from __future__ import annotations

from uiux_core import NOT_MEASURED, PASS, Finding, judge, number, safe_to_tap

# A time within this share past its limit is near, not a fail.
NEAR_SHARE = 0.25
RUNS = 3
QUIET_MS = 600     # the page counts as settled after this long with no change
MOST_MS = 6000     # and never waits longer than this
TAP_MS = 3000      # a button that cannot be tapped in this long is left out

# Names an element the way H1 does: tag#id, or tag.class.class, then its words.
NAME_JS = r"""
function uiuxName(el) {
  let name = el.tagName.toLowerCase();
  if (el.id) name += '#' + el.id;
  else if (el.classList && el.classList.length) name += '.' + [...el.classList].slice(0, 2).join('.');
  const text = (el.getAttribute('aria-label') || el.innerText || el.value || '')
    .trim().replace(/\s+/g, ' ').slice(0, 30);
  return text ? name + ' "' + text + '"' : name;
}
"""

# The buttons a probe may tap: visible, enabled, in page order.
TARGETS_JS = r"""
function uiuxTargets() {
  const q = 'button, [role=button], input[type=button], input[type=submit]';
  return [...document.querySelectorAll(q)].filter(el => {
    const cs = getComputedStyle(el), r = el.getBoundingClientRect();
    return !el.disabled && cs.display !== 'none' && cs.visibility !== 'hidden' && r.width > 1 && r.height > 1;
  });
}
"""

# Why a control is risky to tap on a live app, or "": its words, id or name say
# it sends, pays or deletes, or it submits a form that has an action. A
# made-up stand-in page may say all its controls are safe with
# <meta name="ui-ux-stand-in" content="safe to tap">.
RISKY_JS = r"""
function uiuxRisky(el) {
  const meta = document.querySelector('meta[name="ui-ux-stand-in"]');
  if (meta && /safe to tap/i.test(meta.content || '')) return '';
  const said = [el.getAttribute('aria-label'), el.innerText, el.value, el.id, el.name, el.getAttribute('type')]
    .filter(Boolean).join(' ');
  const m = said.match(/\b(send|post|publish|submit|pay|buy|purchase|order|checkout|check out|delete|remove|sign ?out|log ?out|unsubscribe)\b/i);
  if (m) return 'its words say ' + m[1].toLowerCase();
  const form = el.form || el.closest('form');
  const type = (el.getAttribute('type') || (el.tagName === 'BUTTON' ? 'submit' : '')).toLowerCase();
  if (form && form.getAttribute('action') && type === 'submit') return 'it submits a form with an action';
  return '';
}
"""

SETTLE_JS = r"""
([quiet, most]) => new Promise(done => {
  const start = performance.now();
  let last = start;
  const mo = new MutationObserver(() => { last = performance.now(); });
  mo.observe(document, {subtree: true, childList: true, attributes: true, characterData: true});
  (function tick() {
    const now = performance.now();
    if (now - last >= quiet || now - start >= most) { mo.disconnect(); done(now - start); }
    else setTimeout(tick, 50);
  })();
})
"""

# Arms the page for one tap: notes when the tap starts, and when the page
# first and last changes after it.
ARM_JS = r"""
() => {
  const rec = window.__uiuxTap = {start: null, first: null, last: null, open: 0};
  if (!window.__uiuxWrapped) {
    window.__uiuxWrapped = true;
    const f = window.fetch;
    if (f) window.fetch = function (...a) {
      const r = window.__uiuxTap; if (r) r.open++;
      return f.apply(this, a).finally(() => { if (window.__uiuxTap) window.__uiuxTap.open--; });
    };
    const send = XMLHttpRequest.prototype.send;
    XMLHttpRequest.prototype.send = function (...a) {
      const r = window.__uiuxTap; if (r) r.open++;
      this.addEventListener('loadend', () => { if (window.__uiuxTap) window.__uiuxTap.open--; });
      return send.apply(this, a);
    };
  }
  for (const type of ['pointerdown', 'touchstart', 'mousedown', 'click']) {
    addEventListener(type, e => { if (rec.start === null) rec.start = e.timeStamp; }, {capture: true});
  }
  new MutationObserver(() => {
    if (rec.start === null) return;
    const now = performance.now();
    if (rec.first === null) rec.first = now;
    rec.last = now;
  }).observe(document, {subtree: true, childList: true, attributes: true, characterData: true});
}
"""

# After a save: the later of its last change and the end of the last request it started.
FINISH_JS = r"""
() => {
  const rec = window.__uiuxTap;
  const ends = performance.getEntriesByType('resource')
    .filter(e => e.startTime >= rec.start).map(e => e.responseEnd);
  return Math.max(rec.last, ...ends) - rec.start;
}
"""


def settle(page, quiet_ms: int = QUIET_MS, most_ms: int = MOST_MS) -> float:
    """Waits until the page has not changed for quiet_ms. Returns the ms waited."""
    return page.evaluate(SETTLE_JS, [quiet_ms, most_ms])


def middle(values):
    """The middle of the runs: the median, so one slow run does not decide."""
    vals = sorted(values)
    return vals[len(vals) // 2]


def judge_time(ms: float, limit: float) -> str:
    """A time: pass at or under the limit, near just over it, else fail."""
    return judge(ms, limit, limit * NEAR_SHARE, higher_is_better=False)


def runs_text(ms: float) -> str:
    """The value of a timed finding: "912 ms, middle of 3 runs"."""
    return f"{round(ms)} ms, middle of {RUNS} runs"


def controls(page) -> list[dict]:
    """Each button a probe may tap, in page order: {"name", "risky"}. risky says
    why it must not be tapped, or is "" (also when the project file lists it
    in safe_to_tap)."""
    found = page.evaluate("() => { " + NAME_JS + TARGETS_JS + RISKY_JS
                          + " return uiuxTargets().map(el => ({name: uiuxName(el), risky: uiuxRisky(el)})); }")
    safe = safe_to_tap()
    for c in found:
        if c["risky"] and any(c["name"] == s or c["name"].startswith(s + " ") for s in safe):
            c["risky"] = ""
    return found


def targets(page) -> list[str]:
    """The names of the buttons a probe may tap, in page order."""
    return [c["name"] for c in controls(page)]


def risky_finding(line: str, run, control: dict) -> Finding:
    """A control the probe did not tap: "not measured: risky control"."""
    return Finding(line, NOT_MEASURED, {"page": run.label, "element": control["name"]},
                   note=f"risky control: not tapped, as {control['risky']}; "
                        "list it in safe_to_tap in ui-ux.json if a tap is safe")


def target(page, i: int):
    """The i-th target as a Playwright element, or None."""
    handle = page.evaluate_handle("(i) => { " + TARGETS_JS + " return uiuxTargets()[i] || null; }", i)
    return handle.as_element()


def tap(page, run, i: int) -> bool:
    """Taps the i-th target like a person: a tap on a phone, a click elsewhere.
    False when it cannot be tapped (gone, or covered by something)."""
    el = target(page, i)
    if el is None:
        return False
    try:
        if run.app == "phone":
            el.tap(timeout=TAP_MS)
        else:
            el.click(timeout=TAP_MS)
    except Exception:
        return False
    return True


def time_tap(page, run, i: int, wait_ms: int, until: str = "first",
             quiet_ms: int = QUIET_MS) -> tuple[str, float | None]:
    """Taps the i-th target. Returns (what happened, ms from the tap).

    until "first": to the first change. until "finish": to the last change,
    or the end of the last request the tap started, once the page has been
    quiet for quiet_ms (a save).
    what: "changed", "no change" (nothing changed within wait_ms),
    "untapped" (it could not be tapped) or "navigated" (the tap opened
    another page; that page's speed is F4's).
    """
    page.evaluate(ARM_JS)
    if not tap(page, run, i):
        return "untapped", None
    try:
        page.wait_for_function("() => !window.__uiuxTap || window.__uiuxTap.first !== null",
                               timeout=wait_ms)
    except Exception:
        pass
    try:
        rec = page.evaluate("() => window.__uiuxTap || null")
    except Exception:
        return "navigated", None
    if rec is None:
        return "navigated", None
    if rec["first"] is None or rec["start"] is None:
        return "no change", None
    if until == "finish":
        try:
            # Wait for the requests the tap started, then for the page to go quiet.
            page.wait_for_function("() => !window.__uiuxTap || window.__uiuxTap.open <= 0", timeout=MOST_MS)
            settle(page, quiet_ms)
            return "changed", max(0.0, page.evaluate(FINISH_JS))
        except Exception:
            return "navigated", None
    return "changed", max(0.0, rec["first"] - rec["start"])


def fresh(page, run=None) -> None:
    """Starts a run on a fresh copy of the page, and waits for it to settle.
    With no run, uses the page as it is. With a run, opens run.url again
    (a tap before may have opened another page)."""
    if run is not None:
        if page.url != run.url:
            page.goto(run.url, wait_until="load")  # a tap opened another page
        page.reload(wait_until="load")  # a goto to a #fragment URL would not reload
    settle(page)


def tap_findings(page, run, line: str, limit_ms: float, until: str = "first",
                 pick=None, most: int = 8):
    """Taps each button (or each one pick() keeps) three times, on a fresh page
    each time, and judges the middle time against limit_ms. Yields as it goes,
    so a later error keeps the findings before it. A button with a run that
    opened another page, or could not be tapped, is left out. Writes are blocked
    first (probelib.block_writes): the guard skips a risky button, and the fence
    stops any write a safe-looking one starts."""
    from probelib import block_writes   # here, so a scan that imports this file loads no probe code
    block_writes(page)
    fresh(page)
    first = True
    wait_ms = int(max(2000, limit_ms * 3))
    quiet_ms = int(max(QUIET_MS, limit_ms * 4))
    for i, c in enumerate(controls(page)[:most]):
        name = c["name"]
        if pick is not None and not pick(name):
            continue
        if c["risky"]:
            yield risky_finding(line, run, c)
            continue
        times, what = [], "changed"
        for _ in range(RUNS):
            if not first:
                fresh(page, run)
            first = False
            what, t = time_tap(page, run, i, wait_ms, until, quiet_ms)
            if what in ("navigated", "untapped"):
                break
            times.append(float("inf") if t is None else t)
            if times.count(float("inf")) * 2 > RUNS:
                break  # the middle is already "no change"
        if what in ("navigated", "untapped") or not times:
            continue
        part = {"page": run.label, "element": name}
        mid = middle(times + [float("inf")] * (RUNS - len(times)))
        if mid == float("inf"):
            # It may act outside the page (a copy, a download, a new tab): say so, never pass or fail it.
            yield Finding(line, NOT_MEASURED, part,
                          note=f"no change on the page in {wait_ms} ms after the tap; check it by eye")
            continue
        result = judge_time(mid, limit_ms)
        if result != PASS:
            yield Finding(line, result, part, runs_text(mid), f"{number(limit_ms)} ms")


# Watches a page from its first moment, run as an init script before any of
# the page's own code. It notes, every frame:
#   t0       when the page first shows something
#   loaders  each spinner, loader or skeleton: when it shows and hides, its
#            height, and its parent's height while it shows
#   moves    each time a control or block of text moves (layout place,
#            transforms left out)
#   late     each element added after t0, and each picture or frame that grows
#   shifts   the browser's own layout-shift entries
WATCH_JS = r"""
(() => {
  if (window.__uiuxWatch) return;
  const W = window.__uiuxWatch = {t0: null, loaders: [], moves: [], late: [], shifts: []};
  const LOADERS = '[role=progressbar], progress, [class*=spinner i], [class*=loader i], [class*=loading i], '
    + '[class*=skeleton i], [class*=shimmer i], [id*=spinner i], [id*=loader i], [id*=loading i], '
    + '[id*=skeleton i], [id*=shimmer i]';
  const TRACKED = 'a[href], button, input:not([type=hidden]), select, textarea, [role=button], [role=link], '
    + 'h1, h2, h3, h4, h5, h6, p, li, img';
  const MEDIA = 'img, video, iframe, canvas, embed, object';
  // A whole word, so "uploading" or "downloader" is not a loader.
  const WORD = /(^|[\s_-])(progress|progressbar|spinner|loader|loading|skeleton|shimmer)($|[\s_-])/i;
  const loaders = new Map(), tracked = new Map(), media = new Map();
  const shown = el => {
    if (!el.isConnected || !el.getClientRects().length) return false;
    const cs = getComputedStyle(el);
    return cs.visibility !== 'hidden' && cs.opacity !== '0';
  };
  const place = el => {
    let x = 0, y = 0;
    for (let e = el; e; e = e.offsetParent) { x += e.offsetLeft; y += e.offsetTop; }
    return [x, y];
  };
  try {
    new PerformanceObserver(list => {
      for (const e of list.getEntries()) W.shifts.push({value: e.value, input: e.hadRecentInput, time: e.startTime});
    }).observe({type: 'layout-shift', buffered: true});
  } catch (e) {}
  new MutationObserver(muts => {
    if (W.t0 === null) return;
    const now = performance.now();
    for (const m of muts) for (const n of m.addedNodes) if (n.nodeType === 1) W.late.push({el: n, time: now});
  }).observe(document, {childList: true, subtree: true});
  function tick() {
    const now = performance.now(), b = document.body;
    if (!b) return;
    if (W.t0 === null && [...document.querySelectorAll('link[rel~=stylesheet]')].some(l => !l.sheet)) return;
    if (W.t0 === null && ((b.innerText || '').trim() || b.querySelector('img, svg, canvas, video, input, button'))) W.t0 = now;
    if (W.t0 === null) return;
    for (const el of b.querySelectorAll(LOADERS)) {
      let L = loaders.get(el);
      if (!L && !WORD.test(el.tagName + ' ' + (el.getAttribute('role') || '') + ' ' + el.className + ' ' + el.id)) continue;
      if (!L) { L = {el, on: null, intervals: [], h: 0, parent: el.parentElement, parentH: null,
                     shape: /skeleton|shimmer/i.test(el.className + ' ' + el.id)};
                loaders.set(el, L); W.loaders.push(L); }
    }
    for (const L of loaders.values()) {
      if (shown(L.el)) {
        if (L.on === null) L.on = now;
        L.h = Math.max(L.h, L.el.getBoundingClientRect().height);
        if (L.parent && L.parent.isConnected) L.parentH = L.parent.getBoundingClientRect().height;
      } else if (L.on !== null) { L.intervals.push({on: L.on, off: now}); L.on = null; }
    }
    let n = 0;
    for (const el of b.querySelectorAll(TRACKED)) {
      if (++n > 400) break;
      if (!shown(el)) continue;
      const p = place(el), T = tracked.get(el);
      if (!T) { tracked.set(el, {last: p}); continue; }
      if (Math.abs(p[0] - T.last[0]) >= 1 || Math.abs(p[1] - T.last[1]) >= 1) {
        W.moves.push({el, dx: p[0] - T.last[0], dy: p[1] - T.last[1], time: now});
        T.last = p;
      }
    }
    for (const el of b.querySelectorAll(MEDIA)) {
      const h = el.offsetHeight, M = media.get(el);
      if (M === undefined) { media.set(el, h); continue; }
      if (h > M + 1) W.late.push({el, time: now, grew: [M, h]});
      media.set(el, h);
    }
  }
  W.stop = setInterval(tick, 10);
  document.addEventListener('DOMContentLoaded', tick);
})();
"""


def watch(page, reload: bool = True) -> None:
    """Watches the page from its first moment: adds WATCH_JS and opens the page
    again, then waits for it to settle. Read window.__uiuxWatch after."""
    page.add_init_script(WATCH_JS)
    if reload:
        page.reload(wait_until="load")
    wait_loaders(page)


def wait_loaders(page) -> None:
    """Waits until no loader shows (at most MOST_MS: a meter never hides), then settles."""
    try:
        page.wait_for_function(
            "() => !window.__uiuxWatch || window.__uiuxWatch.loaders.every(L => L.on === null)",
            timeout=MOST_MS)
    except Exception:
        pass
    settle(page)


def risk_of(page, selector: str) -> dict | None:
    """The control a selector names, as controls() gives it: {"name", "risky"}, with the
    project file's safe_to_tap list applied. None when nothing matches."""
    found = page.evaluate("(sel) => { " + NAME_JS + RISKY_JS
                          + " const el = document.querySelector(sel);"
                          + " return el ? {name: uiuxName(el), risky: uiuxRisky(el)} : null; }", selector)
    if found and found["risky"] and any(found["name"] == s or found["name"].startswith(s + " ") for s in safe_to_tap()):
        found["risky"] = ""
    return found


def risky_within(page, selector: str) -> dict | None:
    """The first risky button inside what a selector names, as risk_of gives it, or None.
    Every button counts, not only the one Enter would press: a key handler may press any."""
    found = page.evaluate("(sel) => { " + NAME_JS + RISKY_JS
                          + " const box = document.querySelector(sel); if (!box) return [];"
                          + " return [...box.querySelectorAll('button, input[type=submit], input[type=button],"
                          + " input[type=image], [role=button]')].map(el => ({name: uiuxName(el), risky: uiuxRisky(el)})); }",
                          selector)
    for c in found:
        if c["risky"] and not any(c["name"] == s or c["name"].startswith(s + " ") for s in safe_to_tap()):
            return c
    return None
