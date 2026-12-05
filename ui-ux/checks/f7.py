"""Line F7: a busy button keeps its label and its width.

Taps each button once and watches it for up to 3 s. A button whose words or
width change and then come back was busy: that change fails. A change that
stays (a toggle such as Follow to Following) is not a busy state.
"""
from __future__ import annotations

from probe_kit import TARGETS_JS, controls, fresh, risky_finding, tap
from probelib import block_writes
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "F7"
HOUSE = house_result(LINE)  # warn: the line's text gives no number
WATCH_MS = 3000


# Samples the i-th button every 10 ms after the tap, until it is back as it was.
START = "(i) => { " + TARGETS_JS + r"""
  const el = uiuxTargets()[i];
  const look = () => [(el.innerText || el.value || '').trim(), el.offsetWidth];
  const rec = window.__uiuxBusy = {first: look(), seen: [], done: false};
  const t0 = performance.now();
  const id = setInterval(() => {
    const now = look(), back = now[0] === rec.first[0] && Math.abs(now[1] - rec.first[1]) <= 1;
    const prev = rec.seen[rec.seen.length - 1];
    if (!back && !(prev && prev[0] === now[0] && prev[1] === now[1])) rec.seen.push(now);
    if (!el.isConnected || (back && rec.seen.length) || performance.now() - t0 > %d) {
      rec.back = el.isConnected && back; rec.done = true; clearInterval(id);
    }
  }, 10);
}""" % WATCH_MS


def measure(page, run):
    block_writes(page)   # the guard skips a risky button; this stops any write a safe-looking one starts
    fresh(page)
    found = controls(page)[:8]
    first = True
    for i, c in enumerate(found):
        name = c["name"]
        if c["risky"]:
            yield risky_finding(LINE, run, c)
            continue
        if not first:
            fresh(page, run)
        first = False
        try:
            page.evaluate(START, i)
        except Exception:
            continue
        if not tap(page, run, i):
            continue
        try:
            page.wait_for_function("() => !window.__uiuxBusy || window.__uiuxBusy.done", timeout=WATCH_MS + 2000)
            rec = page.evaluate("() => window.__uiuxBusy || null")
        except Exception:
            continue  # the tap opened another page
        if not rec or not rec.get("back") or not rec["seen"]:
            continue
        label0, width0 = rec["first"]
        changes = []
        labels = [s[0] for s in rec["seen"] if s[0] != label0]
        if labels:
            changes.append(f'"{labels[0]}"')
        widths = [s[1] for s in rec["seen"] if abs(s[1] - width0) > 1]
        if widths:
            far = max(widths, key=lambda w: abs(w - width0))
            changes.append(f"{width0} to {far} px wide")
        yield Finding(LINE, FAIL, {"page": run.label, "element": name},
                      "busy as " + ", ".join(changes), "keeps its label and width")
