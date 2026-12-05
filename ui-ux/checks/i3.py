"""Line I3: The times: a press 100 to 160 ms, a dropdown 150 to 250, a dialog or a sheet 200 to 500, a toast 400, all else under 300.

Reads each duration of each transition part and each animation in CSS (style
sheets and <style> blocks), and Tailwind `duration-500` / `duration-[600ms]`
classes on markup tags. The role comes from the selector (or the tag's name,
id and classes), first match wins: press, toast, dialog or sheet, dropdown,
all else. A role word counts only as a whole piece of a name, and a name
ending in a small part (.menu-icon, .menu-item) is all else. Tailwind
classes that only look like a role word (backdrop-blur, select-none) do not
count. A side menu (sidebar, side nav, offcanvas) counts as a sheet. Out
by at most 10 ms is near; more is a fail. So exactly 300 ms, a common `.3s`,
is near for all else: "under 300" leaves 300 out, by 0 ms.
Leaves out: a 0 or missing duration, infinite animations (spinners),
delays, durations in JS, durations held in var(--x), keyframe frames,
inline style="" attributes, and any text in comments.

The page check opens the page and taps each part that may open something,
and reads each motion's declared time: at load and after each tap. The role
comes from the moving element's ARIA role (menu, listbox, dialog, status,
alert), tag and classes, read as above. A press on the tapped part is left
to H4, which times it.
"""
from __future__ import annotations

import re

from scanlib import (MARKUP_FILES, STYLE_FILES, STYLE_SHEETS, animations, blank_comments, css_rules,
                     house_result, line_of, tags, times_ms, transitions)
import probelib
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


# A role word counts only as a whole piece of a name (split on - _ and
# camelCase). A name that ends in one of these is a small part of the thing,
# such as .menu-icon, so it is all else.
WORDS = {
    "toast": {"toast", "toaster", "snackbar", "notification", "notice"},
    "dialog": {"dialog", "modal", "sheet", "drawer", "overlay", "backdrop", "lightbox", "sidebar",
               "sidenav", "offcanvas"},
    "dropdown": {"dropdown", "menu", "popover", "popup", "select", "listbox", "combobox", "autocomplete"},
}
PART_WORDS = {"icon", "item", "label", "link", "text", "title", "arrow", "caret", "chevron", "badge"}
NOT_PRESS = re.compile(r":not\([^)]*\)")
# Tailwind classes that only look like a role word: backdrop-blur, select-none.
UTILITY = re.compile(r"^(?:backdrop-(?:blur|brightness|contrast|grayscale|hue-rotate|invert|opacity|saturate|sepia|filter)"
                     r"|select-(?:none|text|all|auto)$|overflow-|overscroll-|pointer-events-|touch-|scroll-"
                     r"|transition(?:-|$)|duration-|ease-|delay-)")


def _pieces(name: str) -> list[str]:
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", name)
    return [p for p in re.split(r"[^a-z0-9]+", name.lower()) if p]


def _role(subject: str):
    if ":active" in NOT_PRESS.sub("", subject):
        return ROLES[0]
    words = [w for w in re.split(r"[\s,>+~]+", subject) if w and not UTILITY.match(w.rpartition(":")[2])]
    # Drop pseudo-classes (.modal:hover) and Tailwind variants (md:...) before reading the pieces.
    names = [re.sub(r"::?[\w-]+(?:\([^)]*\))?", " ", w) for w in words]
    pieces = [p for w in names for p in _pieces(w)]
    # "side nav" in two pieces (.side-nav, .sideNav) is one word, a side menu.
    pieces = ["sidenav" if a == "side" and b in ("nav", "menu", "bar") else a
              for a, b in zip(pieces, pieces[1:] + [""])]
    if not pieces or pieces[-1] in PART_WORDS:
        return ELSE
    for role in ROLES[1:]:
        if WORDS[role[0]] & set(pieces):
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


ARIA = {"menu": "menu", "menubar": "menu", "listbox": "listbox", "combobox": "combobox", "dialog": "dialog",
        "alertdialog": "dialog", "status": "toast", "alert": "toast"}


def measure(page, run):
    seen = set()
    found = probelib.explore(page, run)
    yield from probelib.risky_findings(LINE, run, found)
    for e, when in probelib.motions(found):
        words = [ARIA.get(e.get("role", ""), ""), e.get("tag", "")] + e.get("classes", "").split()
        role = _role(" ".join(w for w in words if w))
        props = ", ".join(probelib.props_of(e))
        kind = _judge(role, e["duration"])
        if kind is None or (e["element"], props) in seen:
            continue
        seen.add((e["element"], props))
        low, high = role[3]
        yield Finding(LINE, kind, {"page": run.label, "element": f"{e['element']} {when}"},
                      f"{props} {e['duration']:g}ms ({role[2]})", _limit(low, high))
