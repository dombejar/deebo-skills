"""Line K8: The larger the text, the tighter its lines and letters. At 48 and up the line height is 1. Letters are never tighter than -0.04 em.

A page check. Reads each shown text and judges three things:
- Text of 48 px and up: its line height as a ratio of its size. Over 1.1
  fails; over 1.05 up to 1.1 is near (the line says 1). This reads every
  such text, one line or many, and line-height normal counts as it is
  measured (about 1.15), so it fails.
- Letter space: any text under -0.04 em fails (the limit is sharp; 0.001
  em is allowed for rounding).
- Across sizes: a larger size must not have a line height more than 0.1
  looser (as a ratio) than a smaller size. Only two sizes are compared
  where the larger is at least 1.25 times the smaller (a heading against
  body text), so 16 px at 1.6 beside 14 px at 1.4 passes. Each size takes the line height
  most of its characters have, among text of two or more lines outside
  buttons, rounded to 0.5 px. A larger size that is looser than a smaller
  one by more than 0.1 fails, named with both sizes.
Leaves out, from the third part, text of a single line (its line height
is only its box, as a button's or a badge's is) and buttons. Text that is
not shown is left out of all three. Up to 30 findings a page.
"""
from __future__ import annotations

from collections import Counter

import layoutlib
from scanlib import house_result
from uiux_core import FAIL, NEAR, Finding, number

LINE = "K8"
HOUSE = house_result(LINE)
BIG = 48
BIG_FAIL, BIG_NEAR = 1.1, 1.05
LETTER = -0.04
LETTER_EPS = 0.001
GAP = 0.1
MAX_FINDINGS = 30


def measure(page, run):
    found = layoutlib.texts(page)
    n = 0

    def part(t):
        return {"page": run.label, "element": t["element"]}

    for t in found:
        if t["size"] >= BIG and t["ratio"] > BIG_NEAR + 0.0005 and n < MAX_FINDINGS:
            n += 1
            yield Finding(LINE, FAIL if t["ratio"] > BIG_FAIL + 0.0005 else NEAR, part(t),
                          f"line height {round(t['ratio'], 2):g} at {number(t['size'])} px",
                          "line height 1 at 48 px and up")
        if t["letter_em"] < LETTER - LETTER_EPS and n < MAX_FINDINGS:
            n += 1
            yield Finding(LINE, FAIL, part(t), f"letter space {round(t['letter_em'], 3):g} em",
                          f"not under {LETTER:g} em")
    # Per size: the line height most of its characters have, over multi-line text.
    per: dict[float, Counter] = {}
    first: dict[float, dict] = {}
    for t in found:
        if t["lines"] < 2 or t["button"]:
            continue
        s = round(t["size"] * 2) / 2
        per.setdefault(s, Counter())[round(t["ratio"], 2)] += t["chars"]
        first.setdefault(s, t)
    ratio = {s: c.most_common(1)[0][0] for s, c in per.items()}
    for s in sorted(ratio):
        looser = [(ratio[small], small) for small in ratio if s >= small * 1.25 - 0.001 and ratio[s] - ratio[small] > GAP + 0.0005]
        if looser and n < MAX_FINDINGS:
            n += 1
            r, small = min(looser)
            yield Finding(LINE, FAIL, part(first[s]),
                          f"{number(s)} px has line height {ratio[s]:g}, looser than {number(small)} px at {r:g}",
                          "a larger size has a tighter line height")
