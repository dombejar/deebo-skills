"""Line F5: a loader shows nothing for the first 150 ms, then stays at least 300 ms.

Watches the page load three times from its first moment. For each spinner,
loader or skeleton it notes how long after the page first showed something
the loader came, and how long it stayed. The middle of the three is judged.
A loader that never hides (a progress meter) is left out. Loaders after a
tap are left to the eye.
"""
from __future__ import annotations

from probe_kit import NAME_JS, NEAR_SHARE, RUNS, middle, wait_loaders, watch
from uiux_core import FAIL, PASS, Finding, judge, number

LINE = "F5"
WAIT_MS = 150   # shows nothing before this
STAY_MS = 300   # then stays at least this long

LOADERS = "() => { " + NAME_JS + r"""
  const W = window.__uiuxWatch;
  if (!W || W.t0 === null) return [];
  // Only a loader that came and went: one that never hides is a meter, not a loader.
  return W.loaders.filter(L => L.intervals.length).map(L => {
    const first = L.intervals[0];
    return {name: uiuxName(L.el), came: first.on - W.t0, stayed: first.off - first.on};
  });
}"""


def measure(page, run):
    came, stayed = {}, {}
    watch(page)
    for i in range(RUNS):
        if i:
            page.reload(wait_until="load")
            wait_loaders(page)
        for item in page.evaluate(LOADERS):
            came.setdefault(item["name"], []).append(item["came"])
            stayed.setdefault(item["name"], []).append(item["stayed"])
    for name, times in came.items():
        part = {"page": run.label, "element": name}
        ms = middle(times)
        result = judge(ms, WAIT_MS, WAIT_MS * NEAR_SHARE)
        if result != PASS:
            value = (f"shows at once ({round(ms)} ms in)" if result == FAIL else f"shows after {round(ms)} ms")
            yield Finding(LINE, result, part, value, f"not before {number(WAIT_MS)} ms")
        if name in stayed:
            ms = middle(stayed[name])
            result = judge(ms, STAY_MS, STAY_MS * NEAR_SHARE)
            if result != PASS:
                value = (f"flicker: shown {round(ms)} ms" if result == FAIL else f"shown {round(ms)} ms")
                yield Finding(LINE, result, part, value, f"at least {number(STAY_MS)} ms")
