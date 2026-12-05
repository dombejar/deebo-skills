"""Line I8: an exit is shorter than its entrance.

Reads three written forms, and flags an exit that lasts as long as, or longer
than, its entrance:
- @keyframes / animation names that differ only by an entrance word and an
  exit word (fade-in / fade-out, dialogEnter / dialogExit, sheetOpen / sheetClose);
- a base rule and its open-state rule (.panel and .panel.open, [open],
  [data-state="open"], [aria-expanded="true"] ...): the open rule's transition
  is the entrance, the base rule's is the exit;
- a JSX motion tag with an `exit` transition duration and a `transition` duration.
Leaves out: durations set through variables or variants, and pairs where only
one side names a duration.

The page check taps each part that may open something, then taps it again
(or presses Escape) to close it. The longest motion of the close is the exit
and the longest of the open is the entrance. A part whose open or close runs
no motion is left out.
"""
from __future__ import annotations

import re

import probelib
from uiux_core import FAIL, Finding
from scanlib import (STYLE_FILES, MARKUP_FILES, SCRIPTS, animations, blank_comments, css_rules,
                     house_result, jsx_prop_object, line_of, tags, top_keys, transitions)

LINE = "I8"
HOUSE = house_result(LINE)
LIMIT = "an exit shorter than its entrance"
FILES = tuple(dict.fromkeys(STYLE_FILES + MARKUP_FILES + SCRIPTS))

# Entrance and exit words, each with the pair it belongs to.
ENTER = {"in": "io", "enter": "ee", "show": "sh", "open": "oc", "appear": "ad"}
EXIT = {"out": "io", "exit": "ee", "leave": "ee", "hide": "sh", "close": "oc", "disappear": "ad"}

OPEN = (r"(?:\.open|\.is-open|\.show|\.visible|\[open\]"
        r"|\[data-state=[\"']?open[\"']?\]|\[aria-expanded=[\"']?true[\"']?\])")
OPEN_SEL = re.compile(r"^(.+?)" + OPEN + r"$")
DURATION = re.compile(r"duration\s*:\s*(\d*\.?\d+)")


def _ms(x: float) -> str:
    return f"{x:g}ms"


def _tokens(name: str) -> list[str]:
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    return [t for t in re.split(r"[^A-Za-z0-9]+", name.lower()) if t]


def _role(name: str):
    """(key, 'enter' or 'exit') when a name holds one entrance or exit word."""
    toks = _tokens(name)
    for i, t in enumerate(toks):
        for table, role in ((ENTER, "enter"), (EXIT, "exit")):
            if t in table:
                return tuple(toks[:i] + ["*" + table[t]] + toks[i + 1:]), role
    return None


def _keyframe_pairs(path, text, rules):
    uses = {}   # pair key -> {"enter": [...], "exit": [...]}
    for r in rules:
        if r.at_rules and re.match(r"@(?:-[a-z]+-)?keyframes", r.at_rules[-1], re.I):
            continue
        for name, dur, _, _, pos in animations(r):
            role = _role(name) if dur else None
            if role:
                uses.setdefault(role[0], {"enter": [], "exit": []})[role[1]].append((name, dur, pos))
    for sides in uses.values():
        for name, dur, pos in sides["exit"]:
            for ename, edur, _ in sides["enter"]:
                if dur >= edur:
                    yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, pos)},
                                  f"{name} {_ms(dur)}, not shorter than {ename} {_ms(edur)}", LIMIT)
                    break


def _longest(rule):
    best = None
    for _, dur, _, pos in transitions(rule):
        if dur and (best is None or dur > best[0]):
            best = (dur, pos)
    return best


def _transition_pairs(path, text, rules):
    base = {}
    for r in rules:
        if r.is_at or (r.at_rules and re.match(r"@(?:-[a-z]+-)?keyframes", r.at_rules[-1], re.I)):
            continue
        t = _longest(r)
        if t:
            for sel in r.selector.split(","):
                base[(sel.strip(), tuple(r.at_rules))] = t
    for r in rules:
        if r.is_at:
            continue
        t = _longest(r)
        if not t:
            continue
        for sel in r.selector.split(","):
            m = OPEN_SEL.match(sel.strip())
            b = base.get((m.group(1), tuple(r.at_rules))) if m else None
            if b and b[0] >= t[0]:
                yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, b[1])},
                              f"{m.group(1)} exit {_ms(b[0])}, not shorter than its entrance {_ms(t[0])}",
                              LIMIT)


def _motion_tags(path, text):
    names = sorted(set(re.findall(r"<((?:motion|m)\.\w+)", text)))
    if not names:
        return
    for tag in tags(text, names, ignore_case=False):
        exit_obj = jsx_prop_object(tag, "exit")
        trans = jsx_prop_object(tag, "transition")
        if exit_obj is None or trans is None:
            continue
        a = DURATION.search(top_keys(exit_obj).get("transition", ""))
        b = DURATION.search(trans)
        if a and b and float(a.group(1)) >= float(b.group(1)):
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, tag.start)},
                          f"{tag.name} exit {a.group(1)}s, not shorter than entrance {b.group(1)}s", LIMIT)


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    rules = list(css_rules(path, text))
    if rules:
        yield from _keyframe_pairs(path, text, rules)
        yield from _transition_pairs(path, text, rules)
    yield from _motion_tags(path, text)


def measure(page, run):
    found = probelib.explore(page, run, close=True)
    yield from probelib.risky_findings(LINE, run, found)
    for step in found["steps"]:
        opened, closed = probelib.timed(step["open"]), probelib.timed(step["close"])
        if not opened or not closed:
            continue
        enter = max(opened, key=lambda e: e["duration"])
        leave = max(closed, key=lambda e: e["duration"])
        if leave["duration"] >= enter["duration"]:
            yield Finding(LINE, FAIL, {"page": run.label, "element": f"{leave['element']} from {step['part']['name']}"},
                          f"exit {leave['duration']:g}ms, entrance {enter['duration']:g}ms", LIMIT)
