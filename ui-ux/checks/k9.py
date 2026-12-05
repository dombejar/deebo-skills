"""Line K9: Words in all capitals get 5 to 12% more space between letters. Capitals are for short labels, never a paragraph.

A page check (the line's scan half is another ticket's). All capitals is
text with text-transform uppercase (always), or typed text with no lower
case letter whose letters are a real word run: some word has 5 or more
letters, or the letters total 8 or more. So "IN STOCK" and "FREE SHIP"
count, while "12 USD", "ID: 4521", "NEW" and "SKU 12" do not. Letter space under 0.05 em or over 0.12 em
fails; within 0.01 em of the range it is near (0.04 to 0.05, 0.12 to 0.13).
All capitals of reading length (80 characters or more of running text) or
of two or more lines also fails, as a paragraph. Leaves out text that is
not shown. Up to 30 findings a page.
"""
from __future__ import annotations

import re

import layoutlib
from scanlib import house_result
from uiux_core import FAIL, NEAR, Finding

LINE = "K9"
HOUSE = house_result(LINE)
LOW, HIGH, NEAR_BY = 0.05, 0.12, 0.01
EPS = 0.0005
MAX_FINDINGS = 30


def _caps(t) -> bool:
    if t["transform"] == "uppercase" and re.search(r"[A-Za-z]", t["text"]):
        return True
    if re.search(r"[a-z]", t["text"]):
        return False
    words = re.findall(r"[A-Za-z]+", t["text"])
    return bool(words) and (max(map(len, words)) >= 5 or sum(map(len, words)) >= 8)


def measure(page, run):
    n = 0
    for t in layoutlib.texts(page):
        if not _caps(t) or n >= MAX_FINDINGS:
            continue
        part = {"page": run.label, "element": t["element"]}
        em = t["letter_em"]
        off = LOW - em if em < LOW else em - HIGH if em > HIGH else 0
        if off > EPS:
            n += 1
            yield Finding(LINE, NEAR if off <= NEAR_BY + EPS else FAIL, part,
                          f"letter space {round(em, 3):g} em in capitals", "0.05 to 0.12 em")
        if (t["reading"] or t["lines"] >= 2) and n < MAX_FINDINGS:
            n += 1
            yield Finding(LINE, FAIL, part, f"capitals over {t['lines']} line" + ("s" if t["lines"] != 1 else ""),
                          "capitals only in short labels")
