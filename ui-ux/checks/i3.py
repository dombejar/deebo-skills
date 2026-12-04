"""Line I3: The times: a press 100 to 160 ms, a dropdown 150 to 250, a dialog or a sheet 200 to 500, a toast 400, all else under 300.

Reads each duration of each transition part and each animation in CSS (style
sheets and <style> blocks), and Tailwind `duration-500` / `duration-[600ms]`
classes on markup tags. The role comes from the selector (or the tag's name,
id and classes), first match wins: press, toast, dialog or sheet, dropdown,
all else. A side menu (sidebar, side nav, offcanvas) counts as a sheet. Out
by at most 10 ms is near; more is a fail. So exactly 300 ms, a common `.3s`,
is near for all else: "under 300" leaves 300 out, by 0 ms.
Leaves out: a 0 or missing duration, infinite animations (spinners),
delays, durations in JS, durations held in var(--x), keyframe frames,
inline style="" attributes, and any text in comments.
"""
from __future__ import annotations

import re

from scanlib import (MARKUP_FILES, STYLE_FILES, STYLE_SHEETS, animations, blank_comments, css_rules,
                     house_result, line_of, tags, times_ms, transitions)
from uiux_core import FAIL, NEAR, Finding

LINE = "I3"
HOUSE = house_result(LINE)
LIMIT = "press 100-160, dropdown 150-250, dialog 200-500, toast 400, else under 300 ms"
FILES = tuple(dict.fromkeys(STYLE_FILES + MARKUP_FILES))

# role, words in the selector, label, (low, high); high None = under 300
ROLES = (
    ("press", re.compile(r":active"), "a press", (100, 160)),
    ("toast", re.compile(r"toast|snackbar|notification|notice", re.I), "a toast", (None, 400)),
    ("dialog", re.compile(r"dialog|modal|sheet|drawer|overlay|backdrop|lightbox|sidebar|side-?nav|offcanvas", re.I),
     "a dialog or a sheet", (200, 500)),
    ("dropdown", re.compile(r"dropdown|menu|popover|select(?!ed)|listbox|combobox|autocomplete", re.I),
     "a dropdown", (150, 250)),
)
ELSE = ("else", None, "all else", (None, None))
TW_DURATION = re.compile(r"(?:[\w\[\]=&>*-]+:)*duration-(?:(\d+)|\[(\d*\.?\d+)(ms|s)\])$")


def _role(subject: str):
    for role in ROLES:
        if role[1].search(subject):
            return role
    return ELSE


def _limit(low, high) -> str:
    if low is None and high is None:
        return "under 300 ms"
    if low is None:
        return f"at most {high} ms"
    return f"{low} to {high} ms"


def _judge(role, dur: float):
    """FAIL, NEAR or None."""
    low, high = role[3]
    if high is None:
        excess = dur - 300
        if excess < 0:
            return None
    else:
        excess = max(dur - high, (low - dur) if low is not None else 0)
        if excess <= 0:
            return None
    return NEAR if excess <= 10 else FAIL


def _finding(path, n, role, dur, what, subject):
    kind = _judge(role, dur)
    if kind is None:
        return None
    low, high = role[3]
    shown = f"{subject} {what} ({role[2]})"
    return Finding(LINE, kind, {"file": path, "line": n}, " ".join(shown.split()), _limit(low, high))


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    for r in css_rules(path, text):
        if r.is_at or r.inside(r"keyframes"):
            continue
        role = _role(r.selector)
        sel = " ".join(r.selector.split())[:50]
        seen = set()
        durs = [(d, pos, f"transition {d:g}ms") for _n, d, _w, pos in transitions(r) if d]
        if r.get("transition-property") is None and r.get("transition-duration"):
            pos = next(p for q, _, p in r.decls() if q == "transition-duration")
            durs += [(d, pos, f"transition {d:g}ms") for d in times_ms(r.get("transition-duration"))[:1] if d]
        durs += [(d, pos, f"animation {d:g}ms") for _n, d, _w, inf, pos in animations(r) if d and not inf]
        for d, pos, what in durs:
            if (pos, what) in seen:
                continue
            seen.add((pos, what))
            f = _finding(path, line_of(text, pos), role, d, what, sel)
            if f:
                yield f
    if path.lower().endswith(STYLE_SHEETS):
        return
    names = set(re.findall(r"<([A-Za-z][\w.:-]*)(?=[\s/>])", text))
    for tag in (tags(text, names) if names else []):
        classes = tag.classes()
        subject = " ".join([tag.name, tag.attr("id") or "", *classes])
        for cls in classes:
            m = TW_DURATION.fullmatch(cls)
            if not m:
                continue
            if m.group(1):
                dur = float(m.group(1))
            else:
                dur = float(m.group(2)) * (1 if m.group(3) == "ms" else 1000)
            if not dur:
                continue
            role = ROLES[0] if re.search(r"(?:^|:)active:", cls) else _role(subject.replace(cls, ""))
            f = _finding(path, line_of(text, tag.start), role, dur, "", f"class {cls}")
            if f:
                yield f
