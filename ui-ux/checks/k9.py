"""Line K9: Words in all capitals get 5 to 12% more space between letters. Capitals are for short labels, never a paragraph.

The scan half (ticket 204) reads each CSS rule that sets text-transform
uppercase. Its letter-spacing must be 0.05 to 0.12 em, with the same near
band as the page half. A rule with no letter-spacing, or normal, is named.
One in px is read against the rule's own font-size in px, and left out when
there is none. Left out: a utility class that only sets uppercase
(.text-uppercase), whose spacing comes from the part's other classes, and a
drop cap (::first-letter, ::first-line). In markup, the Tailwind class
uppercase is named when no tracking class of 0.05 to 0.12 em
(tracking-wider, tracking-widest, tracking-[0.08em]) is beside it. A
spacing set another way is taken as set: another class whose CSS rule sets
letter-spacing, an inline letter-spacing, or a tracking-[..] in px.

The page half reads the page. All capitals is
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
from scanlib import MARKUP_FILES, blank_comments, ext, house_result, line_of, style_rules, tags
from uiux_core import FAIL, NEAR, Finding

LINE = "K9"
HOUSE = house_result(LINE)
LOW, HIGH, NEAR_BY = 0.05, 0.12, 0.01
EPS = 0.0005
MAX_FINDINGS = 30
_TRACKING = {"tracking-tighter": -0.05, "tracking-tight": -0.025, "tracking-normal": 0.0,
             "tracking-wide": 0.025, "tracking-wider": 0.05, "tracking-widest": 0.1}
_EM = re.compile(r"(-?\d*\.?\d+)(em|px)?", re.I)


def _em(spacing: str, size: str | None):
    """Letter-spacing in em, or None when it cannot be read (px with no px font-size, a variable)."""
    s = spacing.strip().lower()
    if s in ("normal", "0"):
        return 0.0
    m = _EM.fullmatch(s)
    if not m:
        return None
    if (m.group(2) or "").lower() == "em":
        return float(m.group(1))
    px = _EM.fullmatch((size or "").strip().lower())
    if (m.group(2) or "").lower() == "px" and px and (px.group(2) or "").lower() == "px" and float(px.group(1)):
        return float(m.group(1)) / float(px.group(1))
    return None


def _scan_finding(part, em, what):
    if em is None:
        return Finding(LINE, FAIL, part, f"{what} with no letter-spacing", "0.05 to 0.12 em")
    if em < LOW - EPS or em > HIGH + EPS:
        off = LOW - em if em < LOW else em - HIGH
        return Finding(LINE, NEAR if off <= NEAR_BY + EPS else FAIL, part,
                       f"{what} with letter-spacing {round(em, 3):g} em", "0.05 to 0.12 em")
    return None


_UTILITY = re.compile(r"\.[\w-]+")
_DROP_CAP = re.compile(r"::?first-(letter|line)", re.I)


def scan_project(files):
    n = 0
    rules = style_rules(files)
    spaced = {sel[1:] for sr in rules for sel in [sr.rule.selector.strip()]
              if _UTILITY.fullmatch(sel) and sr.read_any("letter-spacing", any_block=True) is not None}
    for sr in rules:
        if (sr.read("text-transform") or "").strip().lower() != "uppercase" or _DROP_CAP.search(sr.rule.selector):
            continue
        if _UTILITY.fullmatch(sr.rule.selector.strip()) and [p for p, _, _ in sr.rule.decls()] == ["text-transform"]:
            continue   # a utility class: the part's other classes give its spacing
        spacing = sr.read_any("letter-spacing", any_block=True)
        em = None if spacing is None else _em(spacing, sr.read_any("font-size", any_block=True))
        if spacing is not None and em is None:
            continue   # px with no px font-size to read it by, or a value this scan cannot read
        part = {"file": sr.path, "line": sr.line_of("text-transform")}
        got = _scan_finding(part, em, f"{sr.rule.selector.strip()[:60]}: capitals")
        if got and n < MAX_FINDINGS:
            n += 1
            yield got
    for path, text in files:
        if ext(path) not in MARKUP_FILES:
            continue
        t = blank_comments(path, text)
        for tag in tags(t, {m for m in re.findall(r"<([A-Za-z][\w.:-]*)", t)}, ignore_case=False):
            cls = tag.classes()
            if "uppercase" not in [c.split(":")[-1] for c in cls]:
                continue
            others = {c for c in cls if not c.split(":")[-1].startswith("tracking-")}   # a tracking class is judged
            if "letter-spacing" in (tag.attr("style") or "").lower() or spaced & others:
                continue   # spaced by an inline style or by another class's CSS rule
            em, other = None, False
            for c in cls:
                base = c.split(":")[-1]
                if base in _TRACKING:
                    em = _TRACKING[base]
                m = re.fullmatch(r"tracking-\[(-?\d*\.?\d+)em\]", base)
                if m:
                    em = float(m.group(1))
                elif base.startswith("tracking-["):
                    other = True   # a spacing in px or a variable: set, but not read here
            if other and em is None:
                continue
            got = _scan_finding({"file": path, "line": line_of(t, tag.start)}, em, "class uppercase")
            if got and n < MAX_FINDINGS:
                n += 1
                yield got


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
