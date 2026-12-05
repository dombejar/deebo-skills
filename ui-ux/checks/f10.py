"""Line F10: a second visit is never blank. A screen seen before shows from memory at once.

After the first visit settles, opens the page again three times and times
how long it takes to show most of what the first visit showed (90% of its
text). A page whose text changes each visit (a clock) may not come back. The middle of the three is judged.
"""
from __future__ import annotations

from probe_kit import MOST_MS, RUNS, judge_time, middle, runs_text, settle
from scanlib import house_result
from uiux_core import PASS, Finding, number

LINE = "F10"
HOUSE = house_result(LINE)  # warn: the line's text gives no number
LIMIT_MS = 300
SHARE = 0.9

# Run before the page's own code on each visit: notes when the words are back.
BACK = r"""
(() => {
  const need = %d;
  const id = setInterval(() => {
    const b = document.body;
    if (b && (b.innerText || '').length >= need) { window.__uiuxBack = performance.now(); clearInterval(id); }
  }, 10);
})();
"""


def measure(page, run):
    settle(page)
    words = page.evaluate("() => (document.body.innerText || '').length")
    if not words:
        return  # no text to come back: a page of pictures only is left to the eye
    page.add_init_script(BACK % max(1, int(words * SHARE)))
    times = []
    for _ in range(RUNS):
        page.reload(wait_until="load")
        try:
            page.wait_for_function("() => window.__uiuxBack !== undefined", timeout=MOST_MS)
            times.append(page.evaluate("() => window.__uiuxBack"))
        except Exception:
            times.append(float("inf"))
        settle(page)  # let this visit finish, as a person would, before the next
    mid = middle(times)
    result = judge_time(mid, LIMIT_MS)
    if result == PASS:
        return
    value = f"not back in {MOST_MS} ms" if mid == float("inf") else runs_text(mid)
    yield Finding(LINE, result, {"page": run.label, "element": "second visit"}, value, f"{number(LIMIT_MS)} ms")
